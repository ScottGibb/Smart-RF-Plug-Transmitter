use std::path::PathBuf;

use anyhow::{ensure, Result};
use serde::Deserialize;

use crate::plugs::default_codes_dir;

#[derive(Deserialize, Default)]
#[serde(rename_all = "kebab-case")]
pub enum Backend {
    #[default]
    Gpio,
    DryRun,
    #[cfg(feature = "ft232h")]
    Ft232h,
}

#[derive(Deserialize)]
#[serde(default)]
pub struct Settings {
    pub ip_address: String,
    pub port_number: u16,
    #[serde(rename = "tsmt_pin_number")]
    pub pin_number: u8,
    pub codes_dir: PathBuf,
    pub repeat: u32,
    pub transmitter_queue_size: usize,
    pub transmitter: Backend,
    #[cfg(feature = "ft232h")]
    pub ftdi_url: String,
    #[cfg(feature = "ft232h")]
    pub ftdi_pin: u8,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            ip_address: "0.0.0.0".into(),
            port_number: 60000,
            pin_number: 13,
            codes_dir: default_codes_dir(),
            repeat: 1,
            transmitter_queue_size: 10,
            transmitter: Backend::default(),
            #[cfg(feature = "ft232h")]
            ftdi_url: "ftdi://ftdi:232h/1".into(),
            #[cfg(feature = "ft232h")]
            ftdi_pin: 1,
        }
    }
}

impl Settings {
    pub fn from_env() -> Result<Self> {
        let settings: Self = envy::from_env()?;
        ensure!(
            !settings.ip_address.is_empty(),
            "IP_ADDRESS must not be empty"
        );
        ensure!(
            (1..=40).contains(&settings.pin_number),
            "TSMT_PIN_NUMBER must be between 1 and 40"
        );
        ensure!(settings.repeat > 0, "REPEAT must be at least 1");
        #[cfg(feature = "ft232h")]
        ensure!(
            matches!(settings.ftdi_pin, 1 | 7),
            "FTDI_PIN must be 1 or 7"
        );
        Ok(settings)
    }
}
