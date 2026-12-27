#!/usr/bin/env bash
# All sourcing stays declarative; build, download, launch and bench remain explicit.
NAME="muse-glimmer-1.5-30b-chips-strata-rtx3090"
MODEL="Kujirachan/Muse-Glimmer-1.5-30B-CHiPS-Abliterated-GGUF"
SERVED_MODEL="glimmer-chips-ud-q4_k_xl"
ENGINE="strata"
BENCH_BACKEND="litellm"

BENCH_TOKENIZER="meta-models/Muse-Glimmer-1.5-30B"
BASE_URL="http://127.0.0.1:18103/v1"
CONTAINER_BASE_URL="http://$NAME:8080/v1"
SOURCE="Niko1221/Strata@v0.2.44; $MODEL@aabba3b4719fd57174013a62edaf77c0accb6708"
IMAGE="ghcr.io/niko1221/strata:0.2.44-cuda13@sha256:c6a2b2c6eb7f17d853a7995134919591e33f4783f224986b9dd2ad866462cc47"
NETWORK="llm-sandbox"

_glimmer_init() {
    (( EUID != 0 )) || { printf 'Run ./lab as your normal user; use GLIMMER_DOCKER_SUDO=1 for Docker only\n' >&2; return 1; }
    if [[ -z "${GLIMMER_DOCKER_SUDO:-}${DOCKER_HOST:-}${DOCKER_CONTEXT:-}" &&
          -S /var/run/docker.sock && ! -w /var/run/docker.sock &&
          "$(docker context show)" == default ]]; then
        GLIMMER_DOCKER_SUDO=1
    fi
    _glimmer_docker info >/dev/null
}

_glimmer_docker() {
    local -a command=(docker)
    if [[ "${GLIMMER_DOCKER_SUDO:-0}" == 1 ]]; then
        command=(sudo --preserve-env=DOCKER_HOST,DOCKER_CONTEXT docker)
    fi
    "${command[@]}" "$@"
}

_glimmer_owned() {
    local owner
    owner=$(_glimmer_docker inspect --format '{{index .Config.Labels "io.llm-sandbox.recipe"}}' "$NAME")
    [[ "$owner" == "$NAME" ]] || { printf 'Container name belongs to another workload: %s\n' "$NAME" >&2; return 1; }
}

build() {
    _glimmer_init || return 1
    _glimmer_docker pull --platform linux/amd64 "$IMAGE"
}

up() {
    _glimmer_init || return 1
    local data_dir="${GLIMMER_DATA_DIR:-$HOME/.cache/llm-sandbox/glimmer}"
    local capability
    [[ "$data_dir" == /* && -s "$data_dir/api-key" ]] || {
        printf 'Prepare first: python3 recipes/%s/prepare.py\n' "$NAME" >&2; return 1;
    }
    mkdir -p -m 700 "$data_dir/strata" || return 1
    [[ "$(uname -m)" == x86_64 ]] || { printf 'This recipe requires an amd64 host\n' >&2; return 1; }
    capability=$(nvidia-smi -i "${GLIMMER_GPU:-0}" --query-gpu=compute_cap --format=csv,noheader)
    [[ "$capability" == '8.6' ]] || { printf 'Expected compute capability 8.6; got %s. Select one matching GPU with GLIMMER_GPU.\n' "$capability" >&2; return 1; }
    if _glimmer_docker container inspect "$NAME" >/dev/null 2>&1; then
        _glimmer_owned || return 1
        if [[ "$(_glimmer_docker inspect --format '{{.State.Running}}' "$NAME")" == true ]]; then
            printf '%s is already running. Use lab down before changing its configuration.\n' "$NAME"
            return
        fi
        _glimmer_docker rm "$NAME" >/dev/null
    fi
    _glimmer_docker network inspect "$NETWORK" >/dev/null 2>&1 || _glimmer_docker network create "$NETWORK" >/dev/null
    _glimmer_docker run -d --pull never --restart no \
        --name "$NAME" --label "io.llm-sandbox.recipe=$NAME" --network "$NETWORK" \
        --gpus "device=${GLIMMER_GPU:-0}" --user "$(id -u):$(id -g)" \
        --cap-drop ALL --security-opt no-new-privileges:true \
        --tmpfs "/run:rw,nosuid,nodev,size=4m,uid=$(id -u),gid=$(id -g),mode=0700" \
        --ulimit memlock=-1:-1 --shm-size 1g \
        -p '127.0.0.1:18103:8080' \
        --mount "type=bind,src=$data_dir/strata,dst=/data" \
        --mount "type=bind,src=$data_dir/api-key,dst=/secrets/glimmer-api-key,readonly" \
        --env API_KEY_FILE=/secrets/glimmer-api-key --env-file "$DIR/strata.env" "$IMAGE"
    printf 'Wait for model loading, then ./lab status %s\n' "$NAME"
    printf 'Export TOOL_EVAL_API_KEY from %s/api-key for status, clients and benchmark.\n' "$data_dir"
}

down() {
    _glimmer_init || return 1
    if _glimmer_docker container inspect "$NAME" >/dev/null 2>&1; then
        _glimmer_owned || return 1
        _glimmer_docker stop --time 60 "$NAME" >/dev/null
        _glimmer_docker rm "$NAME" >/dev/null
    else
        printf '%s is already stopped\n' "$NAME"
    fi
}

docker_logs() {
    _glimmer_init || return 1
    local -a options=(--tail 100)
    [[ "${1:-}" != --follow ]] || options+=(--follow)
    _glimmer_docker logs "${options[@]}" "$NAME"
}

recipe_guide() {
    printf 'NAME=%s\n' "$NAME"
    cat <<'EOF'
  python3 "recipes/$NAME/prepare.py"
  export TOOL_EVAL_API_KEY="$(cat "${GLIMMER_DATA_DIR:-$HOME/.cache/llm-sandbox/glimmer}/api-key")"
  ./lab build "$NAME"
  # First up downloads CHiPS and sidecars into the private Strata cache.
  ./lab up "$NAME" --follow
  ./lab status "$NAME"
  ./lab down "$NAME"
EOF
}
