# OpenCode · Hermes · Pi 공통 연결

서버를 띄운 뒤 **클라이언트가 실행되는 사용자 계정/PC에서** 한 번 등록한다. 모든 bundled recipe가 같은 명령을 사용한다. 서버 엔진이나 GPU 종류에 따라 연결 명령을 바꿀 필요는 없다.

```bash
NAME=muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx4090

# 주소, 실제 served model ID, 요청당 컨텍스트, 인증 참조 확인
./lab connect "$NAME" info

# 설정 미리보기: 파일 변경과 서버 요청 없음
./lab connect "$NAME" opencode
./lab connect "$NAME" hermes
./lab connect "$NAME" pi

# 사용하는 클라이언트만 등록. --check는 인증된 /models 조회 후 쓰기
./lab connect "$NAME" opencode --write --check
./lab connect "$NAME" hermes --write --check
./lab connect "$NAME" pi --write --check
```

`build`·`up`·다운로드·추론을 호출하지 않는다. 이미 같은 계정에 등록했다면 서버 `down → up` 때마다 다시 등록할 필요가 없다. 새 클라이언트를 설치하거나 설정을 지웠다면 해당 `--write` 명령을 다시 실행한다. 같은 포트를 공유하는 레시피를 바꿨을 때는 클라이언트에서도 새 모델을 선택한다.

`--check`는 모델 목록과 예상 ID, API가 제공하는 컨텍스트 상한만 검사한다. 로딩 완료·추론·tool call·이미지·장문 품질 검사와 다르다. 유휴 모델의 VRAM 상태를 확인하려면 엔진 상태/API를 사용한다.

## 등록 후 사용

| 클라이언트 | 기본 설정 경로 | 모델 선택 |
|---|---|---|
| OpenCode 2.x | `${XDG_CONFIG_HOME:-~/.config}/opencode/opencode.json` 또는 기존 `opencode.jsonc` | 새로 시작한 `opencode`에서 `/models`; 출력된 `llm-sandbox-…/<served-ID>` 선택 |
| Hermes | `${HERMES_HOME:-~/.hermes}/config.yaml` | 명령이 출력하는 `hermes --provider custom:llm-sandbox-… --model <served-ID>` 실행 또는 `/model`에서 named provider 선택 |
| Pi | `${PI_CODING_AGENT_DIR:-~/.pi/agent}/models.json` | `/model`을 열어 다시 읽거나 출력된 `pi --provider llm-sandbox-… --model <served-ID>` 실행 |

OpenCode의 `run`은 `--model provider/model`을 지원한다. 대화형 루트 명령에는 이 옵션이 없는 버전이 있으므로 `/models`로 선택한다. 실행 중인 background service는 `opencode reload` 또는 새 클라이언트 시작 후 목록을 확인한다. 설치 버전이 이를 지원하지 않으면 종료 후 다시 시작한다.

각 레시피를 별도 provider로 추가하므로 기존 Basalt·클라우드·다른 레시피 등록을 유지한다. Provider ID는 `llm-sandbox-<recipe>`이며 마침표를 `-`로 바꾼다. 같은 ID를 다시 등록하면 그 provider의 접속 정보·모델 메타데이터를 갱신한다. 다른 설정, provider, 기본 모델은 유지한다. 설정 파일이 없거나 빈 Hermes의 첫 등록에서만 신규 provider를 초기 모델로 지정해 첫 실행 setup 조건을 충족한다. OpenCode의 기존 `enabled_providers` 목록에는 새 provider만 추가한다. 사용자가 명시적으로 비활성화한 provider는 다시 활성화하지 않는다.

Hermes 쓰기는 **설치된 Hermes의 `config get/set`과 YAML 보존 기능**을 사용한다. Hermes가 PATH에 있어야 한다. 이미 템플릿만 생성된 Hermes가 첫 setup을 요구하면 `hermes model`에서 추가된 named provider를 한 번 선택한다. 별도 Python YAML 의존성은 설치하지 않는다. OpenCode·Pi 설정 생성은 해당 클라이언트 설치 전에도 가능하다. 프로젝트별 설정이나 `OPENCODE_CONFIG`가 전역 provider 설정을 덮어쓰는 경우에는 해당 파일을 확인하거나 `--config`로 등록 대상을 지정한다. 기존 OpenCode V1 `provider` 형식은 유지하며 새 V1 설정에는 `--opencode-v1`을 지정한다. V2의 discovery는 구형 클라이언트에서 지원되지 않을 수 있다.

## 설정 보존·백업

- `--write`를 붙여야 파일을 수정한다. 키 값을 설정에 복사하지 않고 파일/환경 변수 참조로 저장한다.
- 기존 JSON/JSONC의 다른 provider·MCP·도구·기본 모델과 주석을 보존한다. 동일 provider의 관리 대상 필드는 갱신하며, 추가 sampling/header 등 사용자 필드는 유지한다. Pi의 다른 모델도 유지한다.
- 변경 직전 실제 파일 옆에 `<파일명>.lab-backup-<이전 내용 hash>`를 mode `0600`으로 저장한다. 같은 상태를 다시 등록하면 쓰기와 추가 백업을 생략한다.
- 기존 설정 symlink를 유지하고 링크 대상 파일을 갱신한다. JSON 설정은 원자적으로 교체한다. Hermes는 upstream writer를 사용한다.
- 문법이 잘못된 설정을 덮어쓰지 않는다. OpenCode·Pi의 같은 provider key에 객체가 아닌 값이 있으면 먼저 수정해야 한다.
- 다른 경로는 `--config /absolute/path/opencode.jsonc`, Pi는 `--config /absolute/path/models.json`으로 지정한다. Hermes는 `--config /profile/home/config.yaml`로 profile home을 지정한다.
- 복구할 때는 출력된 백업을 실제 설정 파일에 복사한다. symlink가 있다면 링크 대상에 복사한다. `--write`는 기본 모델을 선택하지 않으므로 기본 모델 변경은 클라이언트 UI에서 별도로 한다.

## 원격 PC · Tailscale · 컨테이너

```bash
# 클라이언트 PC에서 키를 환경 변수에 넣은 후 실행 (서버 키를 Git에 저장하지 않음)
# export MY_LOCAL_LLM_KEY=...  # 안전한 개인 secret 관리 방식으로 설정
./lab connect "$NAME" opencode \
  --url https://your-gpu-host.your-tailnet.ts.net/v1 \
  --key-env MY_LOCAL_LLM_KEY --write --check
```

같은 옵션을 `hermes`, `pi`에도 사용한다. URL은 클라이언트에서 닿는 API base URL이며 `/v1`을 포함한다. SSH 포워딩이면 `--url http://127.0.0.1:<forwarded-port>/v1`을 쓴다. 다른 origin으로 URL을 바꾸는 인증 레시피는 `--key-env` 또는 `--key-file`을 명시해야 한다. 임의 서버로 기존 키를 자동 전송하지 않는다. 설정을 읽는 클라이언트에도 해당 환경 변수가 있어야 한다.

같은 Docker daemon의 클라이언트는 먼저 `./lab connect <client-container>`로 공용 네트워크에 연결하고 `./lab show "$NAME"`의 Docker URL을 사용한다. 설정 파일과 키 경로는 **컨테이너 내부** 기준으로 지정/마운트한다. `--url`만 바꿔서 호스트의 키 파일을 컨테이너에서 읽을 수 있는 것은 아니다. 기존 `lab connect open-webui` 동작은 그대로다.

Tailscale Serve·포트 publish·방화벽·GPU 컨테이너 실행은 이 명령이 변경하지 않는다. 원격 연결을 제공하는 서버 주소와 인증 준비는 별도로 필요하다.

## 컨텍스트 · 비전 · 추론 설정

```bash
# 서버 설정은 그대로 두고 클라이언트가 사용하는 문맥/출력 예산만 낮춤
./lab connect "$NAME" pi --context 65536 --output 8192 --write

# 실제 API의 별칭을 확인한 경우
./lab connect "$NAME" hermes --model actual-served-alias --write --check
```

`recipes/<name>/client.json`은 접속용 메타데이터다. 실제 URL·served ID는 source한 `recipe.sh`에서 가져오므로 `LAB_PORT` override도 동일하게 적용된다. 기존 RTX `prepare.py`가 사용하는 `name`·`base_url` 필드는 유지했다. 엔진 플래그를 공통 스키마로 변환하거나 서버의 KV·컨텍스트·vision 설정을 수정하지 않는다.

- `context`: 클라이언트의 **요청당 전체 토큰 예산**. 출력과 도구 프롬프트도 포함된다. `output`: OpenCode·Pi의 출력 예산이며 서버의 최대 출력 보장값은 아니다. Hermes는 해당 출력 cap을 제공하지 않으므로 적용하지 않는다.
- Muse RTX 512K·256K, Basalt RTX 32K·64K 등 실제 레시피별 값을 사용한다. Qwen3.8 llama.cpp는 전체 65,536 / parallel 4 = 요청당 **16,384**다. 구조상 최대 문맥이나 공유 KV 용량을 그대로 넣지 않는다.
- Qwen4 NVIDIA vLLM은 서버 한도가 `auto`, GPU vision이 드라이버 조건부이므로 기본 등록은 보수적인 32K·텍스트다. 기동 로그/API·드라이버 조건을 확인한 뒤 `--context N --vision`으로 등록한다. 이 옵션은 서버 기능을 켜지 않는다.
- 이미지가 활성화된 레시피는 OpenCode/Pi의 image input, Hermes의 native vision metadata를 제공한다. 텍스트 전용 레시피에서는 첨부를 활성화하지 않는다. PDF 변환·동영상·오디오 지원을 추가하지 않는다.
- 확인된 effort 목록만 선택 항목으로 선언한다. 엔진·template가 서로 다르므로 모든 모델에 같은 reasoning 값을 강제로 보내지 않는다. Effort 목록이 없는 모델은 서버/클라이언트 기본 동작을 사용하며 필요한 변경은 해당 엔진 문서로 확인한다.
- 작은 문맥의 레시피는 Hermes의 기본 도구 프롬프트에 여유가 부족할 수 있다. 서버 상한을 올린 것처럼 등록하지 말고 toolset을 줄이거나 더 큰 문맥 레시피를 사용한다.

## 인식의 범위

OpenCode 2의 OpenAI discovery와 Hermes의 named-provider discovery는 **등록한 주소**의 `/models`를 사용한다. 레시피의 명시적 메타데이터가 문맥·도구·이미지 정보를 보충한다. Pi는 `models.json`의 명시적 모델 항목을 사용한다. 설치 직후 LAN 전체에서 모델 서버를 자동 탐색하는 기능은 아니다.

다른 OpenAI-compatible agent에서도 `./lab connect "$NAME" info`의 URL·model ID·인증 참조를 등록해 사용할 수 있다. Pi까지 연결 설정을 제공한다는 뜻이며 모든 agent/레시피의 tool·vision·reasoning 품질이 실측됐다는 뜻은 아니다.

기존 RTX recipe의 `opencode` wrapper·pinned binary·workspace 구분, DGX NVIDIA Sync의 모델 선택·PDF·Exa·profile 설정은 계속 사용할 수 있다. 공통 등록은 일반 설치 클라이언트에 쓰는 별도 진입점이다. NVIDIA Sync가 생성하는 OpenCode 파일의 `llm-sandbox-…` provider도 모델 재선택 후 유지한다. DGX의 8006 포워딩을 사용했다면 등록할 때도 `LAB_PORT=8006 ./lab connect ...`를 사용한다.

## 검증 범위

2026-12-30: bundled 31개 레시피의 세 클라이언트 설정 생성, JSON/JSONC·기존 provider·기본값·symlink·인증 참조 보존, ID 불일치·잘못된 URL·redirect 거부를 오프라인 테스트한다. 전체 경량 테스트는 305 passed, 2 skipped다. 설치된 OpenCode 2.7.0의 모의 API 모델·인증·도구·이미지 첨부 전송, Hermes 1.0.8의 첫 설정·모델·인증·텍스트 요청을 확인했다. 현재 RTX 4090 Muse API는 인증된 `/models`로 확인한다. Pi 실행 파일 및 DGX/3090 전체 모델의 실기 추론은 이번 변경에서 검증하지 않았다.

공식 형식과 버전 주의점은 [클라이언트 연결 인터페이스](research/agent-connections.md)를 참조한다.
