#!/usr/bin/env bash

# Single DGX Spark / GB10 coding-speed candidate. See CONFIG.md for tradeoffs.
NAME="qwen38-27b-sglang-lab-dflash2"
MODEL="RadixArk/Qwen3.8-27B-NVFP4"
MODEL_REVISION="554ebba9b5f1b79dc11246341960360e6ef05ef4"
DRAFT_MODEL="maurienne-ai/Qwen3.8-27B-DFlash2-NVFP4-RTNcal"
DRAFT_MODEL_REVISION="bd7a934213c47a9e7ef69eef36bb3325f47fd1f1"
SERVED_MODEL="$NAME"
ENGINE="sglang"
SOURCE="local/sglang-cookbook"
SOURCE_URL="https://docs.sglang.io/cookbook/autoregressive/Qwen/Qwen3.8-27B"
PORT="${LAB_PORT:-30005}"
BASE_URL="http://127.0.0.1:${PORT}/v1"
CONTAINER_BASE_URL="http://$NAME:30000/v1"
IMAGE="lab/$NAME"
UPSTREAM_IMAGE="lmsysorg/sglang:v0.5.21@sha256:1f176b3a1dd1205d2a462ab80ea9fc17769a32e53cb6f3c690efa2dc2c384977"
NETWORK="llm-sandbox"
TACTIC_CACHE_VOLUME="qwen38-27b-sglang-nvfp4-dflash2-draft16-tactics"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local cache_dir="${HF_HOME:-${HOME}/.cache/huggingface}"
    local model_path="/root/.cache/huggingface/hub/models--${MODEL//\//--}/snapshots/$MODEL_REVISION"
    local draft_path="/root/.cache/huggingface/hub/models--${DRAFT_MODEL//\//--}/snapshots/$DRAFT_MODEL_REVISION"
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
    mkdir -p -- "$cache_dir"
    [[ -n "${HF_TOKEN:-}" ]] && env_args+=(--env HF_TOKEN)

    # Complete pinned snapshots before offline startup; local paths avoid
    # changing shared refs/main for the engine's revision-less alias resolver.
    docker run --rm -v "$cache_dir:/root/.cache/huggingface" \
        "${env_args[@]}" --entrypoint python3 "$IMAGE" \
        -c 'from huggingface_hub import snapshot_download; import sys; [snapshot_download(repo_id=r, revision=v, max_workers=8) for r,v in zip(sys.argv[1::2], sys.argv[2::2])]' \
        "$MODEL" "$MODEL_REVISION" "$DRAFT_MODEL" "$DRAFT_MODEL_REVISION"

    docker run -d \
        --name "$NAME" --network "$NETWORK" --gpus all --ipc=host --shm-size 32g \
        -p "127.0.0.1:$PORT:30000" \
        -v "$cache_dir:/root/.cache/huggingface" \
        -v "$TACTIC_CACHE_VOLUME:/root/.cache/sglang" \
        -e HF_HUB_OFFLINE=1 \
        "$IMAGE" \
        sglang serve \
        --model-path "$model_path" \
        --served-model-name "$SERVED_MODEL" \
        --trust-remote-code --host 0.0.0.0 --port 30000 \
        --context-length 262144 \
        --mem-fraction-static 0.65 \
        --attention-backend flashinfer \
        --kv-cache-dtype bfloat16 \
        --chunked-prefill-size 2048 \
        --mamba-ssm-dtype bfloat16 \
        --mamba-radix-cache-strategy extra_buffer \
        --page-size 1 --max-mamba-cache-size 96 \
        --max-running-requests 4 \
        --disable-prefill-cuda-graph \
        --cuda-graph-max-bs-decode 4 \
        --disable-flashinfer-autotune \
        --reasoning-parser qwen3 --tool-call-parser qwen3_coder \
        --speculative-algorithm DFLASH \
        --speculative-draft-model-path "$draft_path" \
        --speculative-draft-model-quantization modelopt_fp4 \
        --speculative-draft-attention-backend flashinfer \
        --speculative-num-draft-tokens 16 \
        --enable-metrics
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
        printf 'removed %s; model and tactic caches were retained\n' "$NAME"
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
