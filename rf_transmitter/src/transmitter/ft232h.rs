use std::{
    io::{Read, Write},
    sync::mpsc,
    thread,
    time::{Duration, Instant},
};

use anyhow::{ensure, Context, Result};
use ftdi_embedded_hal::{
    ftdi::{self, Device, Interface},
    ftdi_mpsse::{MpsseCmdBuilder, MpsseSettings},
    FtHal,
};

use super::{Pulse, Transmitter, REPEAT_GAP_NS};

const TIMEOUT: Duration = Duration::from_secs(10);
const CLOCK_HZ: u32 = 100_000;
// Clock-only MPSSE commands keep the DATA pin unchanged during each pulse.
const CLOCK_BITS: u8 = 0x8e;
const CLOCK_BYTES: u8 = 0x8f;

struct Transmission {
    pulses: Vec<Pulse>,
    idle_high: bool,
    repeat: u32,
    completed: mpsc::Sender<Result<()>>,
}

pub(super) struct Ft232h {
    requests: mpsc::Sender<Transmission>,
}

impl Ft232h {
    pub(super) fn open(url: &str, pin: u8) -> Result<Self> {
        let selection = url
            .strip_prefix("ftdi://ftdi:232h")
            .and_then(|tail| tail.strip_suffix("/1"))
            .filter(|tail| tail.is_empty() || tail.starts_with(':'))
            .context("expected ftdi://ftdi:232h[:serial]/1")?
            .trim_start_matches(':')
            .to_owned();
        let mask = 1 << pin;
        let (requests, pending) = mpsc::channel::<Transmission>();
        let (ready, startup) = mpsc::channel();
        // libftdi's Device stays on the thread that opened it.
        thread::Builder::new()
            .name("ft232h".into())
            .spawn(move || {
                let mut hal = match initialize(&selection, mask) {
                    Ok(hal) => hal,
                    Err(error) => {
                        let _ = ready.send(Err(error));
                        return;
                    }
                };
                if ready.send(Ok(())).is_err() {
                    return;
                }
                for request in pending {
                    let result = hal.with_device(|device| {
                        replay(
                            device,
                            &request.pulses,
                            mask,
                            request.idle_high,
                            request.repeat,
                        )
                    });
                    let _ = request.completed.send(result);
                }
            })
            .context("start FT232H worker")?;
        startup
            .recv()
            .context("FT232H worker stopped during startup")??;
        tracing::info!(pin, "Opened FT232H");
        Ok(Self { requests })
    }
}

impl Transmitter for Ft232h {
    fn transmit(&mut self, pulses: &[Pulse], idle_high: bool, repeat: u32) -> Result<()> {
        let (completed, result) = mpsc::channel();
        self.requests
            .send(Transmission {
                pulses: pulses.to_vec(),
                idle_high,
                repeat,
                completed,
            })
            .context("FT232H worker is unavailable")?;
        result
            .recv()
            .context("FT232H worker stopped during replay")?
    }
}

fn initialize(serial: &str, mask: u8) -> Result<FtHal<Device>> {
    let mut matches = Vec::new();
    for candidate in rusb::devices()?.iter() {
        let descriptor = candidate.device_descriptor()?;
        if (descriptor.vendor_id(), descriptor.product_id()) != (0x0403, 0x6014) {
            continue;
        }
        if !serial.is_empty()
            && candidate
                .open()?
                .read_serial_number_string_ascii(&descriptor)?
                != serial
        {
            continue;
        }
        matches.push((candidate.bus_number(), candidate.address()));
    }
    let [(bus, address)] = matches.as_slice() else {
        anyhow::bail!(
            "expected one FT232H, found {}. Set FTDI_URL to select a specific serial number.",
            matches.len()
        );
    };
    let device = ftdi::find_by_bus_address(*bus, *address)
        .interface(Interface::A)
        .open()
        .context("open FT232H USB device")?;
    let mut hal = FtHal::init(
        device,
        &MpsseSettings {
            mask: mask | 1,
            clock_frequency: Some(CLOCK_HZ),
            latency_timer: Duration::from_millis(2),
            ..MpsseSettings::default()
        },
    )
    .context("initialize FT232H MPSSE")?;
    let init = MpsseCmdBuilder::new()
        .disable_loopback()
        .disable_adaptive_data_clocking()
        .disable_3phase_data_clocking()
        .set_gpio_lower(0, mask | 1);
    hal.with_device(|device| -> Result<()> {
        device.usb_purge_buffers()?;
        device.write_all(init.as_slice())?;
        Ok(())
    })?;
    Ok(hal)
}

fn replay(
    device: &mut Device,
    pulses: &[Pulse],
    mask: u8,
    idle_high: bool,
    repeat: u32,
) -> Result<()> {
    let idle = if idle_high { mask } else { 0 };
    let first = encode(pulses.iter().copied(), mask);
    let repeats = (repeat > 1).then(|| {
        encode(
            std::iter::once((idle_high, REPEAT_GAP_NS)).chain(pulses.iter().copied()),
            mask,
        )
    });
    let stop = MpsseCmdBuilder::new().set_gpio_lower(idle, mask | 1);
    let acknowledge = MpsseCmdBuilder::with_vec(stop.0.clone())
        .gpio_lower()
        .send_immediate();
    let result = (|| {
        device.write_all(first.as_slice())?;
        if let Some(repeats) = &repeats {
            for _ in 1..repeat {
                device.write_all(repeats.as_slice())?;
            }
        }
        device.write_all(acknowledge.as_slice())?;
        let deadline = Instant::now() + TIMEOUT;
        let mut pins = [0];
        while device.read(&mut pins)? == 0 {
            ensure!(
                Instant::now() < deadline,
                "FT232H did not acknowledge final pulse"
            );
        }
        ensure!(
            pins[0] & mask == idle,
            "FT232H did not reach final idle level"
        );
        Ok(())
    })();
    if result.is_err() {
        let _ = device.write_all(stop.as_slice());
    }
    result
}

fn encode(pulses: impl IntoIterator<Item = Pulse>, mask: u8) -> MpsseCmdBuilder {
    let mut output = MpsseCmdBuilder::new();
    let mut elapsed_ns = 0_u128;
    let mut ticks = 0;
    for (high, ns) in pulses {
        output = output.set_gpio_lower(if high { mask } else { 0 }, mask | 1);
        elapsed_ns += u128::from(ns);
        let end = (elapsed_ns * u128::from(CLOCK_HZ) + 500_000_000) / 1_000_000_000;
        let count = end.saturating_sub(ticks).max(1);
        ticks += count;
        let mut bytes = count / 8;
        while bytes > 0 {
            let chunk = bytes.min(65_536);
            output.0.push(CLOCK_BYTES);
            output.0.extend(((chunk - 1) as u16).to_le_bytes());
            bytes -= chunk;
        }
        if count % 8 != 0 {
            output.0.extend([CLOCK_BITS, (count % 8 - 1) as u8]);
        }
    }
    output
}

#[cfg(test)]
mod tests {
    use super::*;
    use ftdi_embedded_hal::ftdi_mpsse::MpsseCmd::SetDataBitsLowbyte;

    #[test]
    fn encodes_d7_and_fractional_ticks() {
        assert_eq!(
            encode([(true, 85_000), (false, 84_000)], 128).as_slice(),
            [
                SetDataBitsLowbyte as u8,
                128,
                129,
                CLOCK_BYTES,
                0,
                0,
                CLOCK_BITS,
                0,
                SetDataBitsLowbyte as u8,
                0,
                129,
                CLOCK_BYTES,
                0,
                0,
            ]
        );
    }
}
