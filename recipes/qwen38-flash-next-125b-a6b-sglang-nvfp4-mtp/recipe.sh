#!/usr/bin/env bash

# Single-DGX-Spark recipe derived from the community configuration linked in
# PATCHES.md. The 47.7 GiB PLE table is file-backed on NVMe; it is not removed
# by down().
NAME="qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp"
MODEL="RadixArk/Qwen3.8-Flash-Next-NVFP4"
MODEL_REVISION="7b719225242aacd3dbd3f9407468c2ee9a9d2594"
SERVED_MODEL="$NAME"
ENGINE="sglang"
PORT="${LAB_PORT:-30003}"
BASE_URL="http://127.0.0.1:${PORT}/v1"
CONTAINER_BASE_URL="http://$NAME:30000/v1"
SOURCE="community-arca"

UPSTREAM_IMAGE="lmsysorg/sglang@sha256:14ed582518584c5c830206b5318a2c2769e68229c3422e48a28b952b3a888bd4"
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
    local ple_dir="${QWEN38_FLASH_PLE_DIR:-${HOME}/.cache/llm-sandbox/$NAME/ple}"
    local running
    local -a env_args=()

    if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
        printf 'image %s is missing; run ./lab build %s first\n' "$IMAGE" "$NAME" >&2
        return 1
    fi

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

    mkdir -p -- "$cache_dir" "$ple_dir"
    [[ -n "${HF_TOKEN:-}" ]] && env_args+=(--env HF_TOKEN)

    docker run -d \
        --name "$NAME" \
        --network "$NETWORK" \
        --gpus all \
        --ipc=host \
        -p "127.0.0.1:$PORT:30000" \
        -v "$cache_dir:/root/.cache/huggingface" \
        -v "$ple_dir:/ple" \
        -e SGLANG_QWEN4_PLE_MMAP_DIR=/ple \
        "${env_args[@]}" \
        "$IMAGE" \
        python3 -m sglang.launch_server \
        --model-path "$MODEL" \
        --revision "$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" \
        --host 0.0.0.0 \
        --port 30000 \
        --load-format auto \
        --tp-size 1 \
        --prefill-attention-backend triton \
        --decode-attention-backend trtllm_mha \
        --quantization modelopt_fp4 \
        --kv-cache-dtype fp8_e4m3 \
        --ple-offload-embedding \
        --language-only \
        --reasoning-parser qwen3 \
        --tool-call-parser qwen3_coder \
        --mamba-radix-cache-strategy extra_buffer \
        --mem-fraction-static 0.79 \
        --context-length 262144 \
        --chunked-prefill-size 1024 \
        --max-running-requests 4 \
        --allow-auto-truncate \
        --enable-metrics \
        --speculative-algorithm NEXTN \
        --speculative-num-steps 3 \
        --speculative-eagle-topk 1 \
        --speculative-num-draft-tokens 4 \
        --speculative-draft-model-quantization unquant

    printf 'API: %s\n' "$BASE_URL"
    printf 'Open WebUI (same Docker daemon): %s\n' "$CONTAINER_BASE_URL"
    printf 'first boot can take about 10 minutes; inspect with: docker logs -f %s\n' "$NAME"
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s; model and PLE caches were retained\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
