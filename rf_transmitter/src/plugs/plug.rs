use std::sync::{Mutex, MutexGuard};

use anyhow::{Context, Result};
use chrono::Utc;
use indexmap::IndexMap;

use super::{Command, PlugStatus, Pulse};
use crate::transmitter::Transmitter;

pub struct Plug {
    pub path: String,
    pub plug_type: String,
    pub idle_high: bool,
    pub commands: IndexMap<Command, Vec<Pulse>>,
    status: Mutex<PlugStatus>,
}

impl Plug {
    pub(super) fn new(path: String, plug_type: String, idle_high: bool) -> Self {
        Self {
            path,
            plug_type,
            idle_high,
            commands: IndexMap::new(),
            status: Mutex::new(PlugStatus::default()),
        }
    }

    pub fn status(&self) -> MutexGuard<'_, PlugStatus> {
        self.status.lock().expect("plug status lock poisoned")
    }

    pub fn send(
        &self,
        transmitter: &Mutex<Box<dyn Transmitter>>,
        state: Command,
        repeat: u32,
        publish: impl FnOnce(&PlugStatus),
    ) -> Result<PlugStatus> {
        let pulses = self
            .commands
            .get(&state)
            .with_context(|| format!("No {state} code captured for this plug"))?;
        let mut status = self.status();
        tracing::info!(path = self.path, %state, "Transmitting");
        transmitter
            .lock()
            .map_err(|_| anyhow::anyhow!("RF transmitter lock poisoned"))?
            .transmit(pulses, self.idle_high, repeat)?;
        *status = PlugStatus {
            maybe_state: state.into(),
            last_modified: Some(Utc::now()),
        };
        publish(&status);
        Ok(status.clone())
    }
}

pub type Plugs = IndexMap<String, Plug>;
