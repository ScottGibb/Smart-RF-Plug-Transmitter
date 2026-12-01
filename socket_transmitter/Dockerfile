FROM python:3.15-slim

WORKDIR /app

# RPi.GPIO only ships as source, so it needs a compiler
RUN apt-get update && \
	apt-get install -y --no-install-recommends curl ca-certificates build-essential && \
	rm -rf /var/lib/apt/lists/*

ADD https://astral.sh/uv/install.sh /uv-installer.sh
RUN sh /uv-installer.sh && rm /uv-installer.sh
ENV PATH="/root/.local/bin:${PATH}"

# Copy only the dependency manifests first so this layer
# is cached and skipped unless pyproject.toml/uv.lock change
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project

# Now copy the actual source and finish the install
COPY . .
RUN uv sync --locked

ENV TSMT_PIN_NUMBER=11
ENV PORT_NUMBER=60000

EXPOSE ${PORT_NUMBER}
CMD ["sh", "-c", "uv run --no-sync rf-transmitter --port_number ${PORT_NUMBER} --pin_number ${TSMT_PIN_NUMBER}"]