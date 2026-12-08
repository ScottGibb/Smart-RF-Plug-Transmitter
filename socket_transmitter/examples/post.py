"""Send an On or Off command to a plug."""

import argparse
import json
import os
from urllib.error import URLError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=str.lower, choices=("on", "off"))
    args = parser.parse_args()

    base_url = os.getenv("RF_BASE_URL", "http://127.0.0.1:60000").rstrip("/")
    plug_path = os.getenv("RF_PLUG_PATH", "/plugs/EasyOnEasyOff/C/10000")
    request = Request(
        base_url + plug_path,
        data=json.dumps({"state": args.state.title()}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            print(json.dumps(json.load(response), indent=2))
    except URLError as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
