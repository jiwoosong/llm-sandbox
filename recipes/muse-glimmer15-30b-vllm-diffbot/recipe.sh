#!/usr/bin/env bash

NAME="muse-glimmer15-30b-vllm-diffbot"
MODEL="meta-models/Muse-Glimmer-1.5-30B"
MODEL_REVISION="4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa"
NVFP4_REVISION="10be8b0abc62ea899ac715f7d9ad29517b203604"
DIFFBOT="diffbot/Muse-Glimmer-1.5-30B"
DIFFBOT_REVISION="2be9041faac66e0b8eb0768fc2af0ea63382e639"
SERVED_MODEL="$NAME"
ENGINE="vllm"
SOURCE="community/diffbot"
SOURCE_URL="https://huggingface.co/$DIFFBOT/blob/$DIFFBOT_REVISION/recipe/dgx-spark/serve.sh"
UPSTREAM_IMAGE="vllm/vllm-openai@sha256:fe4b7680937b391c393e30c72324cb7cf16e1c2e8955d1989d52c5aee1aaa92f"
IMAGE="lab/$NAME"
PORT="${LAB_PORT:-8016}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
NETWORK="llm-sandbox"

build() {
    docker build --platform linux/arm64 --build-arg "DIFFBOT_REVISION=$DIFFBOT_REVISION" -t "$IMAGE" "$DIR"
}

up() {
    local hub="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
    local container available_gib label
    if ! label=$(docker image inspect --format '{{index .Config.Labels "io.llm-sandbox.upstream"}}' "$IMAGE") ||
        [[ "$label" != "$DIFFBOT@$DIFFBOT_REVISION" ]]; then
        printf 'image missing or outdated; run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    for container in "$NAME" "$NAME-prepare"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            printf '%s exists; inspect it or run ./lab down %s first\n' "$container" "$NAME" >&2
            return 1
        fi
    done
    available_gib=$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)
    if (( available_gib < ${MIN_FREE_GIB:-90} )); then
        printf 'only %s GiB available; stop other large models first\n' "$available_gib" >&2
        return 1
    fi
    mkdir -p -- "$hub"
    hub=$(realpath -- "$hub")
    printf 'Preparing pinned Muse BF16 + NVFP4 and Diffbot drafter (~79 GB on first up).\n'
    docker run --rm --pull never --name "$NAME-prepare" --label "io.llm-sandbox.owner=$NAME" \
        --cpus 4 --memory 4g --memory-swap 4g \
        --user "$(id -u):$(id -g)" -e HOME=/tmp -e HF_HUB_CACHE=/hf/hub --env HF_TOKEN \
        -v "$hub:/hf/hub" -v "$DIR/prepare.py:/opt/prepare.py:ro" \
        --entrypoint python3 "$IMAGE" /opt/prepare.py \
        "$MODEL" "$MODEL_REVISION" "$NVFP4_REVISION" "$DIFFBOT" "$DIFFBOT_REVISION" || return

    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    # Mount whole repositories so relative snapshot -> blob links resolve offline.
    docker run -d --pull never --name "$NAME" --label "io.llm-sandbox.owner=$NAME" \
        --network "$NETWORK" --gpus all --shm-size 16g \
        -p "127.0.0.1:$PORT:8000" \
        -v "$hub/models--${MODEL//\//--}:/target:ro" \
        -v "$hub/models--${MODEL//\//--}-NVFP4:/quant:ro" \
        -v "$hub/models--${DIFFBOT//\//--}:/draft:ro" \
        -v "$NAME-runtime:/root/.cache" --env-file "$DIR/serve.env" \
        -e "G15_NVFP4=/quant/snapshots/$NVFP4_REVISION" \
        "$IMAGE" "/target/snapshots/$MODEL_REVISION" \
        --served-model-name "$SERVED_MODEL" --host 0.0.0.0 --port 8000 --disable-uvicorn-access-log \
        --max-model-len 1048576 --gpu-memory-utilization 0.70 --kv-cache-dtype auto \
        --enable-auto-tool-choice --tool-call-parser muse_glimmer --reasoning-parser muse_glimmer \
        --quantization fp8_per_channel --max-num-seqs 16 \
        --speculative-config "{\"method\":\"dflash\",\"model\":\"/draft/snapshots/$DIFFBOT_REVISION/drafter\",\"num_speculative_tokens\":23,\"num_speculative_tokens_per_batch_size\":[[1,1,23],[2,16,15]]}" \
        --no-enable-extensible-kv-cache --enable-prompt-tokens-details \
        --prefix-cache-retention-interval 4096 --worker-extension-cls gb10_ext.WorkerExtension \
        --compilation-config '{"inductor_compile_config":{"deterministic":true}}'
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
