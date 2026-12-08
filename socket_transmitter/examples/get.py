"""List plugs, read one plug's state, and show the server version."""

import json
import os
from urllib.error import URLError
from urllib.request import urlopen


def main():
    base_url = os.getenv("RF_BASE_URL", "http://127.0.0.1:60000").rstrip("/")
    plug_path = os.getenv("RF_PLUG_PATH", "/plugs/EasyOnEasyOff/C/10000")
    for path in ("/plugs", plug_path, "/version"):
        print(f"GET {path}", flush=True)
        try:
            with urlopen(base_url + path, timeout=30) as response:
                if response.headers.get_content_type() == "application/json":
                    print(json.dumps(json.load(response), indent=2))
                else:
                    print(response.read().decode().strip())
        except URLError as error:
            raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
