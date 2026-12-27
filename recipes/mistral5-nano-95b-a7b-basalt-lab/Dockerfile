# The ARM64 release is built for SM121 on Ubuntu 24.04 with CUDA 13.0.2.
ARG BASE_IMAGE=nvcr.io/nvidia/cuda:13.0.2-runtime-ubuntu24.04@sha256:bbfc230dfd4c3bb2eadacdc22cb7e2ea3453e93bb3ee40e241357eb0bcd5c6a6
FROM ${BASE_IMAGE}
COPY --from=ghcr.io/astral-sh/uv:0.12.2@sha256:1ce806782bb93f8d0c5d064f85b0211ad3ec25d3b7b552e1bb890adae33fd3e1 /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl libgomp1 python3 && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/basalt
ARG BASALT_VERSION=v0.11.0
RUN curl -fSL --retry 3 "https://github.com/jesdga95/basalt/releases/download/${BASALT_VERSION}/basalt-${BASALT_VERSION}-linux-arm64.tar.gz" -o /tmp/basalt.tar.gz && \
    echo "bb0a8b880d118b54238ae6a092bdcb74f05839545360c92849776731c3321bdb  /tmp/basalt.tar.gz" | sha256sum -c - && \
    tar -xzf /tmp/basalt.tar.gz --strip-components=1 && rm /tmp/basalt.tar.gz && \
    test -x bin/basalt && uv sync --frozen --no-dev --no-cache --python /usr/bin/python3

# Keep the download tool out of the engine's locked Python environment.
RUN uv venv --python /usr/bin/python3 /opt/hf && \
    uv pip install --no-cache --python /opt/hf/bin/python 'huggingface-hub==2.8.0' && \
    /opt/hf/bin/hf download --help >/dev/null && mkdir /models && touch /models/pack.basalt
LABEL io.llm-sandbox.basalt="${BASALT_VERSION}"
ENV HOME=/tmp PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 1000:1000
ENTRYPOINT ["/opt/basalt/bin/basalt", "serve"]
