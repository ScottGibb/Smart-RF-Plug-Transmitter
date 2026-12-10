# Converting Old RF Plugs to Smart Plugs with Node-RED and Docker

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0) [![MegaLinter](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/actions/workflows/mega-linter.yaml/badge.svg)](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/actions/workflows/mega-linter.yaml)
[![Continuous Build](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/actions/workflows/continuous-build.yaml/badge.svg)](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/actions/workflows/continuous-build.yaml)

![Languages and Tools](docs/languages-and-tools.drawio.svg)

*Rust logo © The Rust Foundation, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).*

## Summary

This project contains a system in which regular RF plugs can be used alongside smart plugs. This allows users to reuse
their old RF plugs as new smart plugs. Preventing e-waste and saving money. To do this, the following systems are needed:

- Smart Home Agent (Alexa, Google Home)
- [Node-RED](https://nodered.org/)
- Raspberry Pi

## Architecture

The system works using a Raspberry Pi as the central control system, which is running both Node-RED and the Rust RF transmitter. These are running in their own docker container to allow for better modularisation.

![System Architecture](docs/system-architecture.drawio.svg)

The Alexa devices are connected over the network using any IP link. Everything should work as long as the devices are on the same network as the Raspberry Pi running Node-RED.

- The Raspberry Pi is then connected to the 433MHz Transmitter module via the 5V, GND and Transmit pins.
- Node-RED can send HTTP requests to the transmitter. The transmitter uses captured timings to send the selected command over 433 MHz.
- The system is built such that when the SocketTransmitter container is up and running, it never needs to be taken down.

## Node-RED Flows

Import [the RF Plugs flow](Node-Red/flows.json) into Node-RED. The HTTP Request nodes
use the transmitter at `http://192.168.0.68:60000`. Adjust their URLs if your
transmitter uses a different address.

Living Room TV controls `A/10000`, Desk controls both `B/10000` and `C/10000`,
and Bedroom TV controls `D/10000`. The remaining plug requests, plug list, and version
requests are available on the canvas for future wiring.

## Parts

The parts required for the project are listed below:

- [Easy On Easy Off Plugs](https://www.amazon.co.uk/Home-Easy-Remote-Control-Socket/dp/B00KC7AHMM)
- [433MHz Transmitter Receiver Pack](https://www.aliexpress.com/item/4000018571977.html?spm=a2g0o.productlist.0.0.76831160l0sedh&algo_pvid=4ed97a32-f054-4d1c-8f60-14a1a476c9e2&algo_exp_id=4ed97a32-f054-4d1c-8f60-14a1a476c9e2-1&pdp_ext_f=%7B%22sku_id%22%3A%2210000000043504110%22%7D&pdp_pi=-1%3B0.61%3B-1%3B-1%40salePrice%3BGBP%3Bsearch-mainSearch)
- [Raspberry Pi Foundation](https://www.raspberrypi.org/)
- [Logic Analyser](https://www.amazon.co.uk/gp/product/B00DAYAREW/ref=ppx_yo_dt_b_search_asin_image?ie=UTF8&psc=1)
- [3D Printed Transmitter Case](https://www.thingiverse.com/thing:5409419)

## Capturing RF Remote Timings

The Python scanner records buttons with sigrok and writes YAML to `rf_transmitter/plug_codes`. See the [RF capture guide](docs/RF_CAPTURE.md).

```sh
uv run --locked --project rf_scanner rf-capture
```

## Try it on a Mac with an FT232H

For D7 wiring, connect **D7 / ADBUS7** on the FT232H to **DATA** on the 433 MHz transmitter
module, and connect their grounds. Power the RF module at its rated voltage
and check that its DATA input accepts 3.3 V logic. Leave **D0 / SCK** disconnected
from the RF module. The FT232H uses a 100 kHz clock for pulse timing (10 µs steps).

```sh
brew install libftdi pkg-config
TRANSMITTER=ft232h FTDI_PIN=7 IP_ADDRESS=127.0.0.1 \
  cargo run --locked --manifest-path rf_transmitter/Cargo.toml --features ft232h --bin rf-transmitter
```

The `ft232h` build feature enables USB support. Use `FTDI_PIN=1` for D1 wiring
(the default) and `FTDI_URL=ftdi://ftdi:232h:SERIAL/1` to select a specific
breakout. Set `TRANSMITTER=dry-run` for software-only testing. Raspberry Pi GPIO
is the default backend.

From another terminal at the repository root:

```sh
cargo run --locked --manifest-path rf_transmitter/Cargo.toml --example get
cargo run --locked --manifest-path rf_transmitter/Cargo.toml --example post -- on
cargo run --locked --manifest-path rf_transmitter/Cargo.toml --example post -- off
```

The examples default to `/plugs/EasyOnEasyOff/C/10000` on localhost port 60000.
Set `RF_BASE_URL` or `RF_PLUG_PATH` to target a different server or plug.

## Build version

`GET /version` returns the Commitment Issues metadata as JSON.

## Transmitter settings

Set `IP_ADDRESS` and `PORT_NUMBER` to change the HTTP listener (defaults
`0.0.0.0` and `60000`). Use `TSMT_PIN_NUMBER` for the Pi’s physical header pin
(default `13`), `CODES_DIR` for an alternate YAML directory, and `REPEAT` for
the number of replays per command (default `1`).

HTTP and MQTT share a queue. Set `TRANSMITTER_QUEUE_SIZE` for the number of pending
commands (default `10`). A size of `0` accepts commands only when the worker is
ready. When the queue is full, HTTP returns `503` and MQTT logs rejected commands.
GET shows the last successful send and its timestamp during replay.

## Home Assistant MQTT

MQTT support is built in by default. Set `MQTT_HOST` to the broker used by Home Assistant. Plug addresses with both
On and Off captures appear automatically as switches.

`MQTT_PORT` defaults to `1883`. Set `MQTT_USERNAME` and `MQTT_PASSWORD` if needed,
`MQTT_DISCOVERY_PREFIX` if Home Assistant uses a custom prefix, or
`MQTT_TOPIC_PREFIX` to distinguish multiple transmitters.

To build without MQTT, pass `--no-default-features` to Cargo. Add
`--features ft232h` if you still want USB transmitter support.

## Install a release on a 64-bit Raspberry Pi 4

Find the `rf-transmitter-vX.Y.Z` tag on the [GitHub Releases page](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/releases)
and copy its `rf-transmitter-linux-arm64.tar` asset to the Pi. Confirm
`uname -m` prints `aarch64`. Use the release version in the image tag
(`rf-transmitter:vX.Y.Z`). Stop any previous transmitter using port 60000
before starting the container.

```sh
docker image load -i rf-transmitter-linux-arm64.tar
docker run -d --name smart-rf-transmitter --restart unless-stopped --privileged \
  -e TSMT_PIN_NUMBER=13 -p 60000:60000 rf-transmitter:vX.Y.Z
```

Set `TSMT_PIN_NUMBER` to the physical header pin connected to DATA.

## Build on a Mac and run on a Raspberry Pi

Start Docker Desktop on the Mac. On the Pi, run `uname -m` to check the
architecture. These commands target a 64-bit Pi running `aarch64`. Replace
`your-user@192.168.0.68` with your Pi’s SSH login.

On the Mac, build from the repository root of a regular clone.

```sh
docker buildx build --platform linux/arm64 --load -t rf-transmitter:local .
docker image save -o /tmp/smart-rf-transmitter-arm64.tar rf-transmitter:local
scp /tmp/smart-rf-transmitter-arm64.tar your-user@192.168.0.68:~/
```

On the Pi, load the image and set the transmitter service’s `image` to
`rf-transmitter:local` in your Compose file. The [example](docker-compose.yaml)
uses that tag and physical pin 13 by default.

```sh
docker image load -i ~/smart-rf-transmitter-arm64.tar
docker compose up -d
curl --fail http://127.0.0.1:60000/plugs
```

[Docker multi-platform builds](https://docs.docker.com/build/building/multi-platform/) ·
[Docker image load](https://docs.docker.com/reference/cli/docker/image/load/)

## Software Requirements

For the project to work, the following software is needed:

- [Node-RED](https://nodered.org/)
- [node-red-contrib-alexa-home-skill](https://flows.nodered.org/node/node-red-contrib-alexa-home-skill)
- [Portainer](https://www.portainer.io/)
- [Docker](https://www.docker.com/)

## Inspirations

The following projects inspired this project:

- [RF 433 MHZ (Raspberry Pi)](https://www.instructables.com/RF-433-MHZ-Raspberry-Pi/)
