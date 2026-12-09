# Building Instructions

The file contains the instructions for scanning your own plugs and adding them to the flow diagrams in Node-Red.
As discussed in the README.md, the system uses Docker to containerise the critical subsystems.

## Capturing RF remote timings

Follow the [RF capture guide](docs/RF_CAPTURE.md) to record a remote and generate a YAML timing file in `plug_codes`.

## Build and run the Docker image

Build the Rust transmitter from the repository root of a regular clone. Run the Python scanner separately with uv.

```sh
docker build -t rf-transmitter:local .
```

Set the transmitter service's `image` to `rf-transmitter:local` in your Compose
file. The [example Compose file](docker-compose.yaml) uses that image by default.

```sh
docker compose up -d
```

If Compose runs on a different machine, load the image there first. See the
[Mac-to-Pi example](README.md#build-on-a-mac-and-run-on-a-raspberry-pi).

Release Please uses `rf-capture-v*` for the Python scanner and
`rf-transmitter-v*` for the Rust transmitter. The transmitter release includes the Raspberry Pi Docker image.

## Integration with Node Red

In terms of Integrating with Node-RED, you have to make sure the system's IP address running the SocketTransmitter container is put into the Node-RED flow. Otherwise, it will never connect. The project used the same Raspberry Pi for both Node-RED and the SocketTransmitter.
