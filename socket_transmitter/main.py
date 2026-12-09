"""Start the RF plug transmitter and its HTTP server."""

import argparse
import logging
from pathlib import Path

import uvicorn
from pydantic import ValidationError

from HTTP.http import create_app
from plug_loader import load_plugs
from rf_transmitter import DryRunTransmitter, Ft232hTransmitter, RfTransmitter
from settings import TransmitterSettings

DEFAULT_CODES_DIR = Path(__file__).resolve().parent / "plug_codes"

log = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "-ip", "--ip_address", help="address to listen on (IP_ADDRESS, default: 0.0.0.0)"
    )
    parser.add_argument(
        "-p", "--port_number", type=int, help="port to listen on (PORT_NUMBER, default: 60000)"
    )
    parser.add_argument(
        "-pin",
        "--pin_number",
        type=int,
        help="RF transmitter pin, BOARD numbering (TSMT_PIN_NUMBER, default: 13)",
    )
    parser.add_argument(
        "--codes-dir",
        type=Path,
        default=DEFAULT_CODES_DIR,
        help="directory of plug YAML files (default: plug_codes next to this script)",
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="times to play each recorded sequence per request (default: 1)",
    )
    backend = parser.add_mutually_exclusive_group()
    backend.add_argument(
        "--dry-run",
        action="store_true",
        help="log transmissions instead of driving GPIO (for testing off the Pi)",
    )
    backend.add_argument(
        "--ft232h", action="store_true", help="transmit using the FT232H breakout"
    )
    parser.add_argument(
        "--ftdi-url", default="ftdi://ftdi:232h/1",
        help="FTDI device URL for --ft232h (default: %(default)s)",
    )
    parser.add_argument(
        "--ftdi-pin", type=int, choices=(1, 7), default=1,
        help="FT232H DATA pin, D1 or D7 (default: D1)",
    )
    args = parser.parse_args()
    overrides = {
        "ip_address": args.ip_address,
        "port_number": args.port_number,
        "TSMT_PIN_NUMBER": args.pin_number,
    }
    try:
        settings = TransmitterSettings(**{key: value for key, value in overrides.items() if value is not None})
    except ValidationError as error:
        parser.error(str(error))
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    try:
        plugs = load_plugs(args.codes_dir)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if not plugs:
        parser.error(f"no plug YAML files found in {args.codes_dir}")
    for plug in plugs.values():
        log.info("Loaded %s with %d codes", plug.name, len(plug.codes))

    if args.dry_run:
        transmitter = DryRunTransmitter()
    elif args.ft232h:
        try:
            transmitter = Ft232hTransmitter(args.ftdi_url, args.ftdi_pin)
        except RuntimeError as error:
            parser.error(str(error))
    else:
        transmitter = RfTransmitter(settings.pin_number)

    uvicorn.run(
        create_app(plugs, transmitter, args.repeat),
        host=settings.ip_address,
        port=settings.port_number,
    )


if __name__ == "__main__":
    main()
