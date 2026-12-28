#!/usr/bin/env bash

# Small GPT-OSS smoke-test baseline. Keep production tuning in a separate recipe.
NAME="gpt-oss-20b-llamacpp-lab-mxfp4"
MODEL_REPO="ggml-org/gpt-oss-20b-GGUF"
MODEL_REVISION="ef9b12f2ff56c69cf32153a02784e7a3c88bf524"
MODEL_FILE="gpt-oss-20b-MXFP4.gguf"
MODEL="${MODEL_REPO}@${MODEL_REVISION}:${MODEL_FILE}"
MODEL_PATH="/root/.cache/gpt-oss-20b-MXFP4-${MODEL_REVISION}.gguf"
MODEL_URL="https://huggingface.co/${MODEL_REPO}/resolve/${MODEL_REVISION}/${MODEL_FILE}"
SERVED_MODEL="$NAME"
ENGINE="llama.cpp"
BENCH_BACKEND="llamacpp"
PORT="${LAB_PORT:-8081}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8080/v1"
SOURCE="local/llamacpp"
SOURCE_URL="https://github.com/ggml-org/llama.cpp/blob/master/docs/docker.md"

UPSTREAM_IMAGE="ghcr.io/ggml-org/llama.cpp:server-cuda13-b10524@sha256:c0d2e9b796d5b75213146db37e620a7bbfae23ceeafd0d4bb418224b5954e2ee"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
CACHE_VOLUME="llm-sandbox-gpt-oss-20b"

build() {
    docker build \
        --platform linux/arm64 \
        --build-arg "BASE_IMAGE=$UPSTREAM_IMAGE" \
        -t "$IMAGE" \
        "$DIR"
}

up() {
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null

    if docker container inspect "$NAME" >/dev/null 2>&1; then
        if [[ "$(docker inspect -f '{{.State.Running}}' "$NAME")" == "true" ]]; then
            if [[ "$(docker inspect -f "{{if index .NetworkSettings.Networks \"$NETWORK\"}}true{{else}}false{{end}}" "$NAME")" != true ]]; then
                docker network connect "$NETWORK" "$NAME"
            fi
            printf '%s is already running\n' "$NAME"
            return 0
        fi
        printf '%s exists but is stopped; run ./lab down %s first\n' "$NAME" "$NAME" >&2
        return 1
    fi

    docker run -d \
        --name "$NAME" \
        --network "$NETWORK" \
        --gpus all \
        -p "127.0.0.1:$PORT:8080" \
        -v "$CACHE_VOLUME:/root/.cache" \
        "$IMAGE" \
        --model "$MODEL_PATH" \
        --model-url "$MODEL_URL" \
        --alias "$SERVED_MODEL" \
        --host 0.0.0.0 \
        --port 8080 \
        --cors-origins localhost \
        --n-gpu-layers all \
        --flash-attn on \
        --ctx-size 32768 \
        --parallel 1 \
        --batch-size 2048 \
        --ubatch-size 2048 \
        --jinja \
        --reasoning-format auto \
        --temperature 1.0 \
        --top-p 1.0 \
        --no-webui
}

down() {
    if ! docker container inspect "$NAME" >/dev/null 2>&1; then
        printf '%s is not present\n' "$NAME"
        return 0
    fi
    docker rm -f "$NAME"
}
