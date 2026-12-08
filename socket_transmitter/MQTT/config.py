"""MQTT broker settings loaded from the application environment."""

import os
import re
from dataclasses import dataclass, field
from typing import Self


@dataclass(frozen=True)
class MqttConfig:
    host: str
    port: int = 1883
    topic_prefix: str = "smart-rf-transmitter"
    discovery_prefix: str = "homeassistant"
    username: str | None = None
    password: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", self.topic_prefix):
            raise ValueError(
                "MQTT_TOPIC_PREFIX must contain only letters, digits, hyphens or underscores"
            )
        if not self.discovery_prefix or re.search(r"[+#\x00]", self.discovery_prefix):
            raise ValueError("MQTT_DISCOVERY_PREFIX must be a valid MQTT topic prefix")
        if not 1 <= self.port <= 65535:
            raise ValueError("MQTT_PORT must be between 1 and 65535")

    @classmethod
    def from_env(cls) -> Self | None:
        host = os.environ.get("MQTT_HOST")
        if not host:
            return None
        return cls(
            host=host,
            port=int(os.environ.get("MQTT_PORT", "1883")),
            topic_prefix=os.environ.get("MQTT_TOPIC_PREFIX", "smart-rf-transmitter"),
            discovery_prefix=os.environ.get("MQTT_DISCOVERY_PREFIX", "homeassistant"),
            username=os.environ.get("MQTT_USERNAME"),
            password=os.environ.get("MQTT_PASSWORD"),
        )
