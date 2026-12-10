use serde::Serialize;
use sha2::{Digest, Sha256};

use crate::plugs::{Command, Plug};

#[derive(Serialize)]
struct Device {
    identifiers: [String; 1],
    name: String,
}

#[derive(Serialize)]
pub(super) struct Discovery {
    name: Option<String>,
    unique_id: String,
    device: Device,
    availability_topic: String,
    pub(super) command_topic: String,
    pub(super) state_topic: String,
    payload_on: Command,
    payload_off: Command,
    retain: bool,
    qos: u8,
}

pub(super) struct Switch {
    pub(super) discovery_topic: String,
    pub(super) discovery: Discovery,
}

impl Switch {
    pub(super) fn new(plug: &Plug, prefix: &str, discovery_prefix: &str) -> Option<Self> {
        if !Command::ALL
            .iter()
            .all(|state| plug.commands.contains_key(state))
        {
            return None;
        }
        let address = plug.path.strip_prefix("/plugs/")?;
        let slug: String = address
            .to_lowercase()
            .chars()
            .map(|ch| {
                if ch.is_ascii_alphanumeric() || ch == '_' || ch == '-' {
                    ch
                } else {
                    '_'
                }
            })
            .collect();
        let digest = Sha256::digest(plug.path.as_bytes());
        let hash_prefix = u32::from_be_bytes([digest[0], digest[1], digest[2], digest[3]]);
        let suffix = format!("{slug}_{hash_prefix:08x}");
        let id = format!("{prefix}_{suffix}");
        Some(Self {
            discovery_topic: format!("{discovery_prefix}/switch/{id}/config"),
            discovery: Discovery {
                name: None,
                unique_id: id.clone(),
                device: Device {
                    identifiers: [id],
                    name: address.replace('/', " "),
                },
                availability_topic: format!("{prefix}/availability"),
                command_topic: format!("{prefix}/{suffix}/set"),
                state_topic: format!("{prefix}/{suffix}/state"),
                payload_on: Command::On,
                payload_off: Command::Off,
                retain: false,
                qos: 1,
            },
        })
    }
}
