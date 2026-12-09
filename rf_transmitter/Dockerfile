FROM rust:1.97-bookworm AS build

WORKDIR /app
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo build --locked --release --no-default-features --features mqtt --bin rf-transmitter

FROM debian:bookworm-slim

WORKDIR /app
COPY --from=build /app/target/release/rf-transmitter /usr/local/bin/
COPY plug_codes ./plug_codes

ENV TSMT_PIN_NUMBER=13
EXPOSE 60000
CMD ["/usr/local/bin/rf-transmitter"]
