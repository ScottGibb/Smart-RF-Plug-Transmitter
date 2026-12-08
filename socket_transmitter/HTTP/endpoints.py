"""Route registration and per-plug state."""

import logging
from datetime import UTC, datetime
from threading import Lock

from fastapi import HTTPException
from fastapi.responses import PlainTextResponse

from rf_transmitter import Transmitter

from .data_types import PlugStatus, SetState, State

log = logging.getLogger(__name__)


class PlugEndpoint:
    def __init__(self, path, plug, transmitter, repeat):
        self.path = path
        self.plug = plug
        self.transmitter = transmitter
        self.repeat = repeat
        self.commands = {}
        self._status = PlugStatus()
        self.on_state_change = None
        self._lock = Lock()

    def get_state(self) -> PlugStatus:
        with self._lock:
            return self._status

    def report_state(self, callback):
        with self._lock:
            callback(self._status.maybe_state)

    def set_state(self, request: SetState) -> PlugStatus:
        return self.send_state(request.state)

    def send_state(self, state: State) -> PlugStatus:
        pulses = self.commands.get(state)
        if pulses is None:
            raise HTTPException(422, f"No {state} code captured for this plug")

        with self._lock:
            log.info("Transmitting %s to %s", state, self.path)
            self.transmitter.transmit(pulses, self.plug.idle_high, self.repeat)
            self._status = PlugStatus(
                maybe_state=state, last_modified=datetime.now(UTC)
            )
            if self.on_state_change is not None:
                self.on_state_change(state)
            return self._status


def endpoint_path(plug_name, address):
    parts = [part.capitalize() for part in address.split("_")]
    return "/".join(["/plugs", plug_name, *parts])


def register_endpoints(app, plugs, transmitter: Transmitter, repeat):
    endpoints = {}
    for plug in plugs.values():
        for code, pulses in plug.codes.items():
            address, separator, button = code.rpartition("_")
            if not separator or not address or button.lower() not in ("on", "off"):
                continue
            state = State(button)
            path = endpoint_path(plug.name, address)
            key = path.lower()
            if key not in endpoints:
                endpoints[key] = PlugEndpoint(path, plug, transmitter, repeat)
            endpoint = endpoints[key]
            if endpoint.plug is not plug or state in endpoint.commands:
                raise ValueError(f"Conflicting {state} code for {path}")
            endpoint.commands[state] = pulses

    index = []
    for endpoint in endpoints.values():
        path = endpoint.path
        tag = [endpoint.plug.name]
        app.add_api_route(path, endpoint.get_state, methods=["GET"], tags=tag)
        app.add_api_route(path, endpoint.set_state, methods=["POST"], tags=tag)
        index.append({
            "plug_type": endpoint.plug.name,
            "path": path,
            "supported_states": [state for state in State if state in endpoint.commands],
        })

    @app.get("/plugs")
    def list_plugs():
        """List configured plug addresses and the commands available for each."""
        return {"plugs": index}

    @app.get("/version", response_class=PlainTextResponse)
    def version():
        return "Tag: x.x.x, SHA: xxxxx"

    return endpoints
