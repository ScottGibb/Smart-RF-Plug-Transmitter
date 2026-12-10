use anyhow::{anyhow, ensure, Context, Result};
use smart_rf_plug_transmitter::{
    http, plugs::load_plugs, service::Service, settings::Settings, transmitter,
};

#[cfg(feature = "mqtt")]
use smart_rf_plug_transmitter::mqtt::{Bridge, MqttConfig};

#[tokio::main]
async fn main() -> Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env().unwrap_or_else(|_| "info".into()),
        )
        .init();
    ensure!(
        std::env::args_os().nth(1).is_none(),
        "Configure rf-transmitter with environment variables"
    );
    let settings = Settings::from_env().context("invalid transmitter settings")?;
    #[cfg(feature = "mqtt")]
    let mqtt = MqttConfig::from_env().context("invalid MQTT settings")?;
    let plugs = load_plugs(&settings.codes_dir)?;
    tracing::info!(addresses = plugs.len(), "Loaded plug captures");
    let listener =
        tokio::net::TcpListener::bind((settings.ip_address.as_str(), settings.port_number))
            .await
            .context("bind HTTP server")?;
    let tx = transmitter::open(&settings)?;
    let (service, worker) =
        Service::start(plugs, tx, settings.repeat, settings.transmitter_queue_size)
            .context("start RF transmitter worker")?;
    #[cfg(feature = "mqtt")]
    let bridge = mqtt.map(|config| Bridge::start(config, service.clone()));
    tracing::info!(address = %listener.local_addr()?, "Listening");
    let result = axum::serve(listener, http::router(service))
        .with_graceful_shutdown(shutdown())
        .await;
    #[cfg(feature = "mqtt")]
    if let Some(bridge) = bridge {
        bridge.close().await;
    }
    tokio::task::spawn_blocking(move || {
        worker
            .join()
            .map_err(|_| anyhow!("RF transmitter worker panicked"))
    })
    .await??;
    result.context("serve HTTP")
}

async fn shutdown() {
    #[cfg(unix)]
    {
        use tokio::signal::unix::{signal, SignalKind};
        let mut terminate = signal(SignalKind::terminate()).expect("register SIGTERM handler");
        tokio::select! {
            _ = tokio::signal::ctrl_c() => {},
            _ = terminate.recv() => {},
        };
    }
    #[cfg(not(unix))]
    let _ = tokio::signal::ctrl_c().await;
}
