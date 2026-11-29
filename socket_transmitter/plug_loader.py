"""Load RF plug definitions from the YAML files written by rf-capture."""

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Plug:
    name: str
    idle_high: bool
    codes: dict  # code name -> list of (high, duration_ns)


def _parse_pulses(path, code, raw):
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{path}: code {code!r} must be a non-empty list of pulses")
    pulses = []
    for pulse in raw:
        if not (isinstance(pulse, list) and len(pulse) == 2):
            raise ValueError(
                f"{path}: code {code!r} has a pulse that is not [high, duration_ns]"
            )
        high, duration = pulse
        if not isinstance(high, bool):
            raise ValueError(f"{path}: code {code!r} has a non-boolean level {high!r}")
        if not isinstance(duration, int) or isinstance(duration, bool) or duration <= 0:
            raise ValueError(
                f"{path}: code {code!r} has an invalid duration {duration!r}"
            )
        pulses.append((high, duration))
    return pulses


def load_plug(path):
    path = Path(path)
    with path.open(encoding="utf-8") as source:
        data = yaml.safe_load(source)
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("codes"), dict)
        or not data["codes"]
    ):
        raise ValueError(f"{path}: expected a 'codes' mapping with at least one code")
    idle_high = data.get("idle_high", False)
    if not isinstance(idle_high, bool):
        raise ValueError(f"{path}: idle_high must be true or false")
    codes = {
        str(code): _parse_pulses(path, code, raw) for code, raw in data["codes"].items()
    }
    return Plug(
        name=str(data.get("plug") or path.stem), idle_high=idle_high, codes=codes
    )


def load_plugs(directory):
    """Load every *.yaml / *.yml file in directory. Returns {plug name: Plug}."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError(f"{directory} is not a directory")
    plugs = {}
    for path in sorted([*directory.glob("*.yaml"), *directory.glob("*.yml")]):
        plug = load_plug(path)
        if plug.name in plugs:
            raise ValueError(f"{path}: duplicate plug name {plug.name!r}")
        plugs[plug.name] = plug
    return plugs
