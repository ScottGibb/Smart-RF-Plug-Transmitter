mod data_types;
mod endpoints;

use axum::{http::StatusCode, routing::get, Router};

use crate::service::Service;
pub use data_types::ApiError;
use endpoints::{get_plug, list_plugs, set_plug, version};

pub fn router(service: Service) -> Router {
    Router::new()
        .route("/plugs", get(list_plugs))
        .route("/{prefix}/{*address}", get(get_plug).post(set_plug))
        .route("/version", get(version))
        .fallback(|| async { ApiError(StatusCode::NOT_FOUND, "Not Found".into()) })
        .with_state(service)
}
