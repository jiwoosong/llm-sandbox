#!/usr/bin/env bash

# Chisel NVFP4 + DFlash2 replay profile; source checked 2026-11-12.
NAME="qwen38-27b-vllm-yuanlin2004-chisel"
MODEL="unsloth/Qwen3.8-27B-NVFP4"
MODEL_REVISION="f0b7c9e722f5565102fff8481c99e4d86ae099c7"
DRAFT_MODEL="yuanlin2004/Qwen3.8-27B-Chisel-DFlash2-NVFP4-drafter"
DRAFT_REVISION="57697fc07c2f7e6475017afbba088caa6cce4a6c"
SERVED_MODEL="$NAME"
ENGINE="vllm"
SOURCE="community/yuanlin2004"
SOURCE_URL="https://github.com/yuanlin2004/chisel-spark-recipes/blob/0439649e09a325ffb5fdfaf6fbe06c8ce386f6fd/recipes/qwen3.8-27b/chisel-nvfp4-dflash2-replay.yaml"
PORT="${LAB_PORT:-8012}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
IMAGE="lab/$NAME"
UPSTREAM_IMAGE="ghcr.io/spark-arena/dgx-vllm-eugr-nightly@sha256:b77010699ec42ab88b3409f4dd101f2288dfd8895e2778e5bb737e03a20953f0"
NETWORK="llm-sandbox"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local cache_dir="${HF_HOME:-$HOME/.cache/huggingface}"
    local -a token_args=()
    if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
        printf 'image missing; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        printf 'container already exists; run ./lab status %s, or down/up to replace it\n' "$NAME" >&2
        return 1
    fi
    mkdir -p -- "$cache_dir"
    [[ -n "${HF_TOKEN:-}" ]] && token_args+=(--env HF_TOKEN)
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null

    printf 'Chisel uses an English reduced draft vocabulary; Korean acceptance and speed need local measurement.\n'
    docker run -d --name "$NAME" --network "$NETWORK" --gpus all --ipc=host \
        -p "127.0.0.1:$PORT:8000" \
        -v "$cache_dir:/root/.cache/huggingface" \
        -v "$NAME-vllm:/root/.cache/vllm" \
        -v "$NAME-flashinfer:/root/.cache/flashinfer" \
        -v "$NAME-triton:/root/.triton" \
        "${token_args[@]}" \
        -e VLLM_ENGINE_READY_TIMEOUT_S=3600 \
        "$IMAGE" "$MODEL" --revision "$MODEL_REVISION" --tokenizer-revision "$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 \
        --tensor-parallel-size 1 --pipeline-parallel-size 1 --trust-remote-code \
        --gpu-memory-utilization 0.6 --max-model-len 262144 \
        --max-num-seqs 4 --max-num-batched-tokens 16384 --enable-chunked-prefill \
        --skip-mm-profiling --limit-mm-per-prompt '{"image":0,"video":0}' \
        --reasoning-parser qwen3 --tool-call-parser qwen3_coder --enable-auto-tool-choice \
        --generation-config auto \
        --speculative-config "{\"method\":\"dflash\",\"model\":\"$DRAFT_MODEL\",\"revision\":\"$DRAFT_REVISION\",\"num_speculative_tokens\":10}" \
        --default-chat-template-kwargs '{"enable_thinking":true,"reasoning_effort":"medium"}' \
        --mamba-ssm-cache-dtype bfloat16 \
        --additional-config '{"chisel_gdn_replay":8,"chisel_draft_vocab":"qwen3.8-27b-100k","chisel_draft_vocab_fp8":true}'
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker stop --time 30 "$NAME" >/dev/null || return
        docker rm "$NAME" >/dev/null || return
    fi
    printf '%s stopped; model and kernel caches retained\n' "$NAME"
}
