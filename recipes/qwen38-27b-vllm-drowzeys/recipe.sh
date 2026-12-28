#!/usr/bin/env bash

# Field-validated single-DGX-Spark recipe. Stock vLLM builds did not ship the
# required sm_121a NVFP4 kernel when this recipe was captured, so this uses the
# pinned GB10 image published by the upstream runbook.
NAME="qwen38-27b-vllm-drowzeys"
MODEL="unsloth/Qwen3.8-27B-NVFP4"
MODEL_REVISION="7d6f8d4d72f56b92b3cdbf22f156b90e1bab0108"
SERVED_MODEL="$NAME"
ENGINE="vllm"
PORT="${LAB_PORT:-8078}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8078/v1"
SOURCE="community/drowzeys"
SOURCE_URL="https://github.com/drowzeys/keys-vLLm.0.27-Qwen3.8-NVFP4-MTP3-Single-DGX-Spark"

UPSTREAM_IMAGE="ghcr.io/drowzeys/keys-vllm-027-gb10-qwen38@sha256:abd8ea18080ae571a72e8113d80775c38f4cfe07eacd591d4fedd70e95cd1bbf"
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
        -p "127.0.0.1:$PORT:8078" \
        -v "$cache_dir:/root/.cache/huggingface" \
        -e FLASHINFER_CUDA_ARCH_LIST=12.1a \
        -e FLASHINFER_DISABLE_VERSION_CHECK=1 \
        -e VLLM_ALLOW_LONG_MAX_MODEL_LEN=1 \
        "${env_args[@]}" \
        "$IMAGE" \
        vllm serve "$MODEL" \
        --revision "$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" \
        --host 0.0.0.0 \
        --port 8078 \
        --tensor-parallel-size 1 \
        --max-model-len 262144 \
        --max-num-seqs 8 \
        --gpu-memory-utilization 0.90 \
        --kv-cache-dtype fp8 \
        --enable-flashinfer-autotune \
        --enable-auto-tool-choice \
        --tool-call-parser qwen3_xml \
        --reasoning-parser qwen3 \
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
