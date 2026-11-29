# Building Instructions

The file contains the instructions for scanning your own plugs and adding them to the flow diagrams in Node-Red.
As discussed in the README.md, the system uses Docker to containerise the critical subsystems.

## Capturing RF remote timings

Follow the [RF capture guide](docs/RF_CAPTURE.md) to record a remote and generate a Python timing module in `plug_codes`.

## Setting Up the RF Transmitter Docker Container

The docker container is now built using docker compose as this means all the control is done using docker compose. This allows the simple shell script command to be used

```console
 docker-compose up -d
```

For more information regarding Docker and how to work with Dockerfiles, please consult the
[Docker Docs](https://docs.docker.com/).

## Integration with Node Red

In terms of Integrating with Node-RED, you have to make sure the system's IP address running the SocketTransmitter container is put into the Node-RED flow. Otherwise, it will never connect. The project used the same Raspberry Pi for both Node-RED and the SocketTransmitter.
