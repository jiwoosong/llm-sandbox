#!/usr/bin/env bash

NAME="mistral5-nano-95b-a7b-vllm-djordje"
ENGINE="vllm"
MODEL="mistralai/NemoChonk-Nano-95B-A7B-Preview"
MODEL_REVISION="8b1fcd46eae2d962c3ccdab0d1dc929990ac2a07"
BENCH_TOKENIZER="${LAB_BENCH_TOKENIZER:-$MODEL}"
SERVED_MODEL="$NAME"
SOURCE="community/djordje"
UPSTREAM_REPO="Djordje-Stojanovic/dgx-spark-inferencetune"
UPSTREAM_COMMIT="d85f0c07b127ec36c74899fc0e0f1169c59ff29e"
SOURCE_URL="https://github.com/$UPSTREAM_REPO/tree/$UPSTREAM_COMMIT/nemochonk-95b"
BASE_IMAGE="vllm/vllm-openai:nightly-5443de9e975463966b139b7d0432f074b3f0cfc2@sha256:c5386f49ce892849d0e8eaa1012017c65476279c924b1aa81bc1b2faf9e8a58a"
IMAGE="lab/$NAME"
PORT="${LAB_PORT:-8020}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
NETWORK="llm-sandbox"

build() {
    docker build --platform linux/arm64 --build-arg "BASE_IMAGE=$BASE_IMAGE" \
        --build-arg "TUNE_REVISION=$UPSTREAM_COMMIT" --label "io.llm-sandbox.recipe=$NAME" \
        -t "$IMAGE" "$DIR"
}

up() {
    local hub="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
    local container model_dir available_gib
    if [[ $(docker image inspect --format '{{index .Config.Labels "io.llm-sandbox.upstream"}}' "$IMAGE" 2>/dev/null) != "$UPSTREAM_REPO@$UPSTREAM_COMMIT" ]]; then
        printf 'missing or outdated image, run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    for container in "$NAME" "$NAME-prepare"; do
        if docker container inspect "$container" >/dev/null 2>&1; then
            printf '%s already exists, check ./lab status %s first\n' "$container" "$NAME" >&2
            return 1
        fi
    done
    available_gib=$(awk '/^MemAvailable:/ {printf "%d", $2/1048576}' /proc/meminfo)
    if (( available_gib < ${MIN_FREE_GIB:-96} )); then
        printf 'only %s GiB available, stop other large workloads first\n' "$available_gib" >&2
        return 1
    fi

    mkdir -p -- "$hub"
    hub=$(realpath -- "$hub")
    printf 'Preparing Mistral 5 Nano (~63.3 GB), checking all seven files before GPU launch.\n'
    docker run --rm --name "$NAME-prepare" --label "io.llm-sandbox.owner=$NAME" \
        --user "$(id -u):$(id -g)" -e HOME=/tmp -e HF_TOKEN -e HF_HUB_CACHE=/hf/hub \
        -v "$hub:/hf/hub" --entrypoint python3 "$IMAGE" -c '
import subprocess, sys
from pathlib import Path
from huggingface_hub import snapshot_download
manifest = Path("/opt/tune/nemochonk-95b/weights.sha256")
files = [row.split()[1] for row in manifest.read_text().splitlines()]
snapshot = snapshot_download(sys.argv[1], revision=sys.argv[2], allow_patterns=files, max_workers=2)
subprocess.run(["sha256sum", "-c", str(manifest)], cwd=snapshot, check=True)
' "$MODEL" "$MODEL_REVISION" || return
    model_dir=$(realpath -e -- "$hub/models--${MODEL//\//--}") || return
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null
    docker run -d --name "$NAME" --label "io.llm-sandbox.owner=$NAME" --network "$NETWORK" \
        --init --gpus all --ipc=host --ulimit memlock=-1 --ulimit stack=67108864 \
        -p "127.0.0.1:$PORT:8000" -v "$model_dir:/hfrepo:ro" -v "$NAME-kernels:/root/.cache" \
        -e MODE=fast -e BIND=0.0.0.0 -e "SERVED_MODEL=$SERVED_MODEL" -e HF_HUB_OFFLINE=1 \
        --entrypoint /bin/bash "$IMAGE" /opt/tune/nemochonk-95b/engine.sh "/hfrepo/snapshots/$MODEL_REVISION"
}

down() {
    local container identity
    for container in "$NAME-prepare" "$NAME"; do
        identity=$(docker container inspect --format '{{.Id}} {{index .Config.Labels "io.llm-sandbox.owner"}}' "$container" 2>/dev/null) || continue
        if [[ ${identity#* } != "$NAME" ]]; then
            printf 'refusing to remove unowned container %s\n' "$container" >&2
            return 1
        fi
        docker rm -f "${identity%% *}" >/dev/null || return
    done
}
