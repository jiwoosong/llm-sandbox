#!/usr/bin/env bash

# DGX Spark / GB10 baseline from the vLLM Qwen3.8 recipe plus the installed
# SparkRun FP8 recipe. The base image is the official qwen38 ARM64/CUDA 13
# manifest, pinned in Dockerfile. No runtime source is rebuilt here.
NAME="qwen38-27b-vllm-fp8"
MODEL="Qwen/Qwen3.8-27B-FP8"
MODEL_REVISION="017b9c7af6b5689d5dd426a76e0bc077eb5ca20a"
SERVED_MODEL="qwen38-27b-vllm-fp8"
ENGINE="vllm"
BASE_URL="http://127.0.0.1:8000/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
SOURCE="vllm-official"

UPSTREAM_IMAGE="vllm/vllm-openai@sha256:541e0e475418de6178b45c0d9ef420fb6be79bf43130a4d552cb668e425f4d27"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
PORT=8000

build() {
    docker build \
        --platform linux/arm64 \
        --build-arg "BASE_IMAGE=$UPSTREAM_IMAGE" \
        -t "$IMAGE" \
        "$DIR"
}

up() {
    local cache_dir="${HF_HOME:-${HOME}/.cache/huggingface}"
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

    mkdir -p -- "$cache_dir"
    [[ -n "${HF_TOKEN:-}" ]] && env_args+=(--env HF_TOKEN)
    docker run -d \
        --name "$NAME" \
        --network "$NETWORK" \
        --gpus all \
        --ipc=host \
        -p "127.0.0.1:$PORT:8000" \
        -v "$cache_dir:/root/.cache/huggingface" \
        "${env_args[@]}" \
        "$IMAGE" \
        "$MODEL" \
        --revision "$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" \
        --host 0.0.0.0 \
        --port 8000 \
        --tensor-parallel-size 1 \
        --max-model-len 262144 \
        --max-num-batched-tokens 16384 \
        --max-num-seqs 8 \
        --gpu-memory-utilization 0.80 \
        --kv-cache-dtype fp8 \
        --attention-backend flashinfer \
        --enable-prefix-caching \
        --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder \
        --reasoning-parser qwen3 \
        --mm-encoder-tp-mode data \
        --speculative-config '{"method":"mtp","num_speculative_tokens":3}'
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
