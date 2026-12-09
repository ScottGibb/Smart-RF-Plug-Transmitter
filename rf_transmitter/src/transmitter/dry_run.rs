use anyhow::Result;

use super::{Pulse, Transmitter};

pub(super) struct DryRun;

impl Transmitter for DryRun {
    fn transmit(&mut self, pulses: &[Pulse], idle_high: bool, repeat: u32) -> Result<()> {
        tracing::info!(pulses = pulses.len(), idle_high, repeat, "Dry-run RF");
        Ok(())
    }
}
