#!/usr/bin/env bash

# MiaAI one-GB10 profile: 3-bpw REAP216 target, K64 draft, DSpark K5.
# 284B-A13B describes the source backbone, before pruning. See CONFIG.md.
NAME="deepseek-v4-flash-0731-284b-a13b-vllm-miaai-reap216"
MODEL="0xSero/deepseek-v4-flash-0731-spark"
MODEL_REVISION="22f28d32b9b29b4352eaa380ff8c2c170b2847ab"
SERVED_MODEL="$NAME"
ENGINE="vllm"
SOURCE="community/miaai"
SOURCE_URL="https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/tree/fdcd538fbf95fb15b2d6850db9613d22b2c889b8"
PORT="${LAB_PORT:-8003}"
BASE_URL="http://127.0.0.1:${PORT}/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
IMAGE="lab/$NAME"
UPSTREAM_IMAGE="ghcr.io/0xsero/deepseek-v4-flash-0731-spark-sparkinfer@sha256:2e077489a83a0360952828051fe7f7a32c1801e5ce8436d85f7267583d614ff4"
NETWORK="llm-sandbox"
# Keep TP1/draft conversion and compiled caches after renaming the recipe.
MODEL_VOLUME="deepseek-v4-flash-0731-284b-a13b-reap216-vllm-exl3-k3-dspark-models"
RUNTIME_CACHE_VOLUME="deepseek-v4-flash-0731-284b-a13b-reap216-vllm-exl3-k3-dspark-runtime-cache"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local hf_home="${HF_HOME:-${HOME}/.cache/huggingface}"
    local snapshot="/hf-cache/hub/models--${MODEL//\//--}/snapshots/$MODEL_REVISION"
    local -a env_args=()

    if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
        printf 'image %s is missing; run ./lab build %s first\n' "$IMAGE" "$NAME" >&2
        return 1
    fi
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        if [[ "$(docker inspect -f '{{.State.Running}}' "$NAME")" == true ]]; then
            printf '%s is already running\n' "$NAME"
            return 0
        fi
        printf '%s exists but is stopped; run ./lab down %s first\n' "$NAME" "$NAME" >&2
        return 1
    fi
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    mkdir -p -- "$hf_home"
    [[ -n "${HF_TOKEN:-}" ]] && env_args+=(--env HF_TOKEN)
    printf 'MiaAI profile: one GB10, 94%% memory budget; stop other large models first.\n'
    printf 'First boot downloads ~107 GB and creates TP1/draft copies; allow 250–300 GB free disk.\n'

    docker run -d \
        --name "$NAME" --network "$NETWORK" \
        --gpus all --ipc=host --shm-size 16g \
        -p "127.0.0.1:$PORT:8000" \
        -v "$hf_home:/hf-cache" \
        -v "$MODEL_VOLUME:/models" \
        -v "$RUNTIME_CACHE_VOLUME:/cache" \
        -e HF_HOME=/hf-cache \
        -e HOST=0.0.0.0 -e PORT=8000 \
        -e "MODEL_REPO=$MODEL" -e "MODEL_REVISION=$MODEL_REVISION" \
        -e "MODEL_SOURCE_DIR=$snapshot" \
        -e "MODEL_PATH=/models/$MODEL_REVISION/tp1" \
        -e "SPEC_MODEL_PATH=/models/$MODEL_REVISION/dspark-draft-k64" \
        -e "SERVED_MODEL_NAME=$SERVED_MODEL" \
        -e MAX_MODEL_LEN=384000 \
        -e MAX_NUM_SEQS=1 \
        -e MAX_NUM_BATCHED_TOKENS=8224 \
        -e GPU_MEMORY_UTILIZATION=0.94 \
        -e VERIFY_MODEL_CHECKSUMS=1 \
        -e VLLM_DSV4_PADDED_NVFP4=0 -e KV_FP8_ROPE=0 \
        -e MODE=dspark -e DSPARK_TOKENS=5 \
        -e DSPARK_DRAFT_EXPERTS=64 -e DSPARK_STRUCTURED_EXPERTS_PER_CATEGORY=32 \
        -e DSPARK_CAPACITY=0 -e DSPARK_DYNAMIC_DRAFT_DEPTH=0 \
        -e DSPARK_DYNAMIC_DRAFT_DEPTH_WINDOW=8 \
        -e VLLM_USE_B12X_WO_PROJECTION=1 \
        -e MAX_CUDAGRAPH_CAPTURE_SIZE=24 -e CUDAGRAPH_CAPTURE_SIZES=6,12,24 \
        -e VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=0 \
        -e "EXTRA_VLLM_ARGS=--long-prefill-token-threshold 1024" \
        -e DEFAULT_CHAT_TEMPLATE_KWARGS_THINKING=true \
        -e DEFAULT_CHAT_TEMPLATE_KWARGS_EFFORT=max \
        -e KV_OFFLOAD_GB=0 -e VLLM_USE_SIMPLE_KV_OFFLOAD=0 \
        "${env_args[@]}" "$IMAGE"
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s; HF weights, TP1/draft and runtime caches retained\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
