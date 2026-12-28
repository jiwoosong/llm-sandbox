#!/usr/bin/env bash

NAME=$(basename -- "$DIR")
MODEL="org/model"
SERVED_MODEL="model"
ENGINE="vllm"
BASE_URL="http://127.0.0.1:8000/v1"
CONTAINER_BASE_URL="http://$NAME:8000/v1"
SOURCE="local/lab"
SOURCE_URL=""

IMAGE="lab/$NAME"
NETWORK="llm-sandbox"

build() {
    docker build -t "$IMAGE" "$DIR"
}

up() {
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK" >/dev/null

    docker run -d \
        --name "$NAME" \
        --network "$NETWORK" \
        --gpus all \
        --ipc=host \
        -p 127.0.0.1:8000:8000 \
        "$IMAGE" \
        --model "$MODEL" \
        --served-model-name "$SERVED_MODEL"
}

down() {
    if docker container inspect "$NAME" >/dev/null 2>&1; then
        docker rm -f "$NAME" >/dev/null
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}
