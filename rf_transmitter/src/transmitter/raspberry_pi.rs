use anyhow::{bail, Result};

use super::{Pulse, Transmitter, REPEAT_GAP_NS};

pub(super) struct PiGpio(rppal::gpio::OutputPin);

impl PiGpio {
    pub(super) fn open(pin: u8) -> Result<Self> {
        let bcm = match pin {
            3 => 2,
            5 => 3,
            7 => 4,
            8 => 14,
            10 => 15,
            11 => 17,
            12 => 18,
            13 => 27,
            15 => 22,
            16 => 23,
            18 => 24,
            19 => 10,
            21 => 9,
            22 => 25,
            23 => 11,
            24 => 8,
            26 => 7,
            27 => 0,
            28 => 1,
            29 => 5,
            31 => 6,
            32 => 12,
            33 => 13,
            35 => 19,
            36 => 16,
            37 => 26,
            38 => 20,
            40 => 21,
            _ => bail!("physical pin {pin} is not a GPIO pin"),
        };
        let output = rppal::gpio::Gpio::new()?.get(bcm)?.into_output_low();
        tracing::info!(pin, bcm, "Opened Raspberry Pi GPIO");
        Ok(Self(output))
    }

    fn run(&mut self, high: bool, ns: u64) {
        use std::time::{Duration, Instant};
        self.0.write(if high {
            rppal::gpio::Level::High
        } else {
            rppal::gpio::Level::Low
        });
        let start = Instant::now();
        let duration = Duration::from_nanos(ns);
        while start.elapsed() < duration {
            std::hint::spin_loop();
        }
    }
}

impl Transmitter for PiGpio {
    fn transmit(&mut self, pulses: &[Pulse], idle_high: bool, repeat: u32) -> Result<()> {
        for attempt in 0..repeat {
            if attempt > 0 {
                self.run(idle_high, REPEAT_GAP_NS);
            }
            for &(high, ns) in pulses {
                self.run(high, ns);
            }
        }
        self.run(idle_high, 0);
        Ok(())
    }
}
