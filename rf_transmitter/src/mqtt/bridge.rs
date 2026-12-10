use std::{collections::HashMap, time::Duration};

use rumqttc::{AsyncClient, Event, LastWill, MqttOptions, Outgoing, Packet, QoS};
use tokio::{
    sync::{broadcast, watch},
    task::JoinHandle,
};

use super::{data_types::Switch, MqttConfig};
use crate::{plugs::State, service::Service};

const QOS: QoS = QoS::AtLeastOnce;

pub struct Bridge {
    client: AsyncClient,
    availability: String,
    network: JoinHandle<()>,
    publications: JoinHandle<()>,
}

impl Bridge {
    pub fn start(config: MqttConfig, service: Service) -> Self {
        let switches: HashMap<_, _> = service
            .plugs()
            .iter()
            .filter_map(|(key, plug)| {
                Switch::new(plug, &config.topic_prefix, &config.discovery_prefix)
                    .map(|switch| (key.clone(), switch))
            })
            .collect();
        let routes: HashMap<_, _> = switches
            .iter()
            .map(|(key, switch)| (switch.discovery.command_topic.clone(), key.clone()))
            .collect();
        let availability = format!("{}/availability", config.topic_prefix);
        let mut options = MqttOptions::new(config.topic_prefix, config.host, config.port);
        options.set_keep_alive(Duration::from_secs(30));
        options.set_last_will(LastWill::new(&availability, "offline", QOS, true));
        if let Some(username) = config.username.filter(|username| !username.is_empty()) {
            options.set_credentials(username, config.password.unwrap_or_default());
        }
        let (client, mut eventloop) = AsyncClient::new(options, 64);
        let (connection, mut connected) = watch::channel(false);
        let command_service = service.clone();
        let network = tokio::spawn(async move {
            loop {
                match eventloop.poll().await {
                    Ok(Event::Incoming(Packet::ConnAck(_))) => {
                        tracing::info!("Connected to MQTT broker");
                        connection.send_replace(true);
                    }
                    Ok(Event::Incoming(Packet::Publish(packet))) if !packet.retain => {
                        if let Some(key) = routes.get(&packet.topic) {
                            match std::str::from_utf8(&packet.payload)
                                .ok()
                                .and_then(|text| text.parse().ok())
                            {
                                Some(command) => {
                                    if let Err(error) =
                                        command_service.enqueue(key.clone(), command)
                                    {
                                        tracing::warn!(path = key, ?error, "MQTT command rejected");
                                    }
                                }
                                None => tracing::warn!(path = key, "Ignoring invalid MQTT state"),
                            }
                        }
                    }
                    Ok(Event::Outgoing(Outgoing::Disconnect)) => break,
                    Ok(_) => {}
                    Err(error) => {
                        connection.send_replace(false);
                        tracing::warn!(%error, "MQTT connection interrupted");
                        tokio::time::sleep(Duration::from_secs(1)).await;
                    }
                }
            }
        });
        let publisher = client.clone();
        let availability_topic = availability.clone();
        let mut changes = service.changes();
        let publications = tokio::spawn(async move {
            loop {
                let result = tokio::select! {
                    connection = connected.changed() => {
                        if connection.is_err() { break; }
                        if !*connected.borrow_and_update() { continue; }
                        announce(&publisher, &service, &switches, &availability_topic).await
                    }
                    change = changes.recv() => {
                        if !*connected.borrow() { continue; }
                        match change {
                            Ok(key) => match switches.get(&key) {
                                Some(switch) => publish_state(&publisher, &service, &key, switch).await,
                                None => Ok(()),
                            },
                            Err(broadcast::error::RecvError::Lagged(_)) =>
                                announce(&publisher, &service, &switches, &availability_topic).await,
                            Err(broadcast::error::RecvError::Closed) => break,
                        }
                    }
                };
                if let Err(error) = result {
                    tracing::warn!(%error, "Could not publish MQTT update");
                }
            }
        });

        Self {
            client,
            availability,
            network,
            publications,
        }
    }

    pub async fn close(mut self) {
        self.publications.abort();
        let _ = self.publications.await;
        if tokio::time::timeout(Duration::from_secs(2), async {
            let _ = self
                .client
                .publish(&self.availability, QOS, true, "offline")
                .await;
            let _ = self.client.disconnect().await;
            let _ = (&mut self.network).await;
        })
        .await
        .is_err()
        {
            self.network.abort();
            let _ = self.network.await;
        }
    }
}

async fn announce(
    client: &AsyncClient,
    service: &Service,
    switches: &HashMap<String, Switch>,
    availability: &str,
) -> anyhow::Result<()> {
    for (key, switch) in switches {
        client
            .subscribe(&switch.discovery.command_topic, QOS)
            .await?;
        client
            .publish(
                &switch.discovery_topic,
                QOS,
                true,
                serde_json::to_vec(&switch.discovery)?,
            )
            .await?;
        publish_state(client, service, key, switch).await?;
    }
    client.publish(availability, QOS, true, "online").await?;
    Ok(())
}

async fn publish_state(
    client: &AsyncClient,
    service: &Service,
    key: &str,
    switch: &Switch,
) -> anyhow::Result<()> {
    let payload = match service.plugs()[key].status().maybe_state {
        State::On => "On",
        State::Off => "Off",
        // Home Assistant resets the retained switch state with this payload.
        State::Unknown => "None",
    };
    client
        .publish(&switch.discovery.state_topic, QOS, true, payload)
        .await?;
    Ok(())
}
