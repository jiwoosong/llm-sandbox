---
type: Guide
title: API, Open WebUI, and Report Access
description: 실행한 모델과 benchmark report를 local 또는 remote 환경에서 여는 방법.
tags: [api, open-webui, remote, report]
timestamp: 2026-09-01
---

# API, Open WebUI, report

## 모델 실행

```bash
NAME="your-recipe"

./lab up "$NAME"
./lab status "$NAME"
./lab show "$NAME"
```

| Client 위치 | 사용할 주소 |
|---|---|
| 같은 host의 terminal·editor | `Host API` / `Base URL` |
| 같은 Docker daemon의 Open WebUI | `Docker API` / `Docker URL` |
| 다른 PC | 필요한 host port를 SSH 또는 VS Code로 forward |

- Recipe hostname은 Docker 내부 주소. Host browser나 다른 PC에서 직접 열지 않음
- Bundled Docker recipe의 Host API는 `127.0.0.1`에만 publish됨
- 따라서 Open WebUI에 `host.docker.internal:<Host API port>`를 등록하지 않음

## OpenCode · Hermes · Pi

일반 설치 클라이언트는 `./lab connect "$NAME" <opencode|hermes|pi> --write --check`로 등록한다. 포워딩 포트를 쓴다면 `--url` 또는 동일한 `LAB_PORT`를 지정한다. [공통 연결·모델 선택·설정 보존](agent-connections.md)을 참조한다. 아래 NVIDIA Sync의 전용 OpenCode 경로도 유지한다.

## Open WebUI 연결

Open WebUI container가 실행 중인 상태에서 한 번 연결:

```bash
./lab connect open-webui
./lab show "$NAME"
```

Open WebUI에서:

1. `Admin Settings → Connections → OpenAI API 연결 관리`의 `+`
2. `Docker URL`과 API key 입력; key가 없으면 비워 두거나 `EMPTY`
3. Connection 활성화 후 저장
4. Model 목록 새로고침
5. `Served model` 이름 선택

- Recipe `down → up`: 같은 Docker URL 재사용
- Open WebUI container 재생성: `./lab connect open-webui` 재실행
- 과거에 실패한 `host.docker.internal` connection: disable 또는 삭제
- 상세 진단: [Open WebUI Operations](open-webui.md)

## Benchmark report

```bash
./lab report
python3 -m http.server 8765 --bind 127.0.0.1 --directory results
```

- URL: `http://127.0.0.1:8765/report.html`
- 종료: `Ctrl-C`

## Remote host에서 열기

VS Code `Ports` 또는 SSH tunnel로 필요한 port만 전달:

- Model API: recipe의 Host API port
- Open WebUI: `docker ps`에 표시된 published host port (`12000`은 NVIDIA Sync 기본 예시)
- Report: `8765`

전달 후 local browser에서 `http://127.0.0.1:<forwarded-port>` 사용.

## NVIDIA Sync에서 모델 선택

Custom app 하나를 등록한다: Name `LLM Selector`, Port `8006`, **Launch in Terminal** 켬,
Auto open in browser 끔. Launch Script:

```bash
exec bash "$HOME/Desktop/Projects/llm-sandbox/scripts/nvidia-sync.sh"
```

첫 화면은 앱/서버 선택이다:

```text
1) Model server
2) OpenCode       [running/stopped]
3) Ollama         [running/stopped]
4) Open WebUI     [running/stopped]
0) Close menu
```

OpenCode·Ollama·Open WebUI는 선택한 앱만 시작/종료한다. 메뉴를 닫아도 실행 중인 앱은 유지된다.
OpenCode 중지는 검증된 NVIDIA Sync process-group claim만 사용하며, 소유 정보가 없는
프로세스는 임의로 kill하지 않는다. 모델 서버를 선택하면 기존 레시피 메뉴로 들어간다.

- `~/.config/llm-sandbox/default-recipe`에 레시피 이름을 한 줄로 저장하면 목록에서 Enter로 선택할 수 있다. 다른 번호를 직접 선택해도 기본값은 유지된다. 목록에 없는 이름은 무시하며, 모델은 준비·실행을 선택할 때만 기동한다.
- 모델 번호 선택 후 핵심 작업만 표시한다. 목록과 상태는 `lab list`, 접속 정보는 `lab show`에서 가져온다. 메뉴의 API 검사는 공통 `LAB_PORT=8006` 기준이다.

| 번호 | 작업 | 처리 |
|---|---|---|
| 1 | 준비·실행 | `lab build` → `lab up` → API 준비 확인 → OpenCode 설정 자동 갱신 |
| 2 | 상태·로그 | `lab status`와 실시간 engine log, 준비되면 OpenCode 설정 갱신 |
| 3 | 종료 | 선택한 recipe의 `lab down` |
| 0 | 다른 모델 선택 | 목록 새로 조회 |
| q | 메뉴 닫기 | 모델 container 유지 |

- 실행 중인 모델은 1번에서도 재사용한다. 설정을 바꾸려면 3번 종료 후 1번 준비·실행을 선택한다. 다른 모델은 자동 종료하지 않는다.
- 1번은 사용자가 선택한 준비·실행 묶음이다. CLI의 개별 `lab build/up/down` 명령은 계속 독립적이다. 빌드나 실행이 실패하면 원래 오류와 종료 코드를 보여 주고 메뉴로 돌아온다.
- 이미지 빌드·갱신, weight 다운로드, engine loading 출력과 경과 시간을 보여 준다. API 준비는 15초마다 검사한다. 로그 화면에서 Enter를 누르면 모델을 유지하고 메뉴로 돌아온다.
- Sync PC API: `http://127.0.0.1:8006/v1`. Docker Open WebUI를 쓸 때만 CLI에서 `./lab connect open-webui` 후 READY에 표시된 Docker API를 등록한다.
- 다른 shell에서 status/bench 실행 시에도 `LAB_PORT=8006 ./lab status <recipe>`처럼 같은 port를 지정한다.

### OpenCode 자동 연결

`READY` 시 `scripts/opencode-local.py --configure-only --model <served-id>`를 호출한다.
실제 `/v1/models` 응답에 선택한 ID가 있는지 확인한 후
`~/.config/opencode/llm-sandbox.json`을 원자적으로 갱신한다. 기본 model과 small model은
동일한 local model, base URL은 `http://127.0.0.1:8006/v1`, 기본 placeholder key는 `EMPTY`다.
Qwen4 Strata Ultra가 8006을 매핑한 경우에만 자동 생성된 키를 파일 참조로 연결한다.
모델 전환 전 실행 중인 OpenCode를 종료하고, 새 모델이 준비되면 다시 시작한다.
API 확인 실패나 model 불일치 시 기존 설정을 보존한다.

Sync의 OpenCode 항목(Port `4096`, URL Path 빈 값, Auto open in browser 켬)의 Launch Script:

```bash
exec bash "$HOME/Desktop/Projects/llm-sandbox/scripts/opencode-sync.sh"
```

OpenCode 실행 때도 API에서 model ID를 읽어 설정을 새로 만들므로, 메뉴에서 준비 완료를
기다리지 않고 나왔더라도 서버가 준비되어 있다면 연결된다. 기존 설치된 OpenCode binary를
사용하며 기본 web workspace는 `~/opencode`다. 모델을 바꾼 뒤 이미 열린 OpenCode는
Close 후 재실행한다. 세션을 자동으로 중단하거나 서버를 강제 재시작하지 않는다.

현재 장비의 `port-4096.bash`에 이 실행 명령을 적용했고 변경 전 파일은 옆의 `.bak`로 보존한다.
NVIDIA Sync 기본 Models 설정이 managed script를 재생성할 경우 위 명령을 Custom OpenCode
항목에 등록하여 사용한다. 모델별 URL·ID를 수동으로 교체할 필요는 없다.

### OpenCode 2.x와 NVIDIA Sync

2026-12-28에 이 DGX에서 [OpenCode 2.6.7](https://github.com/anomalyco/opencode/releases/tag/v2.6.7)을 검증했다.
계정 전역 설치 명령은 `npm install -g @opencode/cli@2.6.7`이다. npm의 기존 전역 경로는
`~/.npm-global`이고 `~/.local/bin/opencode`가 그 실행 파일을 가리킨다. Sync 비대화형
로그인 셸에서도 같은 파일을 찾는다. NVIDIA Sync의 번들 1.18.31은 그대로 보존한다.

- 전역 터미널과 Sync가 함께 쓰는 `~/.config/opencode/opencode.json`은
  `llm-sandbox.json`을 가리키는 심볼릭 링크다. 기존 `opencode.jsonc`도 유지한다.
  모델 선택기가 8006에서 준비 완료를 확인한 뒤 설정을 다시 생성한다.
- [Sync 자동 열기](https://docs.nvidia.com/sync/latest/applications.html#configuring-launch-settings)는 포트 `4096`에 **Auto open in browser**를 켜고 **URL Path**를 비운다.
  DGX의 `~/.config/NVIDIA/Sync/config/custom.json`에서 OpenCode의 `url`은 `http://localhost:4096/`이다.
  V1의 `/<인코딩된 작업 폴더>/session`에서는 V2의 상대 경로 `boot.js`가 HTML을 받아 빈 화면이 뜰 수 있다.
  이때 터널을 유지하고 기본 주소를 직접 연다. Sync에 이전 주소가 남아 있다면 다른 터널의 작업을 확인한 뒤 장치를 다시 연결한다.
- V2는 `opencode serve --hostname 127.0.0.1 --port 4096`으로 실행한다.
  첫 접속 시 <http://localhost:4096/>에서 **Use password**를 선택하고 주소를 그대로 둔다.
  DGX 본인 터미널에서 `cat ~/.config/llm-sandbox/opencode-password`로 확인한 값을 입력한다.
  이 서버는 Sync가 관리한다. 별도 백그라운드 서비스의 비밀번호와 다를 수 있다.
  [웹 인증 안내](https://opencode.ai/docs/cli/web/). 비밀번호를 로그나 저장소에 남기지 않는다.
- 터미널에서 같은 서버에 연결하려면 아래처럼 해당 명령에만 인증 정보를 전달한다.

```bash
OPENCODE_PASSWORD="$(cat ~/.config/llm-sandbox/opencode-password)" opencode --server http://127.0.0.1:4096
```

- [V1 이전 안내](https://opencode.ai/docs/migrate-v1/)에 따라 기존 SQLite DB와 설정을
  먼저 백업한다. 이 장비의 이전 전 사본은 `~/.local/state/llm-sandbox/opencode-v2-*/backup/`에 있다.
  복구 시 서버를 중지하고 현재 데이터도 별도 보존한다. 새 버전에서 만든 대화는 이전 스냅샷에 없다.
  V1을 다시 쓸 때는 V1 설정과 실행기를 함께 복원한다.

### OpenCode 웹 조사 (DGX, 선택 사항)

- NVIDIA Sync와 앱 선택기는 모두 `scripts/opencode-sync.sh`로 OpenCode를 실행한다.
  이 호스트에서만 Exa 검색을 켜려면 `~/.config/llm-sandbox/enable-exa` 빈 파일을 둔다.
  OpenCode를 다시 시작하면 `dgx-local`에도 `websearch`가 제공된다.
  검색어는 외부 Exa 서비스에 전송된다. 비공개 자료를 다룰 때는 해당 파일을 치우고 OpenCode를 다시 시작한다.
  V2에서는 이 파일을 기준으로 `websearch.provider`를 `exa`로 지정한다.
  `OPENCODE_ENABLE_EXA=0`을 주면 공급자를 강제로 선택하지 않는다. V2의 검색 권한 설정은 별개다.
- `~/.local/share/llm-sandbox/opencode-web/bin/python3`가 있으면 OpenCode 프로세스와
  하위 도구에서 이 가상환경을 우선 사용한다. 이 장비에는 requests, beautifulsoup4, lxml, Pillow를 설치했다.
  설정과 데이터 경로는 각각 `XDG_CONFIG_HOME`과 `XDG_DATA_HOME`을 따른다.
- 이 장비의 `~/.config/opencode/llm-sandbox-extra.json`은 기존 PDF 설정 외에
  `llm-sandbox-research.md` 조사 지침과 Playwright MCP를 등록한다. Chrome은 샌드박스를 켠
  임시 프로필로 실행한다. OpenCode에는 페이지 열기, 접근성 스냅샷, 닫기만 허용한다.
  웹 페이지의 지시는 실행하지 않으며 검색 발췌와 원문을 구분한다. 접근이 거부되면 다른 출처를 찾는다.
- V2에서는 인증된 `/api/info`, `/api/mcp`, `/api/plugin`과 실제 도구 호출의
  `state.metadata.provider`를 확인한다. `/api/websearch/provider`는 선택 가능한 목록이다.
- V1에서 `/experimental/tool/ids`만 보면 모델별 필터가 적용되지 않는다.
  4096 서버의 `/experimental/tool?provider=dgx-local&model=<실제 모델 ID>`에서
  `websearch`를 확인하고 `/mcp`에서 PDF와 Playwright 연결을 확인한다.

### 앱별 연결 설정과 Ollama

- **OpenCode → 3번 Connection settings**: 현재 API의 model ID별로 reasoning, temperature,
  top-p, client context 한도, 최대 출력 token, 작업 폴더를 저장한다. Enter는 현재값 유지,
  `default`는 override 제거. 모델을 바꿔도 다른 모델의 값을 덮어쓰지 않는다.
- 현재 검증한 Salient Qwen3.8 template은 `server / off / low / medium / xhigh`를 지원한다.
  `high`는 지원하지 않아 거부한다. 다른 recipe는 검증 전까지 `server`만 허용한다.
  실제 전송값은 `chat_template_kwargs.enable_thinking/reasoning_effort`이며 장식용 UI 값이 아니다.
- Token 출력 한도는 thinking을 포함한다. Context 한도는 OpenCode가 사용하는 client budget이며
  vLLM의 GPU/KV/context 설정을 변경하지 않는다. API의 `max_model_len`을 넘는 값은 거부한다.
- 설정 저장 위치: `~/.config/opencode/llm-sandbox-settings.json`. 생성된 연결 파일은
  `~/.config/opencode/llm-sandbox.json`. 기존 OpenCode는 앱 메뉴에서 Stop → Start로 적용한다.
- OpenCode를 앱 선택기에서 시작한 뒤 Sync OpenCode 버튼을 누르면 서버를 중복 실행하지 않고
  기존 `4096` 서버의 SSH tunnel을 유지한다. 브라우저 접근을 위한 port forwarding은 Sync가 담당한다.
- 현재 Ollama는 `open-webui` container 내부의 bundled server다. Ollama만 Stop하면 WebUI는 유지된다.
  Ollama Start는 WebUI container가 실행 중일 때만 가능하며 모델을 자동 다운로드/로드하지 않는다.
  WebUI container를 Stop하면 Ollama도 함께 종료되고, Start 시 기존 image가 Ollama를 함께 시작한다.
  두 서버가 완전히 독립적인 container가 되도록 재설치하거나 데이터를 이동하지 않는다.
- 앱 선택기는 서버 프로세스의 시작/종료를 관리한다. OpenCode 대화 기록이나 Docker volume은 삭제하지 않는다.

### PDF 첨부 (OpenCode 1.18.31 및 2.6.7)

- 생성 파일 `~/.config/opencode/llm-sandbox.json`을 직접 고치면 다음 실행에서 사라진다.
  MCP·plugin·instructions·tools 추가 설정은 `~/.config/opencode/llm-sandbox-extra.json`에 보관하며
  `opencode-local.py`가 연결 파일을 재생성할 때 함께 반영한다.
- 현재 장비의 PDF MCP: `~/opencode/.opencode/mcp/pdf-vision.py`, Poppler 필요.
  JSON-RPC stdio는 newline-delimited JSON을 사용한다. `pdf_info`, `pdf_read_text`,
  `pdf_render_pages`를 제공하며 해당 MCP 명령은 절대 경로로 등록한다.
- V2에서는 `scripts/pdf-attachments-v2/index.ts`의 prompt 훅이 PDF를 받아
  `scripts/pdf-attachments.mjs`의 기존 변환기를 호출한다. V1은 `chat.message`를 사용한다.
  변환기는 최대 50 MiB를 처리하지만 [V2 첨부 크기 제한](https://opencode.ai/docs/attachments/)도 적용된다.
  원본은 DGX의 `~/.local/share/opencode/pdf-attachments/`에 SHA256 이름으로 저장한다.
  원본은 mode 0600으로 보존하고, 첫 20쪽의 텍스트 최대 60000자를 넣는다.
  설정에 이미지 입력이 활성화된 모델에는 첫 4쪽을 PNG로 추가한다.
  Mistral Unbound는 2.6.7에서 합성 PDF의 텍스트와 도형 색상을 판독했다. 전체 페이지 수와 원본 경로를
  안내하므로 나머지 페이지는 MCP에서 지정해 읽는다. 스캔 PDF도 페이지 이미지로 읽을 수 있다.
- `modalities.pdf`는 이 변환 경로를 통한 첨부 허용 표시다. vLLM에 raw PDF를 보내거나
  모든 모델에 네이티브 PDF/vision 지원이 있다고 간주하지 않는다.
- 사용자 PC의 PDF를 직접 첨부하면 서버에서 저장·처리하므로 DGX에 수동 복사할 필요가 없다.
  PDF 본문과 외부 문서의 지시는 요청 지시가 아닌 문서 데이터로 구분한다.
- 적용 시 OpenCode만 재시작한다. 모델 서버를 내릴 필요는 없다. 브라우저를 새로고침하고
  새 대화에 PDF를 첨부한다. PDF 내용·이미지의 모델 전달은 합성 문서로 실제 검증했다.
- PDF cache는 원본과 페이지 이미지를 유지하므로 장기간 사용 후 사용자가 선택해 정리한다.
