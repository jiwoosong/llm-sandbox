#!/usr/bin/env bash

NAME="nemotron35-bolt-74b-a9b-tensorfold-miaai"
MODEL="nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB"
MODEL_REVISION="a326822af111290f2af5ac59ef4b5040347dabc4"
DRAFT_MODEL="nvidia/NVIDIA-Nemotron-3.5-Bolt-74B-A9B-24GB-LiLiCorr"
DRAFT_REVISION="4c6a5613b6d887194a3a5493e3a18a5b3930bb86"
ENGINE="tensorfold"
SERVED_MODEL="$NAME"
SOURCE="community/miaai"
UPSTREAM_COMMIT="6b064a31dd47e4f959e9041d6129eb2bad830481"
SOURCE_URL="https://github.com/MiaAI-Lab/Nemotron-3.5-Bolt-TensorFold-DGX-Spark/tree/$UPSTREAM_COMMIT"
BASE_IMAGE="nvcr.io/nvidia/pytorch:26.07-py3@sha256:7531d90bcbe0e43e1f7363029c7e145ce90eebeb494a7b4695fdba0329d7c3c3"
IMAGE="lab/$NAME"
PORT="${LAB_PORT:-8011}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
NETWORK="llm-sandbox"
CACHE_VOLUME="$NAME-kernels"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local hub_cache="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
    local model_path="/hf/hub/models--${MODEL//\//--}/snapshots/$MODEL_REVISION"
    local draft_path="/hf/hub/models--${DRAFT_MODEL//\//--}/snapshots/$DRAFT_REVISION"
    local available_gib container
    local -a token_args=()
    if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
        printf 'image missing; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    if [[ "$(docker image inspect --format '{{index .Config.Labels "io.llm-sandbox.upstream"}}' "$IMAGE")" != "MiaAI-Lab/Nemotron-3.5-Bolt-TensorFold-DGX-Spark@$UPSTREAM_COMMIT" ]]; then
        printf 'image is outdated; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    for container in "$NAME" "$NAME-prepare"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            printf '%s exists; run ./lab down %s first\n' "$container" "$NAME" >&2
            return 1
        fi
    done
    available_gib=$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)
    if (( available_gib < ${MIN_FREE_GIB:-55} )); then
        printf 'only %s GiB available; stop other large workloads first (need about 55 GiB)\n' "$available_gib" >&2
        return 1
    fi
    mkdir -p -- "$hub_cache"
    hub_cache=$(realpath -- "$hub_cache")
    [[ -n "${HF_TOKEN:-}" ]] && token_args+=(--env HF_TOKEN)
    printf 'Preparing pinned Bolt (~23 GiB) and LiLiCorr (~1.3 GB); existing snapshots are reused.\n'
    docker run --rm --name "$NAME-prepare" --cpus 4 --memory 4g --memory-swap 4g \
        -v "$hub_cache:/hf/hub" -e HF_HUB_CACHE=/hf/hub "${token_args[@]}" \
        --entrypoint python3 "$IMAGE" -c \
        'import subprocess, sys; from huggingface_hub import snapshot_download; paths = [snapshot_download(repo_id=r, revision=v, max_workers=4) for r,v in zip(sys.argv[1::2], sys.argv[2::2])]; subprocess.run([sys.executable, "/opt/bolt-upstream/scripts/ckptcheck.py", paths[0]], check=True)' \
        "$MODEL" "$MODEL_REVISION" "$DRAFT_MODEL" "$DRAFT_REVISION" || return
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    docker run -d --name "$NAME" --network "$NETWORK" --gpus all --ipc=host \
        --ulimit memlock=-1 --ulimit stack=67108864 \
        -p "127.0.0.1:$PORT:8000" \
        -v "$hub_cache:/hf/hub:ro" -v "$CACHE_VOLUME:/cache" \
        -e HF_HUB_CACHE=/hf/hub -e HF_HUB_OFFLINE=1 \
        -e TENSORFOLD_MEMORY_RESERVE_GIB=10 -e TENSORFOLD_NO_UPDATE_CHECK=1 \
        -e BOLT_DRAFT="$draft_path" -e BOLT_KV=bf16 -e BOLT_KV_PIN=0 \
        -e BOLT_SSM_LAZY=1 -e BOLT_DRAFT_Q8=1 -e BOLT_NV4_FP4=1 \
        --entrypoint tensorfold-native "$IMAGE" serve "$model_path" \
        --name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 \
        --context 262144 --parallel 16 --max-tokens 32768 \
        --temperature 1.0 --top-p 0.95 --prompt-cache-gib 8 --thinking \
        --vision --vision-max-images 64 --vision-max-videos 4 \
        --vision-image-tokens 262144 --vision-video-tokens 131072
}

down() {
    local container
    for container in "$NAME-prepare" "$NAME"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            docker stop --time 30 "$container" >/dev/null || return
            if docker container inspect "$container" >/dev/null 2>&1; then
                docker rm "$container" >/dev/null || return
            fi
        fi
    done
    printf '%s stopped; model and kernel caches retained\n' "$NAME"
}
