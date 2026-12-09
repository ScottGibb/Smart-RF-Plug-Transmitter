use std::sync::Arc;

use axum::{
    extract::{rejection::JsonRejection, Path, State as AppState},
    http::StatusCode,
    Json,
};

use super::{
    data_types::{PlugIndex, SetState},
    ApiError, Service,
};
use crate::{
    plugs::{Command, PlugStatus},
    version::VersionResponse,
};

pub(super) async fn list_plugs(
    AppState(service): AppState<Arc<Service>>,
) -> Json<serde_json::Value> {
    let plugs = service
        .plugs
        .values()
        .map(|plug| PlugIndex {
            plug_type: &plug.plug_type,
            path: &plug.path,
            supported_states: Command::ALL
                .into_iter()
                .filter(|state| plug.commands.contains_key(state))
                .collect(),
        })
        .collect::<Vec<_>>();
    Json(serde_json::json!({ "plugs": plugs }))
}

fn lookup_key(prefix: &str, address: &str) -> Result<String, ApiError> {
    if !prefix.eq_ignore_ascii_case("plugs") {
        return Err(ApiError(StatusCode::NOT_FOUND, "Not Found".into()));
    }
    Ok(format!("/plugs/{}", address.to_lowercase()))
}

pub(super) async fn get_plug(
    AppState(service): AppState<Arc<Service>>,
    Path((prefix, address)): Path<(String, String)>,
) -> Result<Json<PlugStatus>, ApiError> {
    let key = lookup_key(&prefix, &address)?;
    tokio::task::spawn_blocking(move || {
        service
            .plugs
            .get(&key)
            .map(|plug| Json(plug.status().clone()))
            .ok_or_else(|| ApiError(StatusCode::NOT_FOUND, "Not Found".into()))
    })
    .await
    .map_err(|error| ApiError::internal(error.into()))?
}

pub(super) async fn set_plug(
    AppState(service): AppState<Arc<Service>>,
    Path((prefix, address)): Path<(String, String)>,
    body: Result<Json<SetState>, JsonRejection>,
) -> Result<Json<PlugStatus>, ApiError> {
    let key = lookup_key(&prefix, &address)?;
    if !service.plugs.contains_key(&key) {
        return Err(ApiError(StatusCode::NOT_FOUND, "Not Found".into()));
    }
    let body = body.map_err(|err| ApiError(StatusCode::UNPROCESSABLE_ENTITY, err.body_text()))?;
    service.send(key, body.state).await.map(Json)
}

pub(super) async fn version() -> Json<VersionResponse> {
    Json(VersionResponse::current())
}
