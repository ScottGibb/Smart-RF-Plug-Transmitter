use std::{fmt, str::FromStr};

use chrono::{DateTime, Utc};
use indexmap::IndexMap;
use serde::{de, Deserialize, Deserializer, Serialize};

pub type Pulse = (bool, u64);

#[derive(Debug, Default, Deserialize, Serialize)]
pub struct CaptureFile {
    pub plug: Option<String>,
    #[serde(default)]
    pub idle_high: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub timing: Option<ProtocolTiming>,
    #[serde(default, skip_serializing_if = "IndexMap::is_empty")]
    pub frames: IndexMap<String, String>,
    pub codes: IndexMap<String, Vec<Pulse>>,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct ProtocolTiming {
    pub short_us: u64,
    pub long_us: u64,
    pub gap_us: u64,
    pub pulses_per_frame: usize,
}

#[derive(Clone, Copy, Debug, Eq, PartialEq, Hash, Serialize)]
pub enum State {
    On,
    Off,
}

impl State {
    pub const ALL: [Self; 2] = [Self::On, Self::Off];

    pub fn as_str(self) -> &'static str {
        match self {
            Self::On => "On",
            Self::Off => "Off",
        }
    }
}

impl fmt::Display for State {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(self.as_str())
    }
}

impl FromStr for State {
    type Err = &'static str;

    fn from_str(value: &str) -> std::result::Result<Self, Self::Err> {
        if value.eq_ignore_ascii_case("on") {
            Ok(Self::On)
        } else if value.eq_ignore_ascii_case("off") {
            Ok(Self::Off)
        } else {
            Err("state must be On or Off")
        }
    }
}

impl<'de> Deserialize<'de> for State {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> std::result::Result<Self, D::Error> {
        String::deserialize(deserializer)?
            .parse()
            .map_err(de::Error::custom)
    }
}

#[derive(Clone, Debug, Default, Serialize)]
pub struct PlugStatus {
    pub maybe_state: Option<State>,
    pub last_modified: Option<DateTime<Utc>>,
}
