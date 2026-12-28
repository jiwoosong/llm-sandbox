#!/usr/bin/env bash

# Single-GB10 profile adapted from the pinned upstream runbook. The checkpoint
# is mixed precision: NVFP4 experts with FP8 attention, GDN, and LM head.
NAME="qwen36-35b-a3b-vllm-nnntrance"
MODEL="unsloth/Qwen3.6-35B-A3B-NVFP4-Fast"
MODEL_REVISION="24ccf90e45a8f7e84e6251f4a19648104949c9f1"
SERVED_MODEL="$NAME"
ENGINE="vllm"
PORT="${LAB_PORT:-8001}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
SOURCE="community/nnntrance"
SOURCE_URL="https://github.com/NNNtrance/Qwen3.6-35B-A3B-NVFP4-Fast-DGX-Spark/tree/b96570ab1a14898b0d5c902e45ae42c3d1470eeb"

UPSTREAM_IMAGE="vllm/vllm-openai@sha256:2f726db9babd627fb59addaed2038577fc767108680901271b069d91759d1286"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
CONTAINER_PORT=8000

build() {
    docker build \
        --platform linux/arm64 \
        --build-arg "BASE_IMAGE=$UPSTREAM_IMAGE" \
        -t "$IMAGE" \
        "$DIR"
}

up() {
    local hf_cache="${HF_HOME:-${HOME}/.cache/huggingface}"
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

    mkdir -p -- \
        "$hf_cache" \
        "${HOME}/.cache/vllm" \
        "${HOME}/.cache/flashinfer" \
        "${HOME}/.triton" \
        "${HOME}/.tilelang"

    [[ -n "${HF_TOKEN:-}" ]] && env_args+=(--env HF_TOKEN)
    docker run -d \
        --name "$NAME" \
        --network "$NETWORK" \
        --gpus all \
        --ipc=host \
        --ulimit memlock=-1:-1 \
        --ulimit nofile=65536:65536 \
        --cap-add IPC_LOCK \
        -p "127.0.0.1:$PORT:$CONTAINER_PORT" \
        -e CUTE_DSL_ARCH=sm_121a \
        -e PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
        -v "$hf_cache:/root/.cache/huggingface" \
        -v "${HOME}/.cache/vllm:/root/.cache/vllm" \
        -v "${HOME}/.cache/flashinfer:/root/.cache/flashinfer" \
        -v "${HOME}/.triton:/root/.triton" \
        -v "${HOME}/.tilelang:/root/.tilelang" \
        "${env_args[@]}" \
        --entrypoint /usr/local/bin/vllm \
        "$IMAGE" \
        serve "$MODEL" \
        --revision "$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" \
        --host 0.0.0.0 \
        --port "$CONTAINER_PORT" \
        --trust-remote-code \
        --tensor-parallel-size 1 \
        --dtype bfloat16 \
        --safetensors-load-strategy lazy \
        --attention-backend FLASHINFER \
        --moe-backend flashinfer_b12x \
        --kv-cache-dtype auto \
        --gpu-memory-utilization 0.83 \
        --max-model-len 262144 \
        --max-num-batched-tokens 8192 \
        --max-num-seqs 64 \
        --enable-chunked-prefill \
        --reasoning-parser qwen3 \
        --enable-auto-tool-choice \
        --tool-call-parser qwen3_coder \
        --generation-config vllm \
        --override-generation-config '{"temperature":0,"top_p":0.80}' \
        --no-async-scheduling \
        --no-enable-prefix-caching \
        --speculative-config '{"method":"mtp","num_speculative_tokens":3,"moe_backend":"auto"}' \
        --limit-mm-per-prompt '{"image":3,"video":1}' \
        --mm-processor-cache-gb 0
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
