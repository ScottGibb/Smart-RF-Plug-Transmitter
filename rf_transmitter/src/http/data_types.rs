use crate::{plugs::Command, service::CommandError};
use axum::{
    http::StatusCode,
    response::{IntoResponse, Response},
    Json,
};
use serde::{Deserialize, Serialize};

#[derive(Debug)]
pub struct ApiError(pub(super) StatusCode, pub(super) String);

impl From<CommandError> for ApiError {
    fn from(error: CommandError) -> Self {
        match error {
            CommandError::UnknownPlug => Self(StatusCode::NOT_FOUND, "Not Found".into()),
            CommandError::Unsupported(command) => Self(
                StatusCode::UNPROCESSABLE_ENTITY,
                format!("No {command} code captured for this plug"),
            ),
            CommandError::QueueFull => Self(
                StatusCode::SERVICE_UNAVAILABLE,
                "RF transmitter queue is full".into(),
            ),
            CommandError::Unavailable => Self(
                StatusCode::SERVICE_UNAVAILABLE,
                "RF transmitter is unavailable".into(),
            ),
            CommandError::TransmissionFailed => Self(
                StatusCode::INTERNAL_SERVER_ERROR,
                "RF transmission failed".into(),
            ),
        }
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
