#!/usr/bin/env bash

NAME="qwen4-35b-a3b-vllm-nvidia"
MODEL="RadixArk/Qwen4-35B-A3B-NVFP4"
MODEL_REVISION="b5e5f103d0413640b83981af5b9cb932fd0e6d53"
SERVED_MODEL="$NAME"
ENGINE="vllm"
PORT="${LAB_PORT:-8019}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
SOURCE="official/nvidia"
SOURCE_URL="https://github.com/NVIDIA/local-ai-inference-recipes/blob/9ba35fd7c76e1fcd09456fdd51e3ee9cd85f2e85/models/qwen/qwen4-35b-a3b/dgx-spark/linux/vllm/128gb/nvfp4/recipe.yaml"
UPSTREAM_IMAGE="vllm/vllm-openai@sha256:d835af2c76ac370346ada7d8e8e61152fbf0a401b03f7732be3039fb49951d67"
VLLM_COMMIT="f247de72ba79b767ef778ec3b8ae042f77f56c13"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
HUB_CACHE="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
REPO_CACHE="models--${MODEL//\//--}"
# llama-benchy reads tokenizer.json. vLLM uses the native Qwen4 encoder instead.
BENCH_TOKENIZER="$HUB_CACHE/$REPO_CACHE/snapshots/$MODEL_REVISION/tokenizer-compat/tokenizer.json"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local container cache available_gib driver
    local -a token_args=() vision_args=()
    if [[ "$(docker image inspect --format '{{index .Config.Labels "ai.vllm.build.commit"}}' "$IMAGE" 2>/dev/null)" != "$VLLM_COMMIT" ]]; then
        printf 'image missing or outdated; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    for container in "$NAME" "$NAME-prepare"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            printf '%s already exists; inspect it or run ./lab down %s first\n' "$container" "$NAME" >&2
            return 1
        fi
    done
    # The upstream 0.80 budget is about 97 GiB on a 128 GB Spark.
    available_gib=$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)
    if (( available_gib < 100 )); then
        printf 'Only %s GiB available. Free at least 100 GiB before starting this Qwen4 recipe.\n' "$available_gib" >&2
        return 1
    fi
    mkdir -p -- "$HUB_CACHE"
    cache=$(realpath -- "$HUB_CACHE")
    [[ -n "${HF_TOKEN:-}" ]] && token_args+=(--env HF_TOKEN)
    printf 'Preparing pinned RadixArk Qwen4 (~47 GB) and verifying tokenizer/processor code.\n'
    docker run --rm --name "$NAME-prepare" --label "io.llm-sandbox.owner=$NAME" --cpus 4 --memory 4g --memory-swap 4g \
        --user "$(id -u):$(id -g)" -e HOME=/tmp -e HF_HOME=/tmp/hf \
        -v "$cache:/hf/hub" -v "$DIR/prepare.py:/prepare.py:ro" "${token_args[@]}" \
        --entrypoint python3 "$IMAGE" /prepare.py "$MODEL" "$MODEL_REVISION" || return

    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    # The GB10 vision encoder needs a driver that can JIT CUDA 13.2 PTX.
    driver=$(nvidia-smi -i 0 --query-gpu=driver_version --format=csv,noheader 2>/dev/null) || driver=
    if [[ ! ${driver%%.*} =~ ^[0-9]+$ ]] || (( ${driver%%.*} < 595 )); then
        printf 'Using text-only Qwen4 (vision requires R595+, detected %s).\n' "${driver:-unknown}"
        vision_args+=(--language-model-only)
    fi
    # Use the same local snapshot for the model, tokenizer and processor.
    docker run -d --name "$NAME" --label "io.llm-sandbox.owner=$NAME" --network "$NETWORK" --gpus all --shm-size 16g \
        --ulimit memlock=-1 --ulimit stack=67108864 -p "127.0.0.1:$PORT:8000" \
        -v "$cache/$REPO_CACHE:/model:ro" -v "$NAME-vllm:/root/.cache/vllm" \
        -v "$NAME-flashinfer:/root/.cache/flashinfer" -v "$NAME-triton:/root/.triton" \
        -e SAFETENSORS_FAST_GPU=1 -e VLLM_WORKER_MULTIPROC_METHOD=spawn \
        -e HF_HUB_OFFLINE=1 -e TRANSFORMERS_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 \
        "$IMAGE" "/model/snapshots/$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 \
        "${vision_args[@]}" --trust-remote-code --tokenizer-mode qwen4 --tensor-parallel-size 1 \
        --max-model-len auto --attention-config.indexer_kv_dtype fp8 \
        --moe-backend marlin --kv-cache-dtype fp8 --gpu-memory-utilization 0.80 \
        --max-num-seqs 8 --max-num-batched-tokens 8192 \
        --enable-chunked-prefill --enable-prefix-caching --async-scheduling \
        --disable-flashinfer-autotune --engram-config '{"cpu_offload":false}' \
        --reasoning-parser qwen4 --tool-call-parser qwen4 \
        --enable-auto-tool-choice --exclude-tools-when-tool-choice-none \
        --speculative-config '{"method":"mtp","num_speculative_tokens":3,"index_share_for_mtp_iteration":true,"draft_lm_head_quantization":"nvfp4"}' \
        --compilation-config '{"cudagraph_mode":"FULL_AND_PIECEWISE"}'
}

down() {
    local container identity id
    for container in "$NAME-prepare" "$NAME"; do
        identity=$(docker container inspect --format '{{.Id}} {{index .Config.Labels "io.llm-sandbox.owner"}}' "$container" 2>/dev/null) || continue
        if [[ ${identity#* } != "$NAME" ]]; then
            printf 'refusing to remove unowned container %s\n' "$container" >&2
            return 1
        fi
        id=${identity%% *}
        docker stop --time 30 "$id" >/dev/null || return
        # Preparation uses --rm and may already have disappeared.
        if docker container inspect "$id" >/dev/null 2>&1; then
            docker rm "$id" >/dev/null || return
        fi
    done
}
