#!/usr/bin/env bash

# Experimental comparison recipe. The pinned SGLang build has an open Qwen3.8
# DSpark/GDN state-drift report: https://github.com/sgl-project/sglang/issues/35150
# Keep the in-checkpoint MTP recipe as the conservative baseline.
NAME="qwen38-27b-sglang-nvfp4-dspark"
MODEL="RadixArk/Qwen3.8-27B-NVFP4"
MODEL_REVISION="319f741cce68d7914884900c138a1fbb70a42f30"
DRAFT_MODEL="RadixArk/Qwen3.8-27B-DSpark"
DRAFT_MODEL_REVISION="85ef153be924f17ce4bf62726954eeaa4a73e854"
SERVED_MODEL="qwen38-27b-sglang-nvfp4-dspark"
ENGINE="sglang"
BASE_URL="http://127.0.0.1:30002/v1"
CONTAINER_BASE_URL="http://$NAME:30000/v1"
SOURCE="nvidia-forum-experimental"

UPSTREAM_IMAGE="lmsysorg/sglang@sha256:088ce12e606cb39b4fc2a20f0bd7c44c512126a29ebbb5c717a1ca0889f093c9"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
PORT=30002

build() {
    docker build \
        --platform linux/arm64 \
        --build-arg "BASE_IMAGE=$UPSTREAM_IMAGE" \
        -t "$IMAGE" \
        "$DIR"
}

up() {
    local cache_dir="${HF_HOME:-${HOME}/.cache/huggingface}"
    local compile_cache="${XDG_CACHE_HOME:-${HOME}/.cache}/llm-sandbox/$NAME/inductor"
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

    mkdir -p -- "$cache_dir" "$compile_cache"
    [[ -n "${HF_TOKEN:-}" ]] && env_args+=(--env HF_TOKEN)
    docker run -d \
        --name "$NAME" \
        --network "$NETWORK" \
        --gpus all \
        --ipc=host \
        -p "127.0.0.1:$PORT:30000" \
        -v "$cache_dir:/root/.cache/huggingface" \
        -v "$compile_cache:/cache/inductor" \
        -e TORCHINDUCTOR_CACHE_DIR=/cache/inductor \
        "${env_args[@]}" \
        "$IMAGE" \
        python3 -m sglang.launch_server \
        --model-path "$MODEL" \
        --revision "$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" \
        --trust-remote-code \
        --host 0.0.0.0 \
        --port 30000 \
        --tp-size 1 \
        --context-length 262144 \
        --max-running-requests 8 \
        --max-mamba-cache-size 32 \
        --mamba-radix-cache-strategy extra_buffer_lazy \
        --mamba-ssm-dtype bfloat16 \
        --kv-cache-dtype fp8_e4m3 \
        --mem-fraction-static 0.80 \
        --attention-backend flashinfer \
        --chunked-prefill-size 2048 \
        --cuda-graph-max-bs 4 \
        --disable-flashinfer-autotune \
        --reasoning-parser qwen3 \
        --tool-call-parser qwen3_coder \
        --speculative-algorithm DSPARK \
        --speculative-draft-model-path "$DRAFT_MODEL" \
        --speculative-draft-model-revision "$DRAFT_MODEL_REVISION" \
        --speculative-dspark-block-size 7 \
        --speculative-draft-model-quantization unquant \
        --enable-torch-compile \
        --torch-compile-max-bs 4 \
        --num-continuous-decode-steps 2
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
