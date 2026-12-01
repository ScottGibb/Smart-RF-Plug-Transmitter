"""HTTP server that exposes one endpoint per plug button.

Every YAML file in the plug codes directory is one plug type, and every code in
it becomes a POST endpoint: /plugs/<plug>/<channel>/<button>, for example
POST /plugs/EasyOnEasyOff/a1/on
"""

import argparse
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from plug_loader import load_plugs
from rf_transmitter import DryRunTransmitter, RfTransmitter

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 60000
DEFAULT_PIN = 11
DEFAULT_CODES_DIR = Path(__file__).resolve().parent / "plug_codes"

log = logging.getLogger("server")


def endpoint_path(plug_name, code):
    """Each part of the code name becomes a path segment: a_1_on -> /plugs/<plug>/A/1/On
    (group A, channel 1, ON)."""
    parts = [
        part.upper() if len(part) == 1 else part.capitalize()
        for part in code.split("_")
    ]
    return "/".join(["/plugs", plug_name, *parts])


def make_handler(plug, code, pulses, transmitter, repeat):
    def handler():
        log.info("Transmitting %s %s", plug.name, code)
        transmitter.transmit(pulses, plug.idle_high, repeat)
        return {
            "plug": plug.name,
            "code": code,
            "pulses": len(pulses),
            "repeat": repeat,
        }

    return handler


def create_app(plugs, transmitter, repeat=1):
    @asynccontextmanager
    async def lifespan(_app):
        yield
        transmitter.close()

    app = FastAPI(title="RF Plug Transmitter", lifespan=lifespan)
    index = {}
    for plug in plugs.values():
        index[plug.name] = []
        for code, pulses in plug.codes.items():
            path = endpoint_path(plug.name, code)
            app.add_api_route(
                path,
                make_handler(plug, code, pulses, transmitter, repeat),
                methods=["POST"],
                name=f"{plug.name}_{code}",
                tags=[plug.name],
                summary=f"Transmit {code} for {plug.name}",
            )
            index[plug.name].append(path)

    @app.get("/plugs")
    def list_plugs():
        """List every plug type and its endpoints."""
        return index

    # Accept any capitalisation, so /plugs/easyoneasyoff/a1/on works as well as /plugs/EasyOnEasyOff/A1/On.
    canonical = {path.lower(): path for paths in index.values() for path in paths}

    @app.middleware("http")
    async def ignore_case(request, call_next):
        path = request.scope["path"]
        request.scope["path"] = canonical.get(path.lower(), path)
        return await call_next(request)

    return app


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "-ip", "--ip_address", default=DEFAULT_HOST, help="address to listen on"
    )
    parser.add_argument(
        "-p", "--port_number", default=DEFAULT_PORT, type=int, help="port to listen on"
    )
    parser.add_argument(
        "-pin",
        "--pin_number",
        default=DEFAULT_PIN,
        type=int,
        help="RF transmitter pin, BOARD numbering (default: %(default)s)",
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
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="log transmissions instead of driving GPIO (for testing off the Pi)",
    )
    args = parser.parse_args()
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

    transmitter = (
        DryRunTransmitter() if args.dry_run else RfTransmitter(args.pin_number)
    )
    uvicorn.run(
        create_app(plugs, transmitter, args.repeat),
        host=args.ip_address,
        port=args.port_number,
    )


if __name__ == "__main__":
    main()
