---
type: Guide
title: API, Open WebUI, and Report Access
description: 실행한 모델과 benchmark report를 local 또는 remote 환경에서 여는 방법.
tags: [api, open-webui, remote, report]
timestamp: 2026-08-25
---

# 모델 API, Open WebUI, report 열기

## 모델 실행

```bash
NAME="your-recipe"

./lab up "$NAME"
./lab status "$NAME"
```

`up` 출력에서 사용할 주소 확인:

- `Host API`: 같은 host의 terminal, editor, API client
- `Docker API`: Open WebUI처럼 같은 Docker network의 container

Recipe hostname은 Docker 내부 주소이므로 다른 PC의 browser에서는 열리지 않음.

## Open WebUI

1. Browser에서 `http://127.0.0.1:12000` 접속
2. `Admin Settings → Connections → OpenAI`에서 connection 추가
3. URL에 `./lab up`이 출력한 `Docker API` 입력
4. API key가 없는 recipe는 key를 비워 두고 저장
5. Model 목록에서 `SERVED_MODEL` 선택

설치·network 설정: [Open WebUI Operations](open-webui.md)

## Benchmark report

```bash
./lab report
python3 -m http.server 8765 --bind 127.0.0.1 --directory results
```

- Report: `http://127.0.0.1:8765/report.html`
- Server 종료: `Ctrl-C`

## Remote host에서 열기

VS Code `Ports` 탭 또는 SSH tunnel로 필요한 port만 전달:

- Model API: recipe의 `Host API` port
- Open WebUI: `12000`
- Report: `8765`

전달 후 local browser에서 `http://127.0.0.1:<port>` 사용. Recipe의 Docker hostname이나 remote host의 `127.0.0.1`을 browser에 직접 입력하지 않음.
