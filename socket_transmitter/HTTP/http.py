"""FastAPI app setup, lifespan, and middleware."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from MQTT.bridge import MqttBridge
from MQTT.config import MqttConfig
from rf_transmitter import Transmitter

from .endpoints import register_endpoints


def create_app(plugs, transmitter: Transmitter, repeat=1):
    @asynccontextmanager
    async def lifespan(_app):
        mqtt = None
        try:
            config = MqttConfig()
            if config.host:
                mqtt = MqttBridge(endpoints, config)
                mqtt.start(config.host)
            yield
        finally:
            try:
                if mqtt:
                    mqtt.close()
            finally:
                transmitter.close()

    app = FastAPI(title="RF Plug Transmitter", lifespan=lifespan)
    endpoints = register_endpoints(app, plugs, transmitter, repeat)

    @app.middleware("http")
    async def ignore_case(request, call_next):
        endpoint = endpoints.get(request.scope["path"].lower())
        if endpoint is not None:
            request.scope["path"] = endpoint.path
        return await call_next(request)

    return app
