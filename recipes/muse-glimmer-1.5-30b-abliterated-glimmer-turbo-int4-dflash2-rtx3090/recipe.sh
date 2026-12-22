#!/usr/bin/env bash
# All sourcing stays declarative; build, download, launch and bench remain explicit.
NAME="muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx3090"
MODEL="mrfakename/Muse-Glimmer-1.5-30B-abliterated"
SERVED_MODEL="$NAME"
ENGINE="glimmer-turbo"
BENCH_BACKEND="llamacpp"
BENCH_TOKENIZER="meta-models/Muse-Glimmer-1.5-30B"
BASE_URL="http://127.0.0.1:18101/v1"
CONTAINER_BASE_URL="http://$NAME:8080/v1"
SOURCE="NevermindNilas/glimmer-turbo@37769c21b5dd7a5bb2115a127153a37ac525bb2d; mrfakename/Muse-Glimmer-1.5-30B-abliterated@ab706eaaf09371da243405ac1c270a35347b28ca"
IMAGE="lab/$NAME"
NETWORK="llm-sandbox"
TARGET_FILE="Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf"
DRAFT_FILE="dflash-Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf"
MMPROJ_FILE="mmproj-Muse-Glimmer-1.5-30B-INT4.gguf"
ADAPTER_FILE="abliteration-lora.gguf"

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
    _glimmer_docker build --platform linux/amd64 --build-arg "BUILD_JOBS=${GLIMMER_BUILD_JOBS:-4}" -t "$IMAGE" "$DIR"
}

up() {
    _glimmer_init || return 1
    local data_dir="${GLIMMER_DATA_DIR:-$HOME/.cache/llm-sandbox/glimmer}"
    local capability
    local -a server_args=()
    [[ "$data_dir" == /* ]] || { printf 'GLIMMER_DATA_DIR must be absolute\n' >&2; return 1; }
    [[ -s "$data_dir/models/$TARGET_FILE" && -s "$data_dir/models/$DRAFT_FILE" && -s "$data_dir/models/$MMPROJ_FILE" && -s "$data_dir/models/$ADAPTER_FILE" && -s "$data_dir/api-key" ]] || {
        printf 'Prepare first: python3 recipes/%s/prepare.py\n' "$NAME" >&2; return 1;
    }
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
    # Native llama-server arguments, one argument per line; no engine flag translation.
    mapfile -t server_args < <(sed '/^[[:space:]]*#/d; /^[[:space:]]*$/d' "$DIR/serve.args")
    _glimmer_docker run -d --pull never --init --restart no \
        --name "$NAME" --label "io.llm-sandbox.recipe=$NAME" --network "$NETWORK" \
        --gpus "device=${GLIMMER_GPU:-0}" --user "$(id -u):$(id -g)" \
        --cap-drop ALL --security-opt no-new-privileges:true \
        --ulimit memlock=-1:-1 --shm-size 1g \
        -p '127.0.0.1:18101:8080' \
        --mount "type=bind,src=$data_dir/models,dst=/models,readonly" \
        --mount "type=bind,src=$data_dir/api-key,dst=/run/secrets/glimmer-api-key,readonly" \
        --env SPEC_TREE_N=32 --env SPEC_TREE_GROW=0.01,0.5,0.8,0.1 \
        --env GLIMMER_ATTN_W8=0 --env GGML_CUDA_U4_BITS=12 --env GLIMMER_MASK_FREE=1 \
        --health-cmd 'curl --fail --silent http://127.0.0.1:8080/health >/dev/null' \
        --health-interval 5s --health-timeout 3s --health-start-period 120s --health-retries 12 \
        "$IMAGE" --model "/models/$TARGET_FILE" --model-draft "/models/$DRAFT_FILE" \
        --alias "$SERVED_MODEL" --host 0.0.0.0 --port 8080 \
        --api-key-file /run/secrets/glimmer-api-key "${server_args[@]}"
    printf 'Wait for model loading, then ./lab status %s\n' "$NAME"
    printf 'Export TOOL_EVAL_API_KEY from %s/api-key for status, clients and benchmark.\n' "$data_dir"
}

down() {
    _glimmer_init || return 1
    if _glimmer_docker container inspect "$NAME" >/dev/null 2>&1; then
        _glimmer_owned || return 1
        _glimmer_docker stop --time 20 "$NAME" >/dev/null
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
    local data_dir="${GLIMMER_DATA_DIR:-$HOME/.cache/llm-sandbox/glimmer}"
    printf 'Muse Glimmer 1.5 / experimental abliterated LoRA / one GPU\n  NAME=%s\n  export GLIMMER_GPU=0\n\n' "$NAME"
    printf 'Cache: %s\n' "$data_dir"
    cat <<'EOF'
Host setup (first time only):
  bash "recipes/$NAME/setup-host.sh"
Prepare official target/draft/vision projector + pinned abliteration LoRA and optional OpenCode:
  python3 "recipes/$NAME/prepare.py" --opencode
  export TOOL_EVAL_API_KEY="$(cat "${GLIMMER_DATA_DIR:-$HOME/.cache/llm-sandbox/glimmer}/api-key")"
Build, then launch separately:
  ./lab build "$NAME"
  ./lab up "$NAME" --follow
GPU vision and 512K context are enabled; validate peak VRAM with scripts/verify-muse-vision.py.
After 300 idle seconds the model sleeps; the next inference reloads it automatically.
Ctrl+C ends logs only. When model loading completes:
  ./lab status "$NAME"
  "recipes/$NAME/opencode" project my-project
Return the GPU to other experiments:
  ./lab down "$NAME"
LoRA applies to the target only; the official DFlash2 draft stays unchanged.
Stop any other model on the same GPU before up.
GPU inference, quality and LoRA/DFlash2 speed require validation on the target host.
EOF
}
