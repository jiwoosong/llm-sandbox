#!/usr/bin/env bash

# NVIDIA model card + eugr solo recipe, checked 2026-11-12.
# https://huggingface.co/nvidia/Qwen3.8-Flash-Next-FP4-Local
# https://github.com/eugr/spark-vllm-docker/blob/6430ce19343e5c406a3b9c65d2fc8a9f4bc672ba/recipes/qwen3.8-flash-next-nvfp4-solo.yaml
# 125B/6B excludes the additional 51B PLE table and 4B MTP module.
NAME="qwen38-flash-next-125b-a6b-vllm-eugr-fp4-local"
MODEL="nvidia/Qwen3.8-Flash-Next-FP4-Local"
MODEL_REVISION="b9ce18a6887e18c089fdea8509a33e63429a3300"
SERVED_MODEL="$NAME"
ENGINE="vllm"
SOURCE="community/eugr"
SOURCE_URL="https://github.com/eugr/spark-vllm-docker/blob/6430ce19343e5c406a3b9c65d2fc8a9f4bc672ba/recipes/qwen3.8-flash-next-nvfp4-solo.yaml"
PORT="${LAB_PORT:-8005}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
IMAGE="lab/$NAME"
UPSTREAM_IMAGE="eugr/spark-vllm-b12x@sha256:19ab778dd57f019c44caf5df91a671cf688923d1ca9fa8ce92be0c9acb46d215"
NETWORK="llm-sandbox"
# Preserve kernel caches created under the previous recipe name.
CACHE_PREFIX="qwen38-flash-next-125b-a6b-vllm-fp4-local-mtp"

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

    printf 'First up downloads a separate ~96 GiB checkpoint; existing RadixArk/hybrid weights are unchanged.\n'
    printf 'Stop other large models first. Initial B12X tuning can take more than 10 minutes.\n'
    # io_uring PLE offload uses the model card's relaxed seccomp/AppArmor policies.
    # Kernel caches survive down; no additional conversion of the HF checkpoint.
    # The upstream allocator cap bounds A16 preparation separately from vLLM's budget.
    docker run -d --name "$NAME" --network "$NETWORK" --gpus all --ipc=host --shm-size 16g \
        --ulimit memlock=-1 --ulimit stack=67108864 \
        --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
        -p "127.0.0.1:$PORT:8000" \
        -v "$cache_dir:/root/.cache/huggingface" \
        -v "$CACHE_PREFIX-vllm:/root/.cache/vllm" \
        -v "$CACHE_PREFIX-flashinfer:/root/.cache/flashinfer" \
        -v "$CACHE_PREFIX-triton:/root/.triton" \
        -v "$CACHE_PREFIX-b12x:/root/.cache/b12x" \
        "${token_args[@]}" \
        -e VLLM_ENGINE_READY_TIMEOUT_S=3600 \
        -e PYTORCH_ALLOC_CONF=per_process_memory_fraction:0.8 \
        -e VLLM_PLE_TABLE_MEMORY=disk -e B12X_DISK_BACKEND=io_uring \
        -e CUTE_DSL_ARCH=sm_121a -e SAFETENSORS_FAST_GPU=1 \
        -e VLLM_WORKER_MULTIPROC_METHOD=spawn -e VLLM_SSM_CONV_STATE_LAYOUT=DS \
        -e VLLM_USE_AOT_COMPILE=1 -e VLLM_USE_MEGA_AOT_ARTIFACT=1 \
        -e VLLM_USE_V2_MODEL_RUNNER=1 -e B12X_POLICY_MODE=auto \
        -e VLLM_MXFP8_LM_HEAD=1 -e VLLM_B12X_MOE_FP4_LAYER_MAX_INPUT_SCALE=w13 \
        -e VLLM_B12X_MOE_FP4_FORCE_A16=1 -e B12X_W4A16_A4_PREFILL=1 \
        "$IMAGE" "$MODEL" --revision "$MODEL_REVISION" --tokenizer-revision "$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 \
        --tensor-parallel-size 1 --pipeline-parallel-size 1 \
        --mamba-cache-mode align --enable-prefix-caching --enable-chunked-prefill \
        --dtype bfloat16 --kv-cache-dtype fp8 --quantization modelopt_mixed \
        --block-size 16 --load-format b12x \
        --max-model-len 262144 --max-num-seqs 8 --max-num-batched-tokens 4096 \
        --speculative-config '{"method":"mtp","num_speculative_tokens":4}' \
        --gdn-decode-kernel b12x --linear-backend b12x --moe-backend b12x \
        --no-enable-flashinfer-autotune --mm-encoder-tp-mode data \
        --reasoning-parser qwen3 --tool-call-parser qwen3_xml --enable-auto-tool-choice \
        --compilation-config '{"pass_config":{"fuse_act_quant":true}}' \
        --gpu-memory-utilization 0.8
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker stop --time 30 "$NAME" >/dev/null || return
        docker rm "$NAME" >/dev/null || return
    fi
    printf '%s stopped; model and kernel caches retained\n' "$NAME"
}
