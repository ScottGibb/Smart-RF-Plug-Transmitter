"""Replay recorded pulse sequences on a GPIO pin."""

import logging
import threading
import time

log = logging.getLogger("rf_transmitter")

# Idle time between repeats of a sequence (same as the old RETRY_TIME of 1 ms).
REPEAT_GAP_NS = 1_000_000


def _precise_sleep_ns(duration_ns):
    """Busy-wait for duration_ns. time.sleep() is too imprecise for RF timings."""
    end = time.perf_counter_ns() + duration_ns
    while time.perf_counter_ns() < end:
        pass


class RfTransmitter:
    """Drives an RF transmitter module connected to a GPIO pin (BOARD numbering)."""

    def __init__(self, pin):
        from RPi import GPIO  # imported here so --dry-run works off the Pi

        self._gpio = GPIO
        self._pin = pin
        self._lock = threading.Lock()  # only one transmission at a time
        GPIO.setmode(GPIO.BOARD)
        GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)
        log.info("Transmitting on pin %s", pin)

    def transmit(self, pulses, idle_high, repeat=1):
        """Play pulses, a sequence of (high, duration_ns), then return to idle."""
        with self._lock:
            try:
                for attempt in range(repeat):
                    if attempt:
                        self._gpio.output(self._pin, int(idle_high))
                        _precise_sleep_ns(REPEAT_GAP_NS)
                    for high, duration_ns in pulses:
                        self._gpio.output(self._pin, int(high))
                        _precise_sleep_ns(duration_ns)
            finally:
                self._gpio.output(self._pin, int(idle_high))

    def close(self):
        self._gpio.cleanup(self._pin)


class DryRunTransmitter:
    """Same interface as RfTransmitter, but only logs. For testing off the Pi."""

    def transmit(self, pulses, idle_high, repeat=1):
        total_ms = sum(duration for _, duration in pulses) / 1_000_000
        log.info(
            "DRY RUN: %d pulses x%d (%.3f ms per repeat)", len(pulses), repeat, total_ms
        )

    def close(self):
        pass
