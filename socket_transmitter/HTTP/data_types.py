"""Request and response models for the plug API."""

from datetime import datetime
from enum import StrEnum

from pydantic import AliasChoices, BaseModel, Field


class State(StrEnum):
    ON = "On"
    OFF = "Off"

    @classmethod
    def _missing_(cls, value):
        if isinstance(value, str):
            return {"on": cls.ON, "off": cls.OFF}.get(value.lower())
        return None


class SetState(BaseModel):
    state: State = Field(validation_alias=AliasChoices("state", "State"))


class PlugStatus(BaseModel):
    maybe_state: State | None = None
    last_modified: datetime | None = None
