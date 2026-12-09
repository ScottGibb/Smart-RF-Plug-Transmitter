"""MQTT broker settings loaded from the application environment."""

import re
from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class MqttConfig(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MQTT_", frozen=True)

    host: str | None = None
    port: Annotated[int, Field(ge=1, le=65535)] = 1883
    topic_prefix: str = "smart-rf-transmitter"
    discovery_prefix: str = "homeassistant"
    username: str | None = None
    password: SecretStr | None = None

    @field_validator("topic_prefix")
    @classmethod
    def validate_topic_prefix(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
            raise ValueError("MQTT_TOPIC_PREFIX must contain only letters, digits, hyphens or underscores")
        return value

    @field_validator("discovery_prefix")
    @classmethod
    def validate_discovery_prefix(cls, value: str) -> str:
        if not value or re.search(r"[+#\x00]", value):
            raise ValueError("MQTT_DISCOVERY_PREFIX must be a valid MQTT topic prefix")
        return value
