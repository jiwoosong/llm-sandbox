#!/usr/bin/env bash

NAME="qwen4-35b-a3b-strata-lab-ultra"
MODEL="strata-engine/Qwen4-35B-A3B-Strata"
MODEL_REVISION="7075570aadec5c33168c9295521d032bc2b83c48"
SERVED_MODEL="qwen4-35b-a3b-ultra"
ENGINE="strata"
BENCH_BACKEND="litellm"
BENCH_TOKENIZER="Qwen/Qwen4-35B-A3B"
SOURCE="local/strata"
SOURCE_URL="https://github.com/Niko1221/Strata/blob/464a7bde8c67caf98a65a971fa8bc9856720941c/docs/DOCKER.md"
PORT="${LAB_PORT:-8015}"
BASE_URL="http://127.0.0.1:$PORT/v1"
CONTAINER_BASE_URL="http://$NAME:8080/v1"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/llm-sandbox/$NAME"

build() {
    docker build --platform linux/arm64 -t "$IMAGE" "$DIR"
}

up() {
    if [[ $(docker image inspect -f '{{index .Config.Labels "io.llm-sandbox.strata"}}' "$IMAGE" 2>/dev/null) != 0.2.44-arm64 ]]; then
        printf 'Run ./lab build %s first\n' "$NAME" >&2
        return 1
    fi
    mkdir -p -m 700 -- "$DATA_DIR"
    docker network inspect "$NETWORK" >/dev/null 2>&1 || docker network create "$NETWORK" >/dev/null
    printf 'Strata prepares Ultra, PLE, MTP and vision on first start (~41–51 GB). Follow docker logs -f %s\n' "$NAME"
    docker run -d --pull never --name "$NAME" --label "io.llm-sandbox.recipe=$NAME" \
        --network "$NETWORK" --gpus all --user "$(id -u):$(id -g)" \
        --cap-drop ALL --security-opt no-new-privileges:true \
        --tmpfs "/run:rw,nosuid,nodev,size=4m,uid=$(id -u),gid=$(id -g),mode=0700" \
        --ulimit memlock=-1:-1 --shm-size 2g --stop-timeout 120 \
        -p "127.0.0.1:$PORT:8080" --mount "type=bind,src=$DATA_DIR,dst=/data" \
        -e "STRATA_QWEN4_SOURCE=https://huggingface.co/$MODEL/resolve/$MODEL_REVISION" \
        -e FAMILY=qwen4-35b-a3b -e MODEL=Ultra -e CONTEXT=131072 -e PARALLEL=1 \
        -e VISION=gpu -e KV=int8 -e DRAFTING=mtp -e LOOP=off -e TUNE=skip "$IMAGE" || return
    printf 'Client key after startup: %s/state/api-key\n' "$DATA_DIR"
}

status() {
    # Send the generated credential only to this container's own published port.
    [[ -s "$DATA_DIR/state/api-key" && $(docker port "$NAME" 8080/tcp) == "127.0.0.1:$PORT" ]] || return 1
    printf 'Authorization: Bearer %s\n' "$(<"$DATA_DIR/state/api-key")" |
        curl -fsS --connect-timeout 1 --max-time 3 -H @- "$BASE_URL/models" |
        python3 -c 'import json,sys; sys.exit(not any(m["id"] == sys.argv[1] for m in json.load(sys.stdin)["data"]))' "$SERVED_MODEL"
}

down() {
    local identity
    identity=$(docker container inspect -f '{{.Id}} {{index .Config.Labels "io.llm-sandbox.recipe"}}' "$NAME" 2>/dev/null) || return 0
    [[ ${identity#* } == "$NAME" ]] || { echo "Not owned by $NAME" >&2; return 1; }
    docker stop "${identity%% *}" >/dev/null && docker rm "${identity%% *}" >/dev/null
}
