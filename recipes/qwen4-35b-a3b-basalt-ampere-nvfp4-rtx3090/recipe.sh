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

_basalt_key_hint() {
    printf '  export TOOL_EVAL_API_KEY="$(cat "${BASALT_DATA_DIR:-$HOME/.cache/llm-sandbox/basalt}/api-key")"\n'
}

recipe_guide() {
    local data_dir="${BASALT_DATA_DIR:-$HOME/.cache/llm-sandbox/basalt}"
    printf 'RTX 3090 실행 안내 · 프로젝트 폴더에서 sudo 없이 실행하세요.\n\n'
    printf '  NAME=%s\n\n' "$NAME"
    printf '현재 파일 위치  %s\n' "$data_dir"
    if [[ -s "$data_dir/models/Qwen4-35B-A3B-UD-IQ3_XXS.basalt" && -s "$data_dir/api-key" ]]; then
        echo '모델과 키 파일이 있습니다. 이미지도 빌드했다면 2번부터 시작하세요.'
    else
        echo '모델 또는 키 파일이 없습니다. 1번의 준비 명령을 확인하세요.'
    fi
    cat <<'EOF'

1. 처음 설치할 때
  bash "recipes/$NAME/setup-host.sh"   # Docker와 NVIDIA 환경을 구성할 때만
  python3 "recipes/$NAME/prepare.py"   # 모델과 키 준비
  ./lab build "$NAME"                  # 이미지가 없거나 변경된 경우

2. 서버 시작
  ./lab up "$NAME" --follow

  Ctrl+C로 로그 조회만 끝내세요. 서버는 계속 실행됩니다.
  로그 없이 시작하려면 --follow를 빼세요.

3. 상태 확인 (새 터미널에서는 위의 NAME도 다시 설정하세요)
EOF
    _basalt_key_hint
    cat <<'EOF'
  ./lab status "$NAME"

  첫 추론 요청이 들어오면 모델이 GPU에 로드됩니다.
  이미 실행 중이라면 다시 시작할 필요 없이 로그를 확인하세요.
  ./lab logs "$NAME" --follow

4. 사용을 마치면 서버 종료 (모델 파일은 유지됩니다)
  ./lab down "$NAME"
EOF
}

_basalt_init() {
    (( EUID != 0 )) || {
        printf 'Run as your normal user: ./lab %s %s (without sudo)\n' "$1" "$NAME" >&2
        return 1
    }
    # Never switch a custom Docker endpoint to root's local daemon.
    if [[ -z "${BASALT_DOCKER_SUDO:-}${DOCKER_HOST:-}${DOCKER_CONTEXT:-}" &&
          -S /var/run/docker.sock && ! -w /var/run/docker.sock &&
          "$(docker context show)" == default ]]; then
        BASALT_DOCKER_SUDO=1
    fi
}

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
    [[ "$data_dir" == /* ]] || { printf 'BASALT_DATA_DIR must be absolute\n' >&2; return 1; }
    BASALT_MODEL_DIR="$data_dir/models" BASALT_KEY_FILE="$data_dir/api-key" \
        LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" \
        _basalt_docker compose --project-directory "$DIR" -f "$DIR/compose.yaml" "$@"
}

build() {
    _basalt_init build || return 1
    _basalt_compose build basalt
    printf '이미지 빌드 완료. 모델 준비를 마쳤다면 다음 명령으로 시작하세요.\n  ./lab up %s --follow\n' "$NAME"
}

up() {
    _basalt_init up || return 1
    local data_dir="${BASALT_DATA_DIR:-$HOME/.cache/llm-sandbox/basalt}"
    local capability
    [[ -s "$data_dir/models/Qwen4-35B-A3B-UD-IQ3_XXS.basalt" && -s "$data_dir/api-key" ]] || {
        printf '모델 또는 키 파일이 없습니다. 먼저 아래 명령을 실행하세요.\n  python3 recipes/%s/prepare.py\n전체 순서 확인  ./lab guide\n' "$NAME" >&2; return 1;
    }
    [[ "$(uname -m)" == x86_64 ]] || { printf 'This recipe requires an amd64 host\n' >&2; return 1; }
    capability=$(nvidia-smi -i "${BASALT_GPU:-0}" --query-gpu=compute_cap --format=csv,noheader)
    [[ "$capability" == "8.6" ]] || { printf 'Expected compute capability 8.6, got %s; select one matching GPU with BASALT_GPU\n' "$capability" >&2; return 1; }
    _basalt_docker network inspect "$NETWORK" >/dev/null 2>&1 || _basalt_docker network create "$NETWORK" >/dev/null
    # Only this recipe's named volume is changed; the service itself remains non-root.
    _basalt_compose run --rm --no-deps --user 0:0 --cap-add CHOWN \
        --entrypoint /bin/chown basalt -hR "$(id -u):$(id -g)" /data
    _basalt_compose up -d --no-build
    if [[ -z "${TOOL_EVAL_API_KEY:-}" ]]; then
        echo '상태 확인이나 벤치마크 전에 이 터미널에서 키를 설정하세요.'
        _basalt_key_hint
    fi
}

down() {
    _basalt_init down || return 1
    # Preserve model files and the app state volume. Never remove other Compose projects.
    _basalt_compose down --timeout 20
    printf '서버를 종료했습니다. 모델은 그대로 있습니다.\n다시 시작하려면  ./lab up %s --follow\n' "$NAME"
}

docker_logs() {
    _basalt_init logs || return 1
    local -a options=(--tail 100)
    if [[ "${1:-}" == --follow ]]; then
        echo 'Ctrl+C로 로그 조회만 종료합니다. 서버는 계속 실행됩니다.'
        options+=(--follow)
    fi
    _basalt_compose ps --all
    _basalt_compose logs "${options[@]}"
}
