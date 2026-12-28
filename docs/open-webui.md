---
type: Guide
title: Container Clients and Open WebUI
description: Dockerized client를 recipe endpoint에 연결하고 진단하는 방법.
tags: [docker, networking, open-webui, operations]
timestamp: 2026-09-01
---

# Container clients와 Open WebUI

## 연결 구조

```text
Host client      → 127.0.0.1:<host-port>/v1
Docker client    → <recipe-container>:<container-port>/v1
```

- `BASE_URL`: host의 `lab`, `curl`, benchmark가 사용
- `CONTAINER_BASE_URL`: 같은 Docker network의 Open WebUI 같은 client가 사용
- Bundled Docker recipe와 연결된 client: user-defined bridge `llm-sandbox` 참가
- Host publish: 외부 노출을 피하기 위해 `127.0.0.1` 유지

## 설치와 update

- Open WebUI 설치·update: [NVIDIA Sync guide](https://build.nvidia.com/spark/open-webui/sync) 또는 Open WebUI 공식 절차 사용
- `lab`: Open WebUI image, volume, account, connection DB를 설치하거나 수정하지 않음
- Container 이름 확인:

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
```

이 문서는 container 이름이 `open-webui`라고 가정. 다르면 실제 이름을 사용.

## 한 번 연결

```bash
./lab connect open-webui
```

동작:

- `llm-sandbox` network가 없으면 생성
- 기존 client container를 network에 연결
- 이미 연결되어 있으면 성공 no-op
- Container 삭제·volume 삭제·port 변경 없음
- `lab up`이 Open WebUI를 자동 탐색하거나 변경하지 않음

Open WebUI container가 재생성되면 network membership도 사라지므로 같은 명령을 재실행.

## Model connection 등록

```bash
NAME="your-recipe"

./lab up "$NAME"
./lab status "$NAME"
./lab show "$NAME"
```

Open WebUI `Admin Settings → Connections → OpenAI API 연결 관리`의 `+`:

- URL: `Docker URL`
- API key: endpoint가 요구하지 않으면 비워 두거나 `EMPTY`
- Model: `Served model`
- Connection 활성화·저장 후 model 목록 새로고침

Recipe마다 endpoint가 다르면 connection도 한 번씩 등록. `down` 상태에서는 unavailable이 정상이며, 다시 `up`하면 같은 URL로 복구됨.

## 주소 선택

| 주소 | 사용 위치 |
|---|---|
| `http://127.0.0.1:<host-port>/v1` | Host terminal·editor |
| `http://<recipe-name>:<container-port>/v1` | `llm-sandbox`에 연결된 container |
| `http://host.docker.internal:<port>/v1` | Docker gateway에서 접근 가능하게 listen하는 host process만 |

Bundled recipe는 host port를 loopback에만 publish하므로 `host.docker.internal:<host-port>`가 Open WebUI 주소가 아님.

## 확인

```bash
./lab status "$NAME"
docker network inspect llm-sandbox
```

Open WebUI container 내부에서 확인:

```bash
docker exec open-webui python -c \
  'import urllib.request; print(urllib.request.urlopen("http://RECIPE:PORT/v1/models", timeout=5).read().decode())'
```

`RECIPE:PORT`는 `./lab show "$NAME"`의 Docker URL에서 가져옴.

| 증상 | 처리 |
|---|---|
| `Network problem` | `./lab connect open-webui` 재실행 후 Docker URL 확인 |
| Recipe hostname 해석 실패 | `docker network inspect llm-sandbox`에서 두 container 확인 |
| Connection refused | `./lab status`, server log, model loading 상태 확인 |
| Model not found | `./lab show`의 Served model과 request model 비교 |
| Update 후 모든 Docker URL 실패 | 새 Open WebUI container에 `lab connect` 재실행 |
| 예전 URL만 계속 실패 | 해당 Open WebUI connection을 disable/delete |

## 범위

- Open WebUI는 connection별 `/models`를 읽어 model을 표시
- 실행 중인 Docker container를 provider로 자동 등록하지 않음
- Docker socket을 Open WebUI에 넘기지 않음
- `lab`은 proxy, gateway, service registry를 구현하지 않음

## Sources

- [NVIDIA DGX Spark: Open WebUI with Ollama](https://build.nvidia.com/spark/open-webui/sync) — checked 2026-09-01
- [Open WebUI: OpenAI-compatible providers](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible/) — checked 2026-09-01
- [Docker: user-defined bridge networks](https://docs.docker.com/engine/network/drivers/bridge/) — checked 2026-09-01
