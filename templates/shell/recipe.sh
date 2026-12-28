#!/usr/bin/env bash

NAME=$(basename -- "$DIR")
MODEL="org/model"
SERVED_MODEL="model"
ENGINE="custom"
BASE_URL="http://127.0.0.1:8000/v1"
SOURCE="local/lab"
SOURCE_URL=""

STATE_DIR="${XDG_RUNTIME_DIR:-/tmp}/llm-sandbox/$NAME"

build() {
    # Keep the upstream build workflow here, for example:
    # git -C "$DIR/upstream" apply "$DIR/patches/my.patch"
    # cmake -S "$DIR/upstream" -B "$DIR/build"
    # cmake --build "$DIR/build" -j
    :
}

up() {
    [[ -x "$DIR/serve.sh" ]] || {
        printf 'edit %s/serve.sh and make it executable first\n' "$DIR" >&2
        return 1
    }
    mkdir -p -- "$STATE_DIR"
    nohup "$DIR/serve.sh" >"$STATE_DIR/server.log" 2>&1 &
    printf '%s\n' "$!" >"$STATE_DIR/server.pid"
}

down() {
    if [[ -f "$STATE_DIR/server.pid" ]] && kill -0 "$(<"$STATE_DIR/server.pid")" 2>/dev/null; then
        kill "$(<"$STATE_DIR/server.pid")"
    fi
    rm -f -- "$STATE_DIR/server.pid"
}

status() {
    [[ -f "$STATE_DIR/server.pid" ]] && kill -0 "$(<"$STATE_DIR/server.pid")" 2>/dev/null
}
