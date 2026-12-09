//! List plugs, read one plug's state, and show the server version.

use std::{env, time::Duration};

use anyhow::{Context, Result};
use reqwest::Client;
use serde_json::Value;

#[tokio::main]
async fn main() -> Result<()> {
    let base_url = env::var("RF_BASE_URL").unwrap_or_else(|_| "http://127.0.0.1:60000".into());
    let base_url = base_url.trim_end_matches('/');
    let plug_path =
        env::var("RF_PLUG_PATH").unwrap_or_else(|_| "/plugs/EasyOnEasyOff/C/10000".into());
    let client = Client::builder().timeout(Duration::from_secs(30)).build()?;

    for path in ["/plugs", plug_path.as_str(), "/version"] {
        println!("GET {path}");
        let response = client
            .get(format!("{base_url}{path}"))
            .send()
            .await
            .with_context(|| format!("request {path}"))?
            .error_for_status()?;
        if path == "/version" {
            println!("{}", response.text().await?);
            continue;
        }
        let value: Value = response.json().await?;
        println!("{}", serde_json::to_string_pretty(&value)?);
    }
    Ok(())
}
