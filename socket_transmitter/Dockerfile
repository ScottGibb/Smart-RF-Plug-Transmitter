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

ENV TSMT_PIN_NUMBER=13

EXPOSE 60000
CMD ["/app/.venv/bin/rf-transmitter"]
