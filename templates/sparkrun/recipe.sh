#!/usr/bin/env bash

NAME=$(basename -- "$DIR")
MODEL="Qwen/Qwen3-1.7B"
SERVED_MODEL="qwen3-1.7b"
ENGINE="sglang"
BASE_URL="http://127.0.0.1:8000/v1"
SOURCE="local/lab"
SOURCE_URL=""

build() {
    :
}

up() {
    sparkrun run "$DIR/sparkrun.yaml" --ensure --no-follow
}

down() {
    # SparkRun 0.3.4 resolves an existing recipe YAML path as a stop target.
    sparkrun stop "$DIR/sparkrun.yaml"
}
