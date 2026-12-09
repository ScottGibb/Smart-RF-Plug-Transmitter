use std::time::{Duration, Instant};

use anyhow::{bail, ensure, Context, Result};
use rusb::{DeviceHandle, GlobalContext, Recipient, RequestType, UsbContext};

use super::{Pulse, Transmitter, REPEAT_GAP_NS};

const TIMEOUT: Duration = Duration::from_secs(10);
const CLOCK: u64 = 100_000;
const OUTPUT: u8 = 0x02;
const INPUT: u8 = 0x81;
const SET_LOW: u8 = 0x80;
const GET_LOW: u8 = 0x81;
const SEND_IMMEDIATE: u8 = 0x87;
const CLOCK_BITS: u8 = 0x8e;
const CLOCK_BYTES: u8 = 0x8f;

pub struct Ft232h {
    usb: DeviceHandle<GlobalContext>,
    mask: u8,
    packet_size: u16,
}

impl Ft232h {
    pub fn open(url: &str, pin: u8) -> Result<Self> {
        let selection = url
            .strip_prefix("ftdi://ftdi:232h")
            .and_then(|tail| tail.strip_suffix("/1"))
            .filter(|tail| tail.is_empty() || tail.starts_with(':'))
            .context("expected ftdi://ftdi:232h[:serial]/1")?
            .trim_start_matches(':');
        let mut matches = Vec::new();
        for device in rusb::GlobalContext::default().devices()?.iter() {
            let descriptor = device.device_descriptor()?;
            if (descriptor.vendor_id(), descriptor.product_id()) != (0x0403, 0x6014) {
                continue;
            }
            let handle = device.open().context("open FT232H USB device")?;
            if !selection.is_empty()
                && handle.read_serial_number_string_ascii(&descriptor)? != selection
            {
                continue;
            }
            let config = device.active_config_descriptor()?;
            let packet_size = config
                .interfaces()
                .flat_map(|item| item.descriptors())
                .flat_map(|item| item.endpoint_descriptors())
                .find(|endpoint| endpoint.address() == INPUT)
                .context("FT232H bulk input endpoint missing")?
                .max_packet_size();
            matches.push((handle, packet_size));
        }
        ensure!(
            matches.len() == 1,
            "expected one FT232H matching {url}, found {}",
            matches.len()
        );
        let (handle, packet_size) = matches.pop().expect("one device found");
        #[cfg(target_os = "linux")]
        handle.set_auto_detach_kernel_driver(true)?;
        handle
            .claim_interface(0)
            .context("claim FT232H USB interface")?;
        let mut device = Self {
            usb: handle,
            mask: 1 << pin,
            packet_size,
        };
        device.control(0, 0)?; // Reset, then purge RX and TX.
        device.control(0, 1)?;
        device.control(0, 2)?;
        device.control(9, 2)?; // Low bulk-read latency.
        device.control(11, 0)?;
        device.control(11, 0x0200 | u16::from(device.mask | 1))?;
        // Disable divide-by-five, adaptive and three-phase clocking and loopback.
        let divisor = ((60_000_000 / (2 * CLOCK)) - 1) as u16;
        let [lo, hi] = divisor.to_le_bytes();
        device.write(&[
            0x8a,
            0x97,
            0x8d,
            0x85,
            0x86,
            lo,
            hi,
            SET_LOW,
            0,
            device.mask | 1,
        ])?;
        tracing::info!(pin, "Opened FT232H");
        Ok(device)
    }

    fn control(&self, request: u8, value: u16) -> Result<()> {
        self.usb.write_control(
            rusb::request_type(rusb::Direction::Out, RequestType::Vendor, Recipient::Device),
            request,
            value,
            1,
            &[],
            TIMEOUT,
        )?;
        Ok(())
    }

    fn write(&mut self, mut data: &[u8]) -> Result<()> {
        while !data.is_empty() {
            let sent = self
                .usb
                .write_bulk(OUTPUT, &data[..data.len().min(16_384)], TIMEOUT)?;
            ensure!(sent > 0, "FT232H USB write made no progress");
            data = &data[sent..];
        }
        Ok(())
    }

    fn read_pin(&self) -> Result<u8> {
        let mut buffer = vec![0; usize::from(self.packet_size)];
        let deadline = Instant::now() + TIMEOUT;
        while let Some(time_left) = deadline.checked_duration_since(Instant::now()) {
            let len = self.usb.read_bulk(INPUT, &mut buffer, time_left)?;
            // Every FTDI USB packet starts with two modem status bytes.
            if len > 2 {
                ensure!(
                    len == 3,
                    "unexpected MPSSE acknowledgement: {:?}",
                    &buffer[2..len]
                );
                return Ok(buffer[2]);
            }
        }
        bail!("FT232H did not acknowledge final pulse")
    }
}

impl Transmitter for Ft232h {
    fn transmit(&mut self, pulses: &[Pulse], idle_high: bool, repeat: u32) -> Result<()> {
        let idle = if idle_high { self.mask } else { 0 };
        let first = encode(pulses.iter().copied(), self.mask);
        let repeats = (repeat > 1).then(|| {
            encode(
                std::iter::once((idle_high, REPEAT_GAP_NS)).chain(pulses.iter().copied()),
                self.mask,
            )
        });
        let result = (|| {
            self.write(&first)?;
            if let Some(repeats) = &repeats {
                for _ in 1..repeat {
                    self.write(repeats)?;
                }
            }
            self.write(&[SET_LOW, idle, self.mask | 1, GET_LOW, SEND_IMMEDIATE])?;
            ensure!(
                self.read_pin()? & self.mask == idle,
                "FT232H did not reach final idle level"
            );
            Ok(())
        })();
        if result.is_err() {
            let _ = self.write(&[SET_LOW, idle, self.mask | 1, SEND_IMMEDIATE]);
        }
        result
    }
}

fn encode(pulses: impl IntoIterator<Item = Pulse>, mask: u8) -> Vec<u8> {
    let mut output = Vec::new();
    let mut elapsed_ns = 0_u128;
    let mut ticks = 0;
    for (high, ns) in pulses {
        output.extend([SET_LOW, if high { mask } else { 0 }, mask | 1]);
        elapsed_ns += u128::from(ns);
        let end = (elapsed_ns * u128::from(CLOCK) + 500_000_000) / 1_000_000_000;
        let count = end.saturating_sub(ticks).max(1);
        ticks += count;
        let mut bytes = count / 8;
        while bytes > 0 {
            let chunk = bytes.min(65_536);
            output.push(CLOCK_BYTES);
            output.extend(((chunk - 1) as u16).to_le_bytes());
            bytes -= chunk;
        }
        if count % 8 != 0 {
            output.extend([CLOCK_BITS, (count % 8 - 1) as u8]);
        }
    }
    output
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn encodes_d7_and_fractional_ticks() {
        assert_eq!(
            encode([(true, 85_000), (false, 84_000)], 128),
            [
                SET_LOW,
                128,
                129,
                CLOCK_BYTES,
                0,
                0,
                CLOCK_BITS,
                0,
                SET_LOW,
                0,
                129,
                CLOCK_BYTES,
                0,
                0
            ]
        );
    }
}
