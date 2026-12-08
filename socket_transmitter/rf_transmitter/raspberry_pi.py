"""Replay captured pulses on Raspberry Pi GPIO."""

import logging
import threading
import time

from .base import REPEAT_GAP_NS, Transmitter

log = logging.getLogger("rf_transmitter")


def _precise_sleep_ns(duration_ns):
    """Busy-wait for duration_ns. time.sleep() is too imprecise for RF timings."""
    end = time.perf_counter_ns() + duration_ns
    while time.perf_counter_ns() < end:
        pass


class RfTransmitter(Transmitter):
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
