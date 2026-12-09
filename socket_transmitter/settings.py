"""Environment settings for the RF transmitter service."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class TransmitterSettings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True)

    ip_address: str = Field(default="0.0.0.0", min_length=1)
    port_number: int = Field(default=60000, ge=0, le=65535)
    pin_number: int = Field(default=13, ge=1, le=40, validation_alias="TSMT_PIN_NUMBER")
