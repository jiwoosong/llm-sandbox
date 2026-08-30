---
type: Guide
title: Container Clients and Open WebUI
description: Dockerized clients에서 recipe endpoint를 안정적으로 연결하는 방법.
tags: [docker, networking, open-webui, operations]
timestamp: 2026-08-25
---

# Container clients와 Open WebUI

- 빠른 접속 순서: [모델 API, Open WebUI, report 열기](access.md)

## 연결 원칙

- `BASE_URL`: host의 `lab`, `curl`, `tool-eval-bench`가 사용하는 주소
- `CONTAINER_BASE_URL`: 같은 Docker daemon의 client가 사용하는 optional 주소
- Bundled Docker recipe: user-defined bridge `llm-sandbox` 참가
- Container DNS: container 이름을 hostname으로 사용
- Host publish: 계속 `127.0.0.1`에만 bind
- Open WebUI: serving framework가 아니라 OpenAI-compatible API client로 취급

```text
Host
  ./lab / curl ──────────────> 127.0.0.1:<host-port>/v1

Docker network: llm-sandbox
  open-webui ────────────────> <recipe-name>:<container-port>/v1
```

- Host port: 여러 server를 동시에 실행하므로 recipe마다 달라야 함
- Container port: hostname이 다르므로 서로 같아도 충돌하지 않음
- `./lab up`: 두 주소를 출력하지만 model readiness를 기다리지는 않음
- `./lab show <recipe>`: 저장된 주소와 served model 확인

## Recipe 실행

```bash
NAME="gpt-oss-120b-llamacpp-mxfp4"

./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"
```

출력 예:

```text
==> up gpt-oss-120b-llamacpp-mxfp4
...
    Host API:   http://127.0.0.1:8082/v1
    Docker API: http://gpt-oss-120b-llamacpp-mxfp4:8080/v1
    Readiness:  ./lab status gpt-oss-120b-llamacpp-mxfp4
```

- Terminal에서 직접 호출: `Host API`
- Open WebUI 같은 Docker container에서 호출: `Docker API`
- Loading 확인: `./lab status "$NAME"`
- 상세 log: recipe가 Docker container 이름으로 `NAME`을 사용할 때 `docker logs -f "$NAME"`

## Open WebUI 설치

### NVIDIA Sync 설정

- NVIDIA 공식 Sync guide의 container와 volume 구성 유지
- 추가 항목:
  - `--network llm-sandbox`
  - `--add-host=host.docker.internal:host-gateway`
- 첫 항목: bundled Docker recipe 접근
- 두 번째 항목: SparkRun이나 host-network server 접근

NVIDIA Sync Custom app:

- Name: `Open WebUI`
- Port: `12000`
- Auto open in browser: enabled
- Launch Script:

```bash
#!/usr/bin/env bash
set -euo pipefail

NAME="open-webui"
IMAGE="ghcr.io/open-webui/open-webui:ollama"
NETWORK="llm-sandbox"

cleanup() {
  trap - INT TERM HUP QUIT EXIT
  echo "Signal received; stopping ${NAME}..."
  docker stop "${NAME}" >/dev/null 2>&1 || true
}
trap cleanup INT TERM HUP QUIT EXIT

if ! docker info >/dev/null 2>&1; then
  echo "Error: Docker daemon not reachable." >&2
  exit 1
fi

docker network inspect "${NETWORK}" >/dev/null 2>&1 ||
  docker network create "${NETWORK}" >/dev/null

if [ -n "$(docker ps -q --filter "name=^${NAME}$" --filter status=running)" ]; then
  echo "Container ${NAME} is already running."
elif [ -n "$(docker ps -aq --filter "name=^${NAME}$")" ]; then
  echo "Starting existing container ${NAME}..."
  docker start "${NAME}" >/dev/null
else
  echo "Creating and starting ${NAME}..."
  docker run -d \
    -p 12000:8080 \
    --gpus all \
    --network "${NETWORK}" \
    --add-host=host.docker.internal:host-gateway \
    -v open-webui:/app/backend/data \
    -v open-webui-ollama:/root/.ollama \
    --name "${NAME}" \
    "${IMAGE}" >/dev/null
fi

echo "Running. Press Ctrl+C to stop ${NAME}."
while :; do sleep 86400; done
```

### 기존 container를 새 설정으로 전환

- Docker network와 extra host는 기존 container의 `docker start`로 추가되지 않음
- Sync에서 Open WebUI를 먼저 중지
- Data volume은 보존하고 container만 다시 생성

```bash
docker volume inspect open-webui
docker volume inspect open-webui-ollama

docker rm open-webui
```

- 위 Launch Script로 Sync app을 다시 실행
- `docker rm`: container metadata만 삭제
- Account, connection, chat data: `open-webui` volume에 유지
- Ollama data: `open-webui-ollama` volume에 유지
- 초기화 목적이 아니면 두 volume을 삭제하지 않음

## OpenAI connection 추가

1. Open WebUI 접속: `http://localhost:12000`
2. `Admin Settings → Connections → OpenAI`
3. `Add Connection`
4. URL에 `./lab up`의 `Docker API` 입력
5. API key를 recipe에서 설정하지 않았다면 비워 둠
6. `Verify Connection`
7. Save

예:

| Recipe | Open WebUI URL |
|---|---|
| `gpt-oss-20b-llamacpp-mxfp4` | `http://gpt-oss-20b-llamacpp-mxfp4:8080/v1` |
| `gpt-oss-120b-llamacpp-mxfp4` | `http://gpt-oss-120b-llamacpp-mxfp4:8080/v1` |
| `qwen38-27b-vllm-fp8` | `http://qwen38-27b-vllm-fp8:8000/v1` |
| `qwen38-27b-sglang-nvfp4` | `http://qwen38-27b-sglang-nvfp4:30000/v1` |

- Server가 `/v1/models`를 제공하면 model 목록 자동 확인
- Model이 안 보일 때만 `Model IDs (Filter)`에 `SERVED_MODEL` 추가
- Served model 확인: `./lab show <recipe>`
- Recipe마다 base URL이 다르므로 connection은 endpoint별로 한 번 추가
- `down → up` 후에도 container 이름과 URL이 같으므로 connection 재등록 불필요
- 중지된 recipe의 connection은 삭제하지 않고 disable 가능

## Host에서 실행되는 endpoint

SparkRun, host-network container, host process처럼 `llm-sandbox` bridge에 참가하지 않는 server:

```text
http://host.docker.internal:<port>/v1
```

조건:

- Open WebUI container에 `--add-host=host.docker.internal:host-gateway` 필요
- Server가 Docker gateway에서 접근 가능한 host interface에 listen해야 함
- Host의 `127.0.0.1`에만 bind된 service는 gateway 주소로 접근 불가
- Bundled Docker recipe는 loopback publish를 유지하므로 `CONTAINER_BASE_URL` 사용

## 연결 확인

### 전체 상태

```bash
./lab list
./lab status gpt-oss-120b-llamacpp-mxfp4
docker ps --filter name=open-webui
docker network inspect llm-sandbox
```

### Open WebUI container 내부에서 확인

```bash
docker exec open-webui \
  getent hosts gpt-oss-120b-llamacpp-mxfp4

docker exec open-webui \
  curl -fsS http://gpt-oss-120b-llamacpp-mxfp4:8080/v1/models

docker exec open-webui \
  getent hosts host.docker.internal
```

### 문제별 확인

| 증상 | 확인 |
|---|---|
| Recipe hostname을 찾지 못함 | Open WebUI와 recipe가 `llm-sandbox`에 모두 참가했는지 확인 |
| `host.docker.internal`을 찾지 못함 | Open WebUI가 `--add-host=...:host-gateway`로 생성됐는지 확인 |
| Connection refused | `./lab status`, server log, model loading 상태 확인 |
| Model not found | `./lab show`의 Served model과 request model 비교 |
| `down` 후 UI에서 unavailable | 정상; `up` 후 같은 connection이 다시 동작 |
| Saved URL이 계속 실패 | URL 관점이 Host API인지 Docker API인지 확인 |

## 자동 검색과 단일 URL

- Open WebUI는 connection별 `/models`를 읽어 model을 표시
- 실행 중인 Docker container 전체를 자동으로 provider로 등록하지는 않음
- 자동 검색에 Docker socket을 넘기지 않음
- 여러 engine을 단일 URL로 합치려면 LiteLLM 같은 기존 gateway 사용
- `lab`에는 proxy, gateway, service registry를 구현하지 않음

현재 규약의 범위:

- Recipe 시작·종료 후 URL 안정성
- Host client와 container client의 주소 구분
- UI 외 다른 Docker client에서도 동일한 container URL 재사용

## 종료와 정리

```bash
./lab down gpt-oss-120b-llamacpp-mxfp4
```

- Serving container 삭제
- Model cache, image, Open WebUI connection 설정 유지
- Open WebUI 종료: NVIDIA Sync Custom app의 stop 사용

공유 network 삭제는 참가 container가 모두 없을 때만 수행:

```bash
docker network inspect llm-sandbox
docker network rm llm-sandbox
```

- Network 삭제는 model weight나 Open WebUI data를 삭제하지 않음
- 다음 Docker recipe `up`에서 network 재생성
- Open WebUI data 초기화: 별도 의사결정. 일반 cleanup에 포함하지 않음

## Sources

- [NVIDIA DGX Spark: Open WebUI with Ollama](https://build.nvidia.com/spark/open-webui/sync) — checked 2026-08-25
- [Open WebUI: OpenAI-compatible providers](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible/) — checked 2026-08-25
- [Docker: user-defined bridge networks](https://docs.docker.com/engine/network/drivers/bridge/) — checked 2026-08-25
