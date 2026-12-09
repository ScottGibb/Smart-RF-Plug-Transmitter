//! Send an On or Off command to a plug.

use std::{env, time::Duration};

use anyhow::{Context, Result};
use clap::Parser;
use reqwest::Client;
use serde_json::{json, Value};
use smart_rf_plug_transmitter::plugs::Command;

#[derive(Parser)]
#[command(about = "Send an On or Off command to a plug")]
struct Args {
    state: Command,
}

#[tokio::main]
async fn main() -> Result<()> {
    let args = Args::parse();
    let base_url = env::var("RF_BASE_URL").unwrap_or_else(|_| "http://127.0.0.1:60000".into());
    let base_url = base_url.trim_end_matches('/');
    let plug_path =
        env::var("RF_PLUG_PATH").unwrap_or_else(|_| "/plugs/EasyOnEasyOff/C/10000".into());
    let client = Client::builder().timeout(Duration::from_secs(30)).build()?;

    let response = client
        .post(format!("{base_url}{plug_path}"))
        .json(&json!({ "state": args.state }))
        .send()
        .await
        .with_context(|| format!("request {plug_path}"))?
        .error_for_status()?;
    let value: Value = response.json().await?;
    println!("{}", serde_json::to_string_pretty(&value)?);
    Ok(())
}
