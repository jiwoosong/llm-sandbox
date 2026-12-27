# The v0.2.44 cuda13 container on GHCR is amd64. Use the linux-aarch64
# control and both SM121 components selected by the same release's signed feed.
ARG BASE_IMAGE=ubuntu:24.04@sha256:90aa95dc2dc1c90f4757324b71c82f19bcafc69e46b22ac44fa3aeef7541a563
FROM ${BASE_IMAGE} AS unpack
ADD --checksum=sha256:8b68fb772b28cc09d6b9d27fff38dcd00cccc2aa649ba954bad13281faadc976 https://github.com/Niko1221/Strata/releases/download/v0.2.44/strata-control-0.1.96-linux-aarch64.tar.gz /control.tgz
ADD --checksum=sha256:aad7b67133ba7b8d772550860f19525babf9b97819a58a4675a210b90f782152 https://github.com/Niko1221/Strata/releases/download/v0.2.42/strata-engine-0.1.94-linux-aarch64-cuda-cuda13.tar.gz /engine.tgz
ADD --checksum=sha256:dc300b718a82d1bd4f35221dd175b1ccb55e02b3ddba4f582936f0fc78c94081 https://github.com/Niko1221/Strata/releases/download/v0.2.42/strata-q4-lite-0.1.94-linux-aarch64-cuda-cuda13.tar.gz /qwen.tgz
WORKDIR /opt/strata
RUN pkg=0.1.94-linux-aarch64-cuda-cuda13 && \
    mkdir -p terminal components/engine/$pkg components/shapes/q4_lite/engine/$pkg && \
    tar xzf /control.tgz -C terminal && \
    tar xzf /engine.tgz -C components/engine/$pkg && \
    tar xzf /qwen.tgz -C components/shapes/q4_lite/engine/$pkg && \
    test -x components/engine/$pkg/strata && test -x components/shapes/q4_lite/engine/$pkg/strata

FROM ${BASE_IMAGE}
RUN apt-get update && apt-get install -y --no-install-recommends \
    tini ca-certificates libgomp1 libatomic1 libnuma1 zlib1g && rm -rf /var/lib/apt/lists/*
COPY --from=unpack /opt/strata /opt/strata
ADD --chmod=755 --checksum=sha256:2ffd5b5e793a37a26688ce463de3e9d9f10151eb5f7dad4a557afd1036ce53a7 https://raw.githubusercontent.com/Niko1221/Strata/464a7bde8c67caf98a65a971fa8bc9856720941c/tools/docker/entrypoint.sh /opt/strata/entrypoint.sh
ENV STRATA_COMPONENTS_DIR=/opt/strata/components STRATA_INSTALL_DIR=/data/install \
    XDG_STATE_HOME=/data/state XDG_CONFIG_HOME=/data/config HOME=/data/home \
    LANG=C.UTF-8 PYTHONUNBUFFERED=1 PYTHONNOUSERSITE=1 STRATA_IN_DOCKER=1 \
    NVIDIA_VISIBLE_DEVICES=all NVIDIA_DRIVER_CAPABILITIES=compute,utility PORT=8080
RUN /opt/strata/terminal/bin/strata --version
LABEL io.llm-sandbox.strata="0.2.44-arm64"
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/strata/entrypoint.sh"]
