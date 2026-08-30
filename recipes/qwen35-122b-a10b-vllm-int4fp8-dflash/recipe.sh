#!/usr/bin/env bash

# Single-DGX-Spark agent/tool profile from Entrpi's pinned vLLM 0.23 runbook.
# The target mixes INT4 MoE weights with FP8 dense layers. DFlash is tuned for
# structured/code workloads; compare against a separate no-spec recipe when needed.
NAME="qwen35-122b-a10b-vllm-int4fp8-dflash"
MODEL="bleysg/Qwen3.5-122B-A10B-int4-fp8-hybrid"
MODEL_REVISION="7251e8b98e39896fa728eb097a2346ec909940b3"
DRAFT_MODEL="z-lab/Qwen3.5-122B-A10B-DFlash"
DRAFT_REVISION="bce6f76cef2027552bed4a8a1bc9c449def48f05"
SERVED_MODEL="qwen35-122b-a10b-vllm-int4fp8-dflash"
ENGINE="vllm"
BASE_URL="http://127.0.0.1:8002/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
SOURCE="entrpi-dgx-spark"

UPSTREAM_IMAGE="ghcr.io/aeon-7/aeon-vllm-ultimate@sha256:be9e05a11da6e72607ab6f3e960993b253b673af0727005122a3266129a518e3"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
PORT=8002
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

    mkdir -p -- "$hf_cache"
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
        -e HF_HOME=/hf \
        -e VLLM_CACHE_ROOT=/hf/.vllm_cache \
        -e PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
        -e VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=0 \
        -e "PORT=$CONTAINER_PORT" \
        -e "MODEL=$MODEL" \
        -e "MODEL_REVISION=$MODEL_REVISION" \
        -e "DRAFT=$DRAFT_MODEL" \
        -e "DRAFT_REVISION=$DRAFT_REVISION" \
        -e "SERVED_MODEL=$SERVED_MODEL" \
        -e INC_HYBRID=1 \
        -e INT8_LMHEAD_V3=1 \
        -e GPU_MEM=0.82 \
        -e MAX_MODEL_LEN=262144 \
        -e MAX_NUM_SEQS=3 \
        -e MAX_BATCHED_TOKENS=8192 \
        -e LOAD_FORMAT=fastsafetensors \
        -e PREFIX_CACHE=1 \
        -e TOOL_PARSER=qwen3_xml \
        -e REASONING_PARSER=qwen3 \
        -v "$hf_cache:/hf" \
        "${env_args[@]}" \
        --entrypoint /bin/bash \
        "$IMAGE" \
        /opt/llm-sandbox/runtime/serve.sh 12 flash_attn
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
