#!/usr/bin/env bash

# SGLang uses its own compatible ModelOpt checkpoint. Do not replace this with
# unsloth/Qwen3.8-27B-NVFP4: that model card explicitly marks it vLLM-only.
NAME="qwen38-27b-sglang-nvfp4"
MODEL="RadixArk/Qwen3.8-27B-NVFP4"
MODEL_REVISION="319f741cce68d7914884900c138a1fbb70a42f30"
SERVED_MODEL="qwen38-27b-sglang-nvfp4"
ENGINE="sglang"
BASE_URL="http://127.0.0.1:30001/v1"
CONTAINER_BASE_URL="http://$NAME:30000/v1"
SOURCE="sglang-cookbook"

UPSTREAM_IMAGE="lmsysorg/sglang@sha256:088ce12e606cb39b4fc2a20f0bd7c44c512126a29ebbb5c717a1ca0889f093c9"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
PORT=30001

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
        -p "127.0.0.1:$PORT:30000" \
        -v "$cache_dir:/root/.cache/huggingface" \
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
        --max-running-requests 4 \
        --max-mamba-cache-size 20 \
        --mamba-radix-cache-strategy extra_buffer \
        --mamba-ssm-dtype float32 \
        --kv-cache-dtype fp8_e4m3 \
        --mem-fraction-static 0.80 \
        --attention-backend flashinfer \
        --chunked-prefill-size 2048 \
        --reasoning-parser qwen3 \
        --tool-call-parser qwen3_coder \
        --speculative-algorithm EAGLE \
        --speculative-num-steps 3 \
        --speculative-eagle-topk 1 \
        --speculative-num-draft-tokens 4 \
        --enable-linear-replayssm-spec
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
