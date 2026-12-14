# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv
FROM nvidia/cuda:13.0.2-runtime-ubuntu24.04@sha256:6a0e31b59e70890446f2c17356d6efc0d54260090a8c63d6ca7c2ad049db95d2
ARG LOCAL_UID=1000
ARG LOCAL_GID=1000
RUN apt-get update && apt-get install -y --no-install-recommends python3 ca-certificates curl libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /opt/basalt
# Prebuilt basalt-ampere release for sm_86; no host CUDA or compiler required.
RUN curl --fail --location --retry 5 https://github.com/dunkman/Basalt-Ampere/releases/download/v0.7.2-ampere.1/basalt-v0.7.2-ampere.1-linux-x64.tar.gz -o /tmp/basalt.tar.gz \
    && echo 'c989145adca815ef335e10d0fd4f8f4d51c1ccdbe79199ac00032d23e052a88d  /tmp/basalt.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/basalt.tar.gz --strip-components=1 -C /opt/basalt \
    && rm /tmp/basalt.tar.gz \
    && UV_PYTHON_DOWNLOADS=never uv venv --python /usr/bin/python3 .venv && uv pip install --python .venv/bin/python -r requirements.txt && uv cache clean
RUN if ! getent group "$LOCAL_GID" >/dev/null; then groupadd -g "$LOCAL_GID" basalt; fi \
    && if ! getent passwd "$LOCAL_UID" >/dev/null; then useradd -u "$LOCAL_UID" -g "$LOCAL_GID" -m basalt; fi \
    && install -d -o "$LOCAL_UID" -g "$LOCAL_GID" /data /data/cache \
    && runtime_home="$(getent passwd "$LOCAL_UID" | cut -d: -f6)" \
    && mkdir -p "$runtime_home/.cache" \
    && ln -s /data/cache "$runtime_home/.cache/basalt" \
    && chown -R "$LOCAL_UID:$LOCAL_GID" "$runtime_home/.cache"
COPY entrypoint.py /opt/basalt/container_entrypoint.py
ENV PYTHONUNBUFFERED=1
USER ${LOCAL_UID}:${LOCAL_GID}
EXPOSE 8080
ENTRYPOINT ["/opt/basalt/.venv/bin/python", "/opt/basalt/container_entrypoint.py"]
