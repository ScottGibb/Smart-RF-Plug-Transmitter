use std::{
    fs::{self, File},
    io::BufReader,
    path::{Path, PathBuf},
};

use anyhow::{bail, ensure, Context, Result};
use indexmap::IndexMap;

use super::{CaptureFile, Command, Plug, Plugs};

pub fn default_codes_dir() -> PathBuf {
    let local = Path::new("plug_codes");
    if local.is_dir() {
        local.into()
    } else {
        Path::new("rf_transmitter/plug_codes").into()
    }
}

pub fn read_capture(path: &Path) -> Result<CaptureFile> {
    let read = BufReader::new(File::open(path)?);
    let capture: CaptureFile =
        serde_yaml_ng::from_reader(read).with_context(|| format!("read {}", path.display()))?;
    ensure!(
        !capture.codes.is_empty(),
        "{} has no captured codes",
        path.display()
    );
    for (code, pulses) in &capture.codes {
        ensure!(
            !pulses.is_empty() && pulses.iter().all(|&(_, ns)| ns > 0),
            "{}: {code} must contain pulses of positive duration",
            path.display()
        );
    }
    Ok(capture)
}

pub fn load_plugs(directory: &Path) -> Result<Plugs> {
    let entries = fs::read_dir(directory)
        .with_context(|| format!("open capture directory {}", directory.display()))?;
    let mut files = Vec::new();
    for entry in entries {
        let path = entry?.path();
        if matches!(
            path.extension().and_then(|ext| ext.to_str()),
            Some("yaml" | "yml")
        ) {
            files.push(path);
        }
    }
    files.sort();
    ensure!(
        !files.is_empty(),
        "no plug YAML files found in {}",
        directory.display()
    );
    let mut plugs = IndexMap::new();
    let mut remotes = std::collections::HashSet::new();
    for file in files {
        let capture = read_capture(&file)?;
        let plug_type = capture
            .plug
            .filter(|name| !name.is_empty())
            .unwrap_or_else(|| {
                file.file_stem()
                    .unwrap_or_default()
                    .to_string_lossy()
                    .into_owned()
            });
        ensure!(
            remotes.insert(plug_type.clone()),
            "duplicate plug name {plug_type:?}"
        );
        for (code, pulses) in capture.codes {
            let Some((address, button)) = code.rsplit_once('_') else {
                continue;
            };
            let Ok(state) = button.parse::<Command>() else {
                continue;
            };
            if address.is_empty() {
                continue;
            }
            let address = address
                .split('_')
                .map(capitalize)
                .collect::<Vec<_>>()
                .join("/");
            let path = format!("/plugs/{plug_type}/{address}");
            let plug: &mut Plug = plugs
                .entry(path.to_lowercase())
                .or_insert_with(|| Plug::new(path.clone(), plug_type.clone(), capture.idle_high));
            if plug.plug_type != plug_type || plug.commands.insert(state, pulses).is_some() {
                bail!("Conflicting {state} code for {path}");
            }
        }
    }
    Ok(plugs)
}

fn capitalize(value: &str) -> String {
    let mut chars = value.chars();
    chars
        .next()
        .into_iter()
        .flat_map(char::to_uppercase)
        .chain(chars.flat_map(char::to_lowercase))
        .collect()
}
