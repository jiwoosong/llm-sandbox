#!/usr/bin/env bash

# llama.cpp consumes GGUF, not the serving-oriented FP8/NVFP4 checkpoints.
# Q4_K_M is the compact baseline. --no-mmproj intentionally keeps this recipe
# text-only so benchmark runs do not download the separate vision projector.
NAME="qwen38-27b-llamacpp-lab-q4km"
MODEL_REPO="ggml-org/Qwen3.8-27B-GGUF"
MODEL_REVISION="0669b98607d47046c7c2b3f801011d54a08cfccf"
GGUF_QUANT="Q4_K_M"
MODEL="$MODEL_REPO:$GGUF_QUANT"
MODEL_FILE="Qwen3.8-27B-$GGUF_QUANT.gguf"
MODEL_PATH="/root/.cache/Qwen3.8-27B-$GGUF_QUANT-$MODEL_REVISION.gguf"
MODEL_URL="https://huggingface.co/$MODEL_REPO/resolve/$MODEL_REVISION/$MODEL_FILE"
SERVED_MODEL="$NAME"
ENGINE="llama.cpp"
BENCH_BACKEND="llamacpp"
PORT="${LAB_PORT:-8080}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8080/v1"
SOURCE="local/llamacpp"
SOURCE_URL="https://github.com/ggml-org/llama.cpp/blob/master/docs/docker.md"

UPSTREAM_IMAGE="ghcr.io/ggml-org/llama.cpp@sha256:48e86a64ad71533e9fabe1774baed1f33e5df8a4e162c603f7a523876532176e"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"

build() {
    docker build \
        --platform linux/arm64 \
        --build-arg "BASE_IMAGE=$UPSTREAM_IMAGE" \
        -t "$IMAGE" \
        "$DIR"
}

up() {
    local running
    local -a env_args=()

    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null

    if docker container inspect "$NAME" >/dev/null 2>&1; then
        running=$(docker inspect -f '{{.State.Running}}' "$NAME")
        if [[ "$running" == true ]]; then
            if [[ "$(docker inspect -f "{{if index .NetworkSettings.Networks \"$NETWORK\"}}true{{else}}false{{end}}" "$NAME")" != true ]]; then
                docker network connect "$NETWORK" "$NAME"
            fi
            printf '%s is already running\n' "$NAME"
            return 0
        fi
        printf '%s exists but is stopped; run ./lab down %s first\n' "$NAME" "$NAME" >&2
        return 1
    fi

    [[ -n "${HF_TOKEN:-}" ]] && env_args+=(--env HF_TOKEN)
    docker run -d \
        --name "$NAME" \
        --network "$NETWORK" \
        --gpus all \
        -p "127.0.0.1:$PORT:8080" \
        -v llama-cpp-cache:/root/.cache \
        "${env_args[@]}" \
        "$IMAGE" \
        --model "$MODEL_PATH" \
        --model-url "$MODEL_URL" \
        --no-mmproj \
        --alias "$SERVED_MODEL" \
        --host 0.0.0.0 \
        --port 8080 \
        --cors-origins localhost \
        --n-gpu-layers all \
        --flash-attn on \
        --ctx-size 65536 \
        --parallel 4 \
        --cache-type-k q8_0 \
        --cache-type-v q8_0 \
        --jinja \
        --reasoning-format deepseek
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
