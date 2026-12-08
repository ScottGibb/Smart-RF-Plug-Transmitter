"""Payloads published for Home Assistant MQTT discovery and availability."""

from enum import StrEnum
from typing import TypedDict

from HTTP.data_types import State


class Availability(StrEnum):
    ONLINE = "online"
    OFFLINE = "offline"


class DeviceInfo(TypedDict):
    identifiers: list[str]
    name: str


class SwitchDiscovery(TypedDict):
    name: None
    unique_id: str
    device: DeviceInfo
    availability_topic: str
    command_topic: str
    state_topic: str
    payload_on: State
    payload_off: State
    retain: bool
    qos: int
