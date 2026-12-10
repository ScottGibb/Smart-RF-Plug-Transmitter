use std::sync::Mutex;

use chrono::Utc;
use indexmap::IndexMap;

use super::{Command, PlugStatus, Pulse};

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

    pub fn status(&self) -> PlugStatus {
        self.status
            .lock()
            .expect("plug status lock poisoned")
            .clone()
    }

    pub(crate) fn record_sent(&self, command: Command) -> PlugStatus {
        let status = PlugStatus {
            maybe_state: command.into(),
            last_modified: Some(Utc::now()),
        };
        *self.status.lock().expect("plug status lock poisoned") = status.clone();
        status
    }
}

pub type Plugs = IndexMap<String, Plug>;
