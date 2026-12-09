mod data_types;
mod endpoints;

use std::sync::{Arc, Mutex};

use axum::{http::StatusCode, routing::get, Router};
#[cfg(feature = "mqtt")]
use tokio::sync::broadcast;

use crate::{
    plugs::{Command, PlugStatus, Plugs},
    transmitter::Transmitter,
};
pub use data_types::ApiError;
use endpoints::{get_plug, list_plugs, set_plug};

pub struct Service {
    pub plugs: Plugs,
    transmitter: Mutex<Box<dyn Transmitter>>,
    repeat: u32,
    #[cfg(feature = "mqtt")]
    changes: broadcast::Sender<String>,
}

impl Service {
    pub fn new(plugs: Plugs, transmitter: Box<dyn Transmitter>, repeat: u32) -> Self {
        Self {
            plugs,
            transmitter: Mutex::new(transmitter),
            repeat,
            #[cfg(feature = "mqtt")]
            changes: broadcast::channel(128).0,
        }
    }

    #[cfg(feature = "mqtt")]
    pub fn changes(&self) -> broadcast::Receiver<String> {
        self.changes.subscribe()
    }

    pub async fn send(
        self: &Arc<Self>,
        key: String,
        state: Command,
    ) -> Result<PlugStatus, ApiError> {
        let service = Arc::clone(self);
        tokio::task::spawn_blocking(move || {
            let plug = service
                .plugs
                .get(&key)
                .ok_or_else(|| ApiError(StatusCode::NOT_FOUND, "Not Found".into()))?;
            if !plug.commands.contains_key(&state) {
                return Err(ApiError(
                    StatusCode::UNPROCESSABLE_ENTITY,
                    format!("No {state} code captured for this plug"),
                ));
            }
            plug.send(&service.transmitter, state, service.repeat, |_| {
                #[cfg(feature = "mqtt")]
                let _ = service.changes.send(key);
            })
            .map_err(ApiError::internal)
        })
        .await
        .map_err(|error| ApiError::internal(error.into()))?
    }
}

pub fn router(service: Arc<Service>) -> Router {
    Router::new()
        .route("/plugs", get(list_plugs))
        .route("/{prefix}/{*address}", get(get_plug).post(set_plug))
        .route("/version", get(|| async { "Tag: x.x.x, SHA: xxxxx" }))
        .fallback(|| async { ApiError(StatusCode::NOT_FOUND, "Not Found".into()) })
        .with_state(service)
}
