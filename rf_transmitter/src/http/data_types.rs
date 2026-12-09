use crate::plugs::Command;
use axum::{
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::{Deserialize, Serialize};

#[derive(Debug)]
pub struct ApiError(pub(super) StatusCode, pub(super) String);

impl ApiError {
    pub(super) fn internal(error: anyhow::Error) -> Self {
        tracing::error!(%error, "RF transmission failed");
        Self(
            StatusCode::INTERNAL_SERVER_ERROR,
            "RF transmission failed".into(),
        )
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        (self.0, Json(serde_json::json!({"detail": self.1}))).into_response()
    }
}

#[derive(Deserialize)]
pub(super) struct SetState {
    #[serde(alias = "State")]
    pub(super) state: Command,
}

#[derive(Serialize)]
pub(super) struct PlugIndex<'a> {
    pub(super) plug_type: &'a str,
    pub(super) path: &'a str,
    pub(super) supported_states: Vec<Command>,
}
