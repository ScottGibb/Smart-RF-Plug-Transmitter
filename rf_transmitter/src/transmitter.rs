use anyhow::Result;

use crate::{
    plugs::Pulse,
    settings::{Backend, Settings},
};

mod dry_run;
#[cfg(feature = "ft232h")]
mod ft232h;
#[cfg(target_os = "linux")]
mod raspberry_pi;

#[cfg(any(target_os = "linux", feature = "ft232h"))]
const REPEAT_GAP_NS: u64 = 1_000_000;

pub trait Transmitter: Send {
    fn transmit(&mut self, pulses: &[Pulse], idle_high: bool, repeat: u32) -> Result<()>;
}

pub fn open(settings: &Settings) -> Result<Box<dyn Transmitter>> {
    match settings.transmitter {
        Backend::DryRun => Ok(Box::new(dry_run::DryRun)),
        Backend::Gpio => {
            #[cfg(target_os = "linux")]
            {
                Ok(Box::new(raspberry_pi::PiGpio::open(settings.pin_number)?))
            }
            #[cfg(not(target_os = "linux"))]
            anyhow::bail!("Raspberry Pi GPIO requires Linux. Set TRANSMITTER=dry-run for a software-only run.");
        }
        Backend::Ft232h => {
            #[cfg(feature = "ft232h")]
            {
                Ok(Box::new(ft232h::Ft232h::open(
                    &settings.ftdi_url,
                    settings.ftdi_pin,
                )?))
            }
            #[cfg(not(feature = "ft232h"))]
            anyhow::bail!("The FT232H backend requires the ft232h Cargo feature");
        }
    }
}
