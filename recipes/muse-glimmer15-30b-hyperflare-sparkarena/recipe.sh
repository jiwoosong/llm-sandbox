#!/usr/bin/env bash

NAME="muse-glimmer15-30b-hyperflare-sparkarena"
MODEL="sparkarena/Muse-Glimmer-1.5-30B-NVFP4-DFlash2-Vision-1M-FLARE"
MODEL_REVISION="34b62058302b424364882e4d2fb05ac7ad94646e"
PUBLISHER_KEY="4fbe91b9cfd72842226cacc65bf577f5dd8d5381361cccb8a296cdbbb1715ce2"
ENGINE="hyperflare"
BENCH_BACKEND="litellm"
BENCH_TOKENIZER="meta-models/Muse-Glimmer-1.5-30B-NVFP4"
SERVED_MODEL="$NAME"
SOURCE="community/sparkarena"
SOURCE_URL="https://huggingface.co/$MODEL/blob/$MODEL_REVISION/README.md"
BASE_IMAGE="debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
PORT="${LAB_PORT:-8018}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local cache="${XDG_CACHE_HOME:-$HOME/.cache}/llm-sandbox/$NAME"
    local available_gib reply
    if [[ $(docker image inspect --format '{{index .Config.Labels "io.llm-sandbox.hyperflare"}}' "$IMAGE" 2>/dev/null) != v0.7.11 ]]; then
        printf 'missing or outdated image, run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        printf '%s exists, inspect it or run ./lab down %s first\n' "$NAME" "$NAME" >&2
        return 1
    fi
    available_gib=$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)
    if (( available_gib < ${MIN_FREE_GIB:-64} )); then
        printf 'only %s GiB available, stop other large models first\n' "$available_gib" >&2
        return 1
    fi

    # Sync runs lab in the background, so use its controlling terminal for consent.
    # No shared trust store. Trust disappears with this container on lab down.
    if [[ "${LAB_FLARE_TRUST_KEY:-}" != "$PUBLISHER_KEY" ]]; then
        printf 'This core contains executable GPU code signed by Spark Arena (sparkarena).\n' >&2
        printf 'Signing key SHA-256: %s\nReview license and usage policy: %s\n' "$PUBLISHER_KEY" "$SOURCE_URL" >&2
        if [[ -n "${LAB_FLARE_TRUST_KEY:-}" || ! -t 2 ]] ||
            ! IFS= read -r -p 'Type sparkarena to accept the terms and trust this exact key for this container: ' reply </dev/tty ||
            [[ "$reply" != sparkarena ]]; then
            printf 'Publisher not approved. No model downloaded or started. See %s/CONFIG.md\n' "$DIR" >&2
            return 1
        fi
    fi

    mkdir -p -m 700 -- "$cache"
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    printf 'Flare will download and verify the signed GB10 TP1 core (~21.4 GB). Follow docker logs -f %s\n' "$NAME"
    docker run -d --pull never --name "$NAME" --label "io.llm-sandbox.owner=$NAME" \
        --network "$NETWORK" --gpus all --ulimit memlock=-1:-1 --stop-timeout 60 \
        --user "$(id -u):$(id -g)" -e HOME=/tmp --cap-drop ALL --security-opt no-new-privileges:true \
        -p "127.0.0.1:$PORT:8000" -v "$cache:/data" \
        "$IMAGE" "$MODEL" --revision "$MODEL_REVISION" --filename model.safetensors \
        --core-cache /data/cores --deployment gb10-tp1 --tensor-parallel 1 \
        --publisher-keys /opt/publisher.json --trust-store /tmp/flare/trust.toml --verify-weights \
        --dangerously-approve-key "$PUBLISHER_KEY" --dangerously-accept-publisher sparkarena \
        --max-concurrency 4 --memory-limit 96G --kv-cache-limit 4194304 --prefix-cache-memory 0G \
        --served-model-name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 --no-advertise
}

down() {
    local identity
    identity=$(docker container inspect --format '{{.Id}} {{index .Config.Labels "io.llm-sandbox.owner"}}' "$NAME" 2>/dev/null) || return 0
    if [[ ${identity#* } != "$NAME" ]]; then
        printf 'refusing to remove unowned container %s\n' "$NAME" >&2
        return 1
    fi
    docker stop --time 60 "${identity%% *}" >/dev/null && docker rm "${identity%% *}" >/dev/null
}
