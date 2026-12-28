#!/usr/bin/env bash

NAME="qwen38-flash-next-125b-a6b-vllm-blazux"
MODEL="RadixArk/Qwen3.8-Flash-Next-NVFP4"
MODEL_REVISION="7b719225242aacd3dbd3f9407468c2ee9a9d2594"
SERVED_MODEL="$NAME"
ENGINE="vllm"
SOURCE="community/blazux"
SOURCE_URL="https://github.com/blazux/qwen3.8-Flash-DGX/tree/a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156"
PORT="${LAB_PORT:-8004}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
IMAGE="lab/$NAME"
UPSTREAM_COMMIT="a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156"
UPSTREAM_IMAGE="lab/blazux-flash-next:$UPSTREAM_COMMIT"
# ARM64 manifest for upstream's vLLM 0.31.0 base, checked 2026-10-18.
BASE_IMAGE="vllm/vllm-openai@sha256:3f7dd5b777d34d1724456ce71f87385dca288c3bb23029ab27dee358f5d2b971"
# Keep the existing converted weights across recipe renames.
HYBRID_VOLUME="qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp-weights"
HYBRID_PATH="/hybrid/$MODEL_REVISION-fp8-v1"
NETWORK="llm-sandbox"

build() {
    docker build --platform linux/arm64 -t "$UPSTREAM_IMAGE" \
        --build-context "vllm/vllm-openai:v0.31.0=docker-image://$BASE_IMAGE" \
        "https://github.com/blazux/qwen3.8-Flash-DGX.git#$UPSTREAM_COMMIT" || return
    docker build --platform linux/arm64 --build-arg "BASE_IMAGE=$UPSTREAM_IMAGE" \
        -t "$IMAGE" "$DIR"
}

up() {
    local cache_dir="${HF_HOME:-$HOME/.cache/huggingface}"
    local -a token_args=()
    if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
        printf 'image missing; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    if [[ "$(docker image inspect --format '{{index .Config.Labels "io.llm-sandbox.upstream"}}' "$IMAGE")" != "blazux/qwen3.8-Flash-DGX@$UPSTREAM_COMMIT" ]]; then
        printf 'image is outdated; run ./lab build %s, then down/up before benchmarking\n' "$NAME" >&2
        return 1
    fi
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        if [[ "$(docker container inspect --format '{{index .Config.Labels "io.llm-sandbox.upstream"}}' "$NAME")" != "blazux/qwen3.8-Flash-DGX@$UPSTREAM_COMMIT" ]]; then
            printf 'container uses an older recipe image; run ./lab down %s, then up again\n' "$NAME" >&2
            return 1
        fi
        if [[ "$(docker inspect -f '{{.State.Running}}' "$NAME")" == true ]]; then
            printf '%s is already running\n' "$NAME"
            return 0
        fi
        printf '%s exists but is stopped; run ./lab down %s first\n' "$NAME" "$NAME" >&2
        return 1
    fi
    mkdir -p -- "$cache_dir"
    [[ -n "${HF_TOKEN:-}" ]] && token_args+=(--env HF_TOKEN)
    printf 'Preparing pinned hybrid weights (first run: CPU conversion, about 13 GB extra disk).\n'
    printf 'Stop other large models before up; this recipe needs most of one Spark.\n'
    # CPU-only preparation. The upstream converter never sees the original index writable.
    docker run --rm --name "$NAME-prepare" --cpus 4 --memory 20g --memory-swap 20g \
        -v "$cache_dir:/hf" -v "$HYBRID_VOLUME:/hybrid" \
        -e HF_HOME=/hf -e HF_HUB_DISABLE_XET=1 -e OMP_NUM_THREADS=4 \
        "${token_args[@]}" --entrypoint python3 "$IMAGE" \
        /opt/lab/prepare.py "$MODEL" "$MODEL_REVISION" "$HYBRID_PATH" || return

    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    # Blazux PIECEWISE capture excludes the CPU PLE lookup from CUDA graphs.
    local split='["vllm::unified_attention_with_output","vllm::unified_mla_attention_with_output","vllm::mamba_mixer2","vllm::mamba_mixer","vllm::short_conv","vllm::qwen4_exp_ple_short_conv","vllm::qwen4_exp_qsa_with_output","vllm::linear_attention","vllm::qwen_gdn_attention_core","vllm::qwen_gdn_attention_core_fused_norm_packed","vllm::gdn_attention_core_xpu","vllm::olmo_hybrid_gdn_full_forward","vllm::sparse_attn_indexer","vllm::rocm_aiter_sparse_attn_indexer","vllm::deepseek_v4_attention","vllm::hpc_rope_norm_forward","vllm::unified_kv_cache_update","vllm::unified_mla_kv_cache_update","vllm::ple_mmap_lookup_ids"]'
    docker run -d --name "$NAME" --network "$NETWORK" --gpus all --ipc=host --shm-size 16g \
        -p "127.0.0.1:$PORT:8000" \
        -v "$cache_dir:/hf:ro" -v "$HYBRID_VOLUME:/hybrid:ro" \
        -e HF_HOME=/hf -e HF_HUB_OFFLINE=1 \
        -e VLLM_PLE_MMAP=1 -e VLLM_PLE_MMAP_WORKERS=32 -e VLLM_PLE_MMAP_PREWARM=0 \
        -e VLLM_PLE_MMAP_MADVISE=random -e VLLM_PLE_MMAP_FAST_ROWS=0 \
        -e VLLM_MTP_DRAFT_VOCAB=/opt/llm/draft_vocab_65536.npy \
        -e VLLM_QSA_EXACT_TOPK=0 -e VLLM_QSA_DET_TOPK=1 \
        -e VLLM_QSA_DET_LIB=/opt/llm/kernel-det/_C_det.so \
        -e VLLM_FP8_HYBRID=1 -e VLLM_USE_DEEP_GEMM=0 \
        -e VLLM_USE_FLASHINFER_SAMPLER=1 -e VLLM_ALLOW_LONG_MAX_MODEL_LEN=0 \
        "$IMAGE" "$HYBRID_PATH" --served-model-name "$SERVED_MODEL" \
        --host 0.0.0.0 --port 8000 --load-format safetensors \
        --max-model-len 262144 --max-num-seqs 8 --gpu-memory-utilization 0.80 \
        --enable-prefix-caching --enable-prompt-tokens-details \
        --enable-chunked-prefill --max-num-batched-tokens 8192 \
        -cc.cudagraph_mode=PIECEWISE "-cc.splitting_ops=$split" \
        --no-enable-flashinfer-autotune --kv-cache-dtype auto \
        --enable-auto-tool-choice --tool-call-parser qwen3_coder --reasoning-parser qwen3 \
        --speculative-config '{"method":"mtp","num_speculative_tokens":2}'
}

down() {
    # An interrupted up may leave its CPU preparation container running.
    local container
    for container in "$NAME-prepare" "$NAME"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            docker stop --time 30 "$container" >/dev/null || return
            # --rm preparation containers disappear on stop.
            if docker container inspect "$container" >/dev/null 2>&1; then
                docker rm "$container" >/dev/null || return
            fi
        fi
    done
    printf '%s stopped; source and hybrid weights retained\n' "$NAME"
}
