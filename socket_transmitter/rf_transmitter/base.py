"""Interface shared by the RF transmitter backends."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

REPEAT_GAP_NS = 1_000_000


class Transmitter(ABC):
    @abstractmethod
    def transmit(
        self, pulses: Sequence[tuple[bool, int]], idle_high: bool, repeat: int = 1
    ) -> None:
        """Play (level, duration_ns) pulses, then restore the idle level."""

    @abstractmethod
    def close(self) -> None:
        """Release resources owned by the backend."""
