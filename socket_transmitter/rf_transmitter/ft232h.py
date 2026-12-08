"""Replay captured pulses through an FT232H."""

import logging
import threading

from .base import REPEAT_GAP_NS, Transmitter

log = logging.getLogger("rf_transmitter")


class Ft232hTransmitter(Transmitter):
    """Drive a data pin with pulses timed by the FT232H MPSSE clock."""

    SAMPLE_RATE = 100_000

    def __init__(self, url, pin=1):
        if pin not in (1, 7):
            raise ValueError("FT232H data pin must be D1 or D7")
        self._data_mask = 1 << pin
        self._outputs = self._data_mask | 1  # D0 carries the unused timing clock.
        try:
            from pyftdi.ftdi import Ftdi
            from pyftdi.usbtools import UsbToolsError
        except ImportError as error:
            raise RuntimeError("Install the ft232h extra with uv run --extra ft232h") from error

        self._ftdi = Ftdi()
        self._lock = threading.Lock()
        try:
            self._frequency = round(self._ftdi.open_mpsse_from_url(
                url, direction=self._outputs, frequency=self.SAMPLE_RATE
            ))
        except (OSError, ValueError, UsbToolsError) as error:
            if self._ftdi.is_connected:
                self._ftdi.close()
            raise RuntimeError(f"Cannot open FT232H at {url}: {error}") from error
        log.info("Transmitting on FT232H D%d at %d samples/s", pin, self._frequency)

    def _encode(self, pulses):
        """Set the data pin for each run and clock D0 to hold it for that duration."""
        ftdi = self._ftdi
        commands = bytearray()
        elapsed_ns = ticks = 0
        for high, duration_ns in pulses:
            commands.extend((ftdi.SET_BITS_LOW, self._data_mask if high else 0, self._outputs))
            elapsed_ns += duration_ns
            end = (elapsed_ns * self._frequency + 500_000_000) // 1_000_000_000
            count = max(1, end - ticks)
            ticks += count
            whole_bytes, bits = divmod(count, 8)
            while whole_bytes:
                chunk = min(whole_bytes, 65_536)
                commands.append(ftdi.CLK_BYTES_NO_DATA)
                commands.extend((chunk - 1).to_bytes(2, "little"))
                whole_bytes -= chunk
            if bits:
                commands.extend((ftdi.CLK_BITS_NO_DATA, bits - 1))
        return commands

    def transmit(self, pulses, idle_high, repeat=1):
        first = self._encode(pulses)
        repeated = self._encode([(idle_high, REPEAT_GAP_NS), *pulses]) if repeat > 1 else None
        ftdi = self._ftdi
        idle = self._data_mask if idle_high else 0
        with self._lock:
            ftdi.write_data(first)
            for _ in range(1, repeat):
                ftdi.write_data(repeated)
            # The queued read acknowledges that the waveform and final idle ran.
            ftdi.write_data(bytes((
                ftdi.SET_BITS_LOW, idle, self._outputs, ftdi.GET_BITS_LOW, ftdi.SEND_IMMEDIATE
            )))
            pins = ftdi.read_data_bytes(1, 4)
            if len(pins) != 1 or pins[0] & self._data_mask != idle:
                raise OSError("FT232H did not confirm the final idle level")

    def close(self):
        self._ftdi.close()
