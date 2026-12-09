use anyhow::{ensure, Result};
use serde::Deserialize;

#[derive(Deserialize)]
#[serde(default)]
pub struct MqttConfig {
    pub host: String,
    pub port: u16,
    pub topic_prefix: String,
    pub discovery_prefix: String,
    pub username: Option<String>,
    pub password: Option<String>,
}

impl Default for MqttConfig {
    fn default() -> Self {
        Self {
            host: String::new(),
            port: 1883,
            topic_prefix: "smart-rf-transmitter".into(),
            discovery_prefix: "homeassistant".into(),
            username: None,
            password: None,
        }
    }
}

impl MqttConfig {
    pub fn from_env() -> Result<Option<Self>> {
        let config: Self = envy::prefixed("MQTT_").from_env()?;
        if config.host.is_empty() {
            return Ok(None);
        }
        ensure!(config.port != 0, "MQTT_PORT must be between 1 and 65535");
        ensure!(
            !config.topic_prefix.is_empty()
                && config
                    .topic_prefix
                    .bytes()
                    .all(|byte| byte.is_ascii_alphanumeric() || byte == b'-' || byte == b'_'),
            "MQTT_TOPIC_PREFIX must contain only ASCII letters, digits, hyphens or underscores"
        );
        ensure!(
            !config.discovery_prefix.is_empty()
                && !config.discovery_prefix.contains(['+', '#', '\0']),
            "MQTT_DISCOVERY_PREFIX must be a valid MQTT topic prefix"
        );
        Ok(Some(config))
    }
}
