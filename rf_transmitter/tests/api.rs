use std::{path::Path, sync::Arc};

use axum::{
    body::{to_bytes, Body},
    http::{Request, StatusCode},
    Router,
};
use serde_json::{json, Value};
use smart_rf_plug_transmitter::{
    http::{router, Service},
    plugs::{load_plugs, Pulse},
    transmitter::Transmitter,
};
use tower::ServiceExt;

struct TestRadio {
    fail: bool,
}
impl Transmitter for TestRadio {
    fn transmit(&mut self, pulses: &[Pulse], idle_high: bool, repeat: u32) -> anyhow::Result<()> {
        assert!(pulses.len() > 100);
        assert!(!idle_high);
        assert_eq!(repeat, 1);
        anyhow::ensure!(!self.fail, "test radio failure");
        Ok(())
    }
}

fn test_server(fail: bool) -> Router {
    let plugs = load_plugs(Path::new("plug_codes")).unwrap();
    router(Arc::new(Service::new(
        plugs,
        Box::new(TestRadio { fail }),
        1,
    )))
}

async fn request(app: &Router, path: &str, body: Option<&str>) -> (StatusCode, Value) {
    let mut request = Request::builder().uri(path);
    if body.is_some() {
        request = request
            .method("POST")
            .header("content-type", "application/json");
    }
    let response = app
        .clone()
        .oneshot(
            request
                .body(Body::from(body.unwrap_or_default().to_owned()))
                .unwrap(),
        )
        .await
        .unwrap();
    let status = response.status();
    let bytes = to_bytes(response.into_body(), 1_000_000).await.unwrap();
    (status, serde_json::from_slice(&bytes).unwrap())
}

#[tokio::test]
async fn existing_codes_and_http_contract() {
    let app = test_server(false);
    let path = "/PLUGS/easyonEasyoff/c/10000";
    let (status, version) = request(&app, "/version", None).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(version.as_object().unwrap().len(), 6);
    for field in ["compile_time", "tag_description", "last_author"] {
        assert!(version[field].is_string());
    }
    assert_eq!(version["commit_hash"].as_str().unwrap().len(), 10);
    assert!(version["schema_version"].is_u64());
    assert!(version["is_dirty_build"].is_boolean());
    let (status, index) = request(&app, "/plugs", None).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(index["plugs"].as_array().unwrap().len(), 20);
    assert!(index["plugs"].as_array().unwrap().iter().any(|entry| entry
        == &json!({
            "plug_type": "EasyOnEasyOff", "path": "/plugs/EasyOnEasyOff/C/10000",
            "supported_states": ["On", "Off"]
        })));
    assert_eq!(
        request(&app, path, None).await.1,
        json!({"maybe_state": "Unknown", "last_modified": null})
    );
    assert_eq!(
        request(&app, path, Some(r#"{"state":"Unknown"}"#)).await.0,
        StatusCode::UNPROCESSABLE_ENTITY
    );
    let (status, sent) = request(&app, path, Some(r#"{"State":"oN"}"#)).await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(sent["maybe_state"], "On");
    chrono::DateTime::parse_from_rfc3339(sent["last_modified"].as_str().unwrap()).unwrap();
    assert_eq!(request(&app, path, None).await.1, sent);
    assert_eq!(
        request(&app, path, Some(r#"{"state":"toggle"}"#)).await.0,
        StatusCode::UNPROCESSABLE_ENTITY
    );
    assert_eq!(
        request(&app, "/plugs/unknown", None).await.0,
        StatusCode::NOT_FOUND
    );
}

#[tokio::test]
async fn failed_replay_does_not_update_state() {
    let app = test_server(true);
    let path = "/plugs/EasyOnEasyOff/C/10000";
    assert_eq!(
        request(&app, path, Some(r#"{"state":"Off"}"#)).await.0,
        StatusCode::INTERNAL_SERVER_ERROR
    );
    assert_eq!(
        request(&app, path, None).await.1,
        json!({"maybe_state": "Unknown", "last_modified": null})
    );
}
