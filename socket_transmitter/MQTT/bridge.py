"""Expose RF plug commands through Home Assistant MQTT discovery."""

import hashlib
import json
import logging
import re
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial

from fastapi import HTTPException
from paho.mqtt import client as mqtt

from HTTP.data_types import State
from HTTP.endpoints import PlugEndpoint

from .config import MqttConfig
from .data_types import Availability, SwitchDiscovery

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SwitchRoute:
    endpoint: PlugEndpoint
    discovery_topic: str
    payload: SwitchDiscovery


class MqttBridge:
    def __init__(self, endpoints: Mapping[str, PlugEndpoint], config: MqttConfig) -> None:
        self.config = config
        prefix = config.topic_prefix
        self.availability_topic = f"{prefix}/availability"
        self.routes: dict[str, SwitchRoute] = {}
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=prefix)
        self.client.will_set(self.availability_topic, Availability.OFFLINE, qos=1, retain=True)
        if config.username:
            password = config.password.get_secret_value() if config.password is not None else None
            self.client.username_pw_set(config.username, password)
        self.client.on_connect = self._connected
        self.client.on_connect_fail = self._connection_failed
        self.client.on_message = self._message

        for endpoint in endpoints.values():
            if endpoint.commands.keys() != set(State):
                continue
            address = endpoint.path.removeprefix("/plugs/")
            slug = re.sub(r"[^a-z0-9_-]", "_", address.lower())
            digest = hashlib.sha256(endpoint.path.encode()).hexdigest()[:8]
            identifier = f"{prefix}_{slug}_{digest}"
            command_topic = f"{prefix}/{slug}_{digest}/set"
            state_topic = f"{prefix}/{slug}_{digest}/state"
            name = address.replace("/", " ")
            payload: SwitchDiscovery = {
                "name": None,
                "unique_id": identifier,
                "device": {"identifiers": [identifier], "name": name},
                "availability_topic": self.availability_topic,
                "command_topic": command_topic,
                "state_topic": state_topic,
                "payload_on": State.ON,
                "payload_off": State.OFF,
                "retain": False,
                "qos": 1,
            }
            endpoint.on_state_change = partial(self._publish_state, state_topic)
            discovery_topic = f"{config.discovery_prefix}/switch/{identifier}/config"
            self.routes[command_topic] = SwitchRoute(endpoint, discovery_topic, payload)

        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rf-mqtt")
        self.closing = False

    def start(self, host: str) -> None:
        self.client.connect_async(host, self.config.port)
        self.client.loop_start()

    def close(self):
        self.closing = True
        self.executor.shutdown(wait=True, cancel_futures=True)
        try:
            if self.client.is_connected():
                message = self.client.publish(
                    self.availability_topic, Availability.OFFLINE, qos=1, retain=True
                )
                message.wait_for_publish(timeout=2)
        except RuntimeError:
            log.warning("MQTT disconnected before the offline status was sent")
        finally:
            self.client.disconnect()
            self.client.loop_stop()

    def _connection_failed(self, _client, _userdata):
        log.warning("Could not connect to MQTT broker %s:%s", self.config.host, self.config.port)

    def _connected(self, client, _userdata, _flags, reason_code, _properties):
        if reason_code.is_failure:
            log.warning("MQTT broker rejected the connection: %s", reason_code)
            return
        if self.closing:
            return
        log.info("Connected to MQTT broker %s:%s", self.config.host, self.config.port)
        self._submit(self._announce)
        if self.routes:
            client.subscribe([(topic, 1) for topic in self.routes])

    def _announce(self):
        for route in self.routes.values():
            self.client.publish(route.discovery_topic, json.dumps(route.payload), qos=1, retain=True)
            route.endpoint.report_state(partial(self._publish_state, route.payload["state_topic"]))
        self.client.publish(self.availability_topic, Availability.ONLINE, qos=1, retain=True)

    def _publish_state(self, topic: str, state: State | None) -> None:
        if self.client.is_connected():
            self.client.publish(
                topic, state.value if state is not None else "None", qos=1, retain=True
            )

    def _message(self, _client: mqtt.Client, _userdata: object, message: mqtt.MQTTMessage) -> None:
        route = self.routes.get(message.topic)
        if self.closing or message.retain or route is None:
            return
        endpoint = route.endpoint
        try:
            state = State(message.payload.decode("utf-8"))
        except ValueError:
            log.warning("Ignoring invalid MQTT state for %s", endpoint.path)
            return
        self._submit(self._transmit, endpoint, state)

    def _submit(self, task, *args):
        try:
            self.executor.submit(task, *args)
        except RuntimeError:
            if not self.closing:
                raise

    @staticmethod
    def _transmit(endpoint: PlugEndpoint, state: State) -> None:
        try:
            endpoint.send_state(state)
        except HTTPException as error:
            log.warning("MQTT command rejected for %s: %s", endpoint.path, error.detail)
        except Exception:
            log.exception("MQTT transmission failed for %s", endpoint.path)
