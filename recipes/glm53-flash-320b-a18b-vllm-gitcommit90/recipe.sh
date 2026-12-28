#!/usr/bin/env bash

NAME="glm53-flash-320b-a18b-vllm-gitcommit90"
MODEL="turboderp/GLM-5.3-Flash-exl3"
MODEL_REVISION="51058cd551c7e570d87bd32a4adee720edce2349"
DRAFT_MODEL="incoai/GLM-5.3-Flash-DFlash2"
# Same config/weight blobs as upstream bf582e4; publisher updated the model card.
DRAFT_REVISION="6cc6c481eee930a5139619ed919f78726371adbc"
SERVED_MODEL="$NAME"
ENGINE="vllm"
SOURCE="community/gitcommit90"
SOURCE_URL="https://github.com/gitcommit90/glm-5.3-one-spark/tree/ddc28b11e10c0f40112506944b99fd1a79448379"
UPSTREAM_IMAGE="ghcr.io/gitcommit90/glm-5.3-one-spark@sha256:ba6db0547b24162854948fb16cda68dd4408360e03aeba480edb8d3d876eaeef"
IMAGE="lab/$NAME"
PORT="${LAB_PORT:-8010}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
NETWORK="llm-sandbox"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    local hub_cache container
    local -a token_args=()
    if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
        printf 'image missing; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    for container in "$NAME" "$NAME-prepare"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            printf '%s already exists; inspect it or run ./lab down %s first\n' "$container" "$NAME" >&2
            return 1
        fi
    done
    hub_cache="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
    mkdir -p -- "$hub_cache"
    hub_cache=$(realpath -- "$hub_cache")
    [[ -n "${HF_TOKEN:-}" ]] && token_args+=(--env HF_TOKEN)
    printf 'Preparing pinned GLM target (~85 GB) and DFlash2; stop other large models first.\n'
    docker run --rm --name "$NAME-prepare" --cpus 4 --memory 4g --memory-swap 4g \
        -v "$hub_cache:/hf/hub" -e HF_HUB_CACHE=/hf/hub \
        "${token_args[@]}" --entrypoint python3 "$IMAGE" -c \
        'import sys; from huggingface_hub import snapshot_download; [snapshot_download(repo_id=sys.argv[i], revision=sys.argv[i+1]) for i in (1, 3)]' \
        "$MODEL" "$MODEL_REVISION" "$DRAFT_MODEL" "$DRAFT_REVISION" || return

    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    docker run -d --name "$NAME" --network "$NETWORK" --gpus all --ipc=host \
        --shm-size 32g --stop-timeout 10 --cap-add IPC_LOCK \
        --ulimit memlock=-1 --ulimit stack=67108864 \
        -p "127.0.0.1:$PORT:8000" \
        -v "$hub_cache:/hf/hub:ro" \
        -v "$NAME-vllm:/root/.cache/vllm" \
        -v "$NAME-triton:/root/.triton/cache" \
        -v "$NAME-tilelang:/root/.tilelang/cache" \
        -v "$NAME-torchinductor:/tmp/torchinductor_root" \
        --env-file "$DIR/serve.env" \
        -e "MODEL_PATH=/hf/hub/models--${MODEL//\//--}/snapshots/$MODEL_REVISION" \
        -e "DRAFT_PATH=/hf/hub/models--${DRAFT_MODEL//\//--}/snapshots/$DRAFT_REVISION" \
        -e "SERVED_MODEL=$SERVED_MODEL" "$IMAGE"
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
    printf '%s stopped; model and runtime caches retained\n' "$NAME"
}
