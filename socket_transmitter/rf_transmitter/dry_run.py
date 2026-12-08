"""Log captured pulses without transmitting."""

import logging

from .base import Transmitter

log = logging.getLogger("rf_transmitter")


class DryRunTransmitter(Transmitter):
    """Same interface as RfTransmitter, but only logs. For testing off the Pi."""

    def transmit(self, pulses, idle_high, repeat=1):
        total_ms = sum(duration for _, duration in pulses) / 1_000_000
        log.info(
            "DRY RUN: %d pulses x%d (%.3f ms per repeat)", len(pulses), repeat, total_ms
        )

    def close(self):
        pass
