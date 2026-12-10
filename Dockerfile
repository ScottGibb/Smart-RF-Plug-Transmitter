FROM rust:1.100-bookworm AS build

WORKDIR /src/rf_transmitter
RUN --mount=type=bind,target=/src \
    CARGO_TARGET_DIR=/build cargo build --locked --release --no-default-features --features mqtt --bin rf-transmitter

FROM debian:bookworm-slim

WORKDIR /app
COPY --from=build /build/release/rf-transmitter /usr/local/bin/
COPY rf_transmitter/plug_codes ./plug_codes

ENV TSMT_PIN_NUMBER=13
EXPOSE 60000
CMD ["/usr/local/bin/rf-transmitter"]
