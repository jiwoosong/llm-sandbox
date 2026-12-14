#!/usr/bin/env bash
# Sourcing is declarative; preparation, build, launch and benchmark remain separate.
NAME="qwen4-35b-a3b-basalt-ampere-nvfp4-rtx3090"
MODEL="unsloth/Qwen4-35B-A3B-GGUF"
SERVED_MODEL="$NAME"
ENGINE="basalt-ampere"
# Pinned tool-eval-bench accepts a fixed label set; litellm uses its generic OpenAI adapter.
# Actual serving engine remains ENGINE above and in the result catalog.
BENCH_BACKEND="litellm"
BENCH_TOKENIZER="Qwen/Qwen4-35B-A3B"
BASE_URL="http://127.0.0.1:18080/v1"
CONTAINER_BASE_URL="http://$NAME:8080/v1"
SOURCE="dunkman/Basalt-Ampere@v0.7.2-ampere.1"
NETWORK="llm-sandbox"

_basalt_docker() {
    local -a command=(docker)
    if [[ "${BASALT_DOCKER_SUDO:-0}" == 1 ]]; then
        # Compose needs these values across sudo's environment reset.
        command=(sudo --preserve-env=BASALT_MODEL_DIR,BASALT_KEY_FILE,BASALT_GPU,LOCAL_UID,LOCAL_GID docker)
    fi
    "${command[@]}" "$@"
}

_basalt_compose() {
    local data_dir="${BASALT_DATA_DIR:-$HOME/.cache/llm-sandbox/basalt}"
    (( EUID != 0 )) || { printf 'Use BASALT_DOCKER_SUDO=1; do not run sudo ./lab\n' >&2; return 1; }
    [[ "$data_dir" == /* ]] || { printf 'BASALT_DATA_DIR must be absolute\n' >&2; return 1; }
    BASALT_MODEL_DIR="$data_dir/models" BASALT_KEY_FILE="$data_dir/api-key" \
        LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" \
        _basalt_docker compose --project-directory "$DIR" -f "$DIR/compose.yaml" "$@"
}

build() {
    _basalt_compose build basalt
}

up() {
    local data_dir="${BASALT_DATA_DIR:-$HOME/.cache/llm-sandbox/basalt}"
    local capability
    [[ -f "$data_dir/models/Qwen4-35B-A3B-UD-IQ3_XXS.basalt" && -s "$data_dir/api-key" ]] || {
        printf 'Prepare explicitly first: python3 %s/prepare.py\n' "$DIR" >&2; return 1;
    }
    [[ "$(uname -m)" == x86_64 ]] || { printf 'This recipe requires an amd64 host\n' >&2; return 1; }
    capability=$(nvidia-smi -i "${BASALT_GPU:-0}" --query-gpu=compute_cap --format=csv,noheader)
    [[ "$capability" == "8.6" ]] || { printf 'Expected compute capability 8.6, got %s; select one matching GPU with BASALT_GPU\n' "$capability" >&2; return 1; }
    _basalt_docker network inspect "$NETWORK" >/dev/null 2>&1 || _basalt_docker network create "$NETWORK" >/dev/null
    # Only this recipe's named volume is changed; the service itself remains non-root.
    _basalt_compose run --rm --no-deps --user 0:0 --cap-add CHOWN \
        --entrypoint /bin/chown basalt -hR "$(id -u):$(id -g)" /data
    _basalt_compose up -d --no-build
}

down() {
    # Preserve model files and the app state volume. Never remove other Compose projects.
    _basalt_compose down --timeout 20
}
