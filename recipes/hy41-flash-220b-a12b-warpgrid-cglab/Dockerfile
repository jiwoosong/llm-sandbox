# WarpGrid v0.12.1. Build for GB10 without querying a GPU during docker build.
FROM nvidia/cuda:13.0.2-devel-ubuntu24.04@sha256:450d11555d20ac8ebbbc13ebf17589c2bd42869171a90179ce7098b4a5e64c6a AS build
WORKDIR /src
RUN apt-get update && apt-get install -y --no-install-recommends g++ make
ADD --checksum=sha256:5ddaa9acd5fc92f629868380c51a275fcb8ed0a86dbb3afc49440fbbf1f774a0 \
    https://codeload.github.com/cglab-public/warpgrid/tar.gz/85b1c4dfdcb60afbbde892a70452f09ef8c8943d /tmp/warpgrid.tar.gz
RUN tar -xzf /tmp/warpgrid.tar.gz --strip-components=1 && \
    make ARCH=sm_121a USE_IBVERBS=0 HAS_LIBURING=0 warpgrid

FROM nvidia/cuda:13.0.2-runtime-ubuntu24.04@sha256:bbfc230dfd4c3bb2eadacdc22cb7e2ea3453e93bb3ee40e241357eb0bcd5c6a6
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates python3-venv && \
    python3 -m venv /opt/hf && /opt/hf/bin/pip install --no-cache-dir huggingface_hub==2.8.0 && \
    rm -rf /var/lib/apt/lists/*
COPY --from=build /src/warpgrid /usr/local/bin/warpgrid
COPY --from=build /src/LICENSE /usr/share/doc/warpgrid/LICENSE
LABEL io.llm-sandbox.upstream="cglab-public/warpgrid@85b1c4dfdcb60afbbde892a70452f09ef8c8943d"
ENTRYPOINT ["/usr/local/bin/warpgrid"]
