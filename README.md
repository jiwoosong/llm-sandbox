# Local LLM Recipe Sandbox

- 목적: Local LLM serving 설정의 보관·실행·평가·비교
- 관리 단위: `recipes/<name>`
- 공통 명령: root `lab` CLI
- Recipe 내부: Docker, SparkRun, source build, shell command 그대로 사용

## DGX Spark 한 대에서 시작하기

[2026-12-27 선택 가이드와 실행 명령](docs/dgx-spark/single-spark-2026-12-27.md) · [공개 설정 187개와 출처](docs/dgx-spark/recipe-catalog-2026-12-27.csv)

- 한 명이 코딩할 때는 `qwen4-35b-a3b-basalt-lab`, 긴 문서·이미지에는 `muse-glimmer15-30b-vllm-diffbot`, 동시 요청에는 `mistral5-nano-95b-a7b-vllm-djordje`부터 비교한다.
- 새 구성 8개는 외부 측정과 배포 사양을 기준으로 선정했다. 로컬 GPU 검증은 아직 진행하지 않았다. 한 번에 한 모델만 올리고 각 `CONFIG.md`에서 필요한 용량과 인증 조건을 확인한다.
- NVIDIA Sync에서 포트 8006을 전달하는 경우 `export LAB_PORT=8006`을 적용한다. 같은 Docker 데몬의 클라이언트는 `./lab connect open-webui`로 연결하고 `./lab show <recipe>`의 Docker URL을 쓴다.

## 처음 설치

### Host 환경

| 용도 | 필요 항목 |
|---|---|
| `lab`, report | Linux/GNU userland, Bash 5+, `curl`, Git, `sha256sum`, Python 3.12+ |
| Docker recipe | Docker daemon과 recipe가 요구하는 accelerator container runtime |
| SparkRun recipe | `sparkrun`; cluster 사용 시 SSH/network setup |
| Shell/source recipe | 해당 upstream compiler와 library |

- DGX Spark Docker recipe: `linux/arm64` image와 NVIDIA `--gpus all` 사용
- RTX 3090/4090 recipe: `linux/amd64`, GPU 한 대를 지정. [RTX 설치·OpenCode·Tailscale 안내](docs/rtx.md)
- Muse Glimmer 1.5: RTX 3090/4090 native CUDA + INT4/DFlash2 + 이미지 입력. [빌드·실행 안내](docs/muse-glimmer-rtx.md) · [Abliterated LoRA 변형](docs/muse-glimmer-rtx.md#abliterated-lora)
- [RTX 3090 비교용 레시피 — glimmer-turbo 256K Q8 · Strata CHiPS · 기존 512K](docs/muse-3090-comparison.md)
- 다른 platform/runtime: 해당 환경에 맞는 recipe 추가 또는 수정
- Docker 실행: 현재 사용자 권한 사용; `sudo ./lab` 사용 시 cache 경로와 파일 소유자 변경 가능
- Serving engine와 CUDA/Python library: Docker image 내부에 포함

### Python CLI

- 관리 방식: [`uv tool install`](https://docs.astral.sh/uv/guides/tools/)
- 선택 이유: `lab`이 PATH의 `tool-eval-bench`, `sparkrun` executable 직접 호출
- Project venv, Conda, global `pip install`: 사용하지 않음
- `uvx`: pytest와 cache 관리 같은 일회성 도구에만 사용

```bash
# uv가 없을 때
curl -LsSf https://astral.sh/uv/install.sh | sh
```

- Installer 완료 후: 새 shell을 열고 `uv --version` 확인

```bash
# Benchmark에 필요: 현재 검증된 revision
uv tool install --python 3.12 \
  'tool-eval-bench @ git+https://github.com/SeraphimSerapis/tool-eval-bench.git@573a3ec70ef68fbe9a01e25fa68859931914a579'

# Speed profile에 필요
uv tool install --python 3.12 'llama-benchy==0.4.0'

# SparkRun recipe를 사용할 때만
uv tool install --python 3.12 'sparkrun==0.3.4'

uv tool update-shell
```

- `update-shell`이 PATH 변경을 안내하면 새 shell에서 계속 진행
- 검증 버전: `tool-eval-bench 2.5.1.dev29+g573a3ec70`, `llama-benchy 0.4.0`, `sparkrun 0.3.4`
- `llama-benchy`: `speed-interactive`, `speed-document`에서 사용
- SparkRun cluster 설정: `sparkrun setup wizard`

### 환경 변수

- Token 또는 cache 경로 override가 있을 때만 설정

```bash
cp .env.example .env
# .env 편집 후 현재 shell에 export
set -a; source .env; set +a
```

| 변수 | 용도 |
|---|---|
| `HF_TOKEN` | gated/private model 접근 |
| `HF_HOME` | Hugging Face cache 위치; absolute writable path 권장 |
| `TOOL_EVAL_API_KEY` | 인증된 serving endpoint |

- `.env`: Git ignore 대상, `lab` 자동 load 없음
- 새 shell: 필요한 경우 다시 `source .env`

### Lightweight 확인

```bash
bash --version
python3 --version
docker info                         # Docker recipe 사용 시
nvidia-smi                          # 현재 bundled recipe 사용 시
tool-eval-bench --version
sparkrun --version                  # SparkRun recipe 사용 시

./lab list
bash -n ./lab
uvx --from 'pytest==8.4.2' pytest -q
```

- 초기 확인 범위: image build, model download, accelerator workload 제외

## Quick start

### 1. Recipe 선택

```bash
./lab list
NAME="your-recipe"

./lab show "$NAME"
```

- `list`는 상태·엔진·이름, `list --source`는 이름·출처·상태를 표시한다. `status`는 실행 중인 모델만, `status --all`은 모두 표시한다.
- `show`: recipe 원본 URL, runtime image, model/revision, Host/Docker endpoint, hash 확인

- 단일 DGX Spark 추천·설정·교체 순서: [최신 recipe 비교](docs/dgx-spark/index.md)
- Flash Next Salient: `qwen38-flash-next-125b-a6b-vllm-salient`; 첫 실행에 별도 NVIDIA weight 약 135GB 필요
- 11/12 추가: Blazux MTP-fast, Qwen 27B Chisel, GLM 320B EXL3, Nemotron Bolt TensorFold. [선정 근거와 포트·검증 상태](docs/dgx-spark/single-spark-2026-11-12.md)를 확인하고 한 모델씩 실행

### 2. Build와 실행

```bash
./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"

# Docker starter처럼 container 이름이 recipe 이름과 같을 때
docker logs -f "$NAME"
```

- `build`: recipe의 `build()` 호출; build가 필요 없는 recipe는 no-op
- `up`: recipe의 `up()` 호출; build나 readiness 대기 미포함
- `status`: custom `status()` 또는 OpenAI-compatible `/models` 확인
- 모델 loading 중: `status` 실패 가능; log 확인 후 재실행
- `docker logs`의 `Ctrl-C`: log follow만 종료, container는 계속 실행

### OpenCode · Hermes · Pi 연결

서버가 실행 중이면 일반 설치한 클라이언트에 한 번 등록한다. 31개 레시피 모두 같은 명령을 사용한다.

```bash
./lab connect "$NAME" info                         # 주소·실제 모델 ID·문맥·인증 참조
./lab connect "$NAME" opencode                     # 미리보기
./lab connect "$NAME" opencode --write --check     # 모델 목록 확인 후 기존 설정에 병합
./lab connect "$NAME" hermes --write --check
./lab connect "$NAME" pi --write --check
```

등록 후 OpenCode/Pi의 `/models`·`/model` 또는 출력된 Hermes 실행 명령으로 선택한다. 기존 기본 모델·다른 provider와 recipe wrapper를 유지한다. 재설치 후에는 등록 명령만 다시 실행한다. [설정 보존·Tailscale·원격 주소·사용법](docs/agent-connections.md).

### API와 Open WebUI

| 사용하는 위치 | 주소 |
|---|---|
| 같은 host의 terminal·API client | `./lab up`의 `Host API` |
| Open WebUI 같은 Docker client | `./lab up`의 `Docker API` |
| 다른 PC의 VS Code·browser | Host/Open WebUI/report port를 forward |

```bash
# Open WebUI처럼 이미 실행 중인 Docker client를 한 번 연결
./lab connect open-webui

# Open WebUI에 등록할 Docker URL과 served model 확인
./lab show "$NAME"
```

- Open WebUI: `Admin Settings → Connections → OpenAI API 연결 관리`의 `+`에서 `Docker URL` 등록·활성화·저장
- API key가 없는 local endpoint: 비워 두거나 UI가 요구하면 `EMPTY`
- 저장 후 model 목록 새로고침
- Bundled Docker recipe에는 `host.docker.internal:<Host API port>`를 사용하지 않음. Host port가 loopback에만 열려 있기 때문
- Open WebUI container가 update/reinstall로 재생성되면 `./lab connect open-webui` 재실행
- 실패하던 이전 connection은 disable 또는 삭제

### Report 열기

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory results
```

- Report: `http://127.0.0.1:8765/report.html`
- Local workstation·Remote SSH·Open WebUI 전체 절차: [API, Open WebUI, report](docs/access.md)

### 3. Benchmark와 report

```bash
./lab bench "$NAME"                         # privacy routing 기본 검사
./lab bench "$NAME" --profile tool-agent   # 전체 tool + Hard Mode
./lab bench "$NAME" --profile instruction  # instruction following 표본
./lab bench "$NAME" --profile reasoning    # reasoning 표본
./lab bench "$NAME" --profile speed-interactive
./lab bench "$NAME" --profile speed-document
./lab report
```

```bash
for PROFILE in \
  privacy-routing \
  tool-agent \
  instruction \
  reasoning \
  speed-interactive \
  speed-document
do
  ./lab bench "$NAME" --profile "$PROFILE" || break
done

./lab report
```

- 기본 검사: synthetic private/public routing 12문항
- `--hard`: `--profile tool-agent`의 짧은 별칭
- Profile: `bench/profiles/<name>.args`; 한 번에 한 suite만 실행
- 모든 실행: 6시간 제한; 느린 모델을 고려한 overnight-size 표본
- Lifecycle 자동 실행 없음: 필요한 `build`, `up`, `down`은 직접 실행
- `report`: Overview, Capabilities, Speed, Runs 정적 HTML과 CSV 재생성
- Report 생성: Python standard library만 사용; serving endpoint나 benchmark DB 불필요

### 4. 종료와 재시작

```bash
# 종료
./lab down "$NAME"

# 실행 설정 변경 후 재시작 (별도 예시)
./lab down "$NAME"
./lab up "$NAME"

# Rebuild 후 재시작 (별도 예시)
./lab down "$NAME"
./lab build "$NAME"
./lab up "$NAME"
```

- `down`: recipe의 `down()` 호출
- Bundled Docker starter: container 중지 후 삭제
- SparkRun/source recipe: recipe에 작성된 upstream 종료 절차 사용
- Image와 model cache: recipe별 image·mount 설정에 따라 유지 또는 별도 삭제
- Storage 확인과 정리: 아래 section 참고

## Storage와 cache 정리

### `down` 이후 상태

| 대상 | 상태 |
|---|---|
| RAM/VRAM의 KV·prefix·runtime cache | 해제 |
| Bundled Docker container와 writable layer/log | 삭제 |
| vLLM/SGLang Hugging Face weight cache | 유지 |
| llama.cpp named volume의 GGUF | 유지 |
| Docker recipe/upstream image와 build cache | 유지 |
| `results/raw/` benchmark history | 유지 |

### 사용량 확인

```bash
docker system df -v
docker image ls --filter 'reference=lab/*'
docker volume ls
docker buildx du

HF_CACHE_DIR="${HF_HOME:-$HOME/.cache/huggingface}"
du -sh -- "$HF_CACHE_DIR" results/raw 2>/dev/null
```

### Hugging Face weight 삭제

- 기본 위치: `~/.cache/huggingface/hub`. 다른 경로는 `HF_CACHE_DIR` 수정
- 삭제 전: 해당 model을 쓰는 모든 recipe 종료 (`./lab down <recipe>`)

```bash
HF_CACHE_DIR="${HF_HUB_CACHE:-${HF_HOME:-$HOME/.cache/huggingface}/hub}"
uvx --from huggingface_hub hf cache ls --cache-dir "$HF_CACHE_DIR"

# 목록에서 삭제할 model 선택 (recipe 이름이 아닌 Hugging Face ID)
MODEL_ID="ORG/MODEL"
uvx --from huggingface_hub hf cache rm "model/$MODEL_ID" --cache-dir "$HF_CACHE_DIR" --dry-run
uvx --from huggingface_hub hf cache rm "model/$MODEL_ID" --cache-dir "$HF_CACHE_DIR"
```

- 삭제 후 재사용: weight 재다운로드 필요. Image·별도 PLE·hybrid volume은 유지
- Runtime cache volume도 `down` 후 유지. 실제 이름은 `recipe.sh`에서 확인하고 아래 절차로 선택 정리
- 공유 원본 주의: Blazux hybrid는 RadixArk 원본 cache도 필요. `dry-run`은 다른 recipe의 의존성까지 검사하지 않음
- 전체 cache 삭제·일괄 `hf cache prune` 지양: recipe가 사용하는 고정 revision도 삭제될 수 있음

#### `Permission denied`가 나올 때

- Docker가 만든 `root` 소유 파일일 수 있음. `Saved` 문구가 출력되어도 삭제 성공으로 간주하지 않음
- 위에서 선택한 **model 폴더만** 소유권 변경 후 재시도. `sudo uvx`나 전체 cache 권한 변경 불필요

```bash
MODEL_DIR="$HF_CACHE_DIR/models--${MODEL_ID//\//--}"
ls -ld -- "$MODEL_DIR"                  # 소유자·대상 확인
sudo chown -hR "$(id -u):$(id -g)" -- "$MODEL_DIR"
uvx --from huggingface_hub hf cache rm "model/$MODEL_ID" --cache-dir "$HF_CACHE_DIR"

du -sh -- "$MODEL_DIR"                  # 'No such file or directory'면 삭제 완료
```

### Docker named volume 삭제

- 대상: llama.cpp recipe 등 named volume에 weight를 저장하는 구성
- Volume 이름: target `recipe.sh`의 `docker run -v`에서 확인
- Bundled llama.cpp volume: target `recipe.sh`의 `CACHE_VOLUME` 확인

```bash
./lab down "$NAME"

VOLUME="exact-volume-name"
docker ps -a --filter "volume=$VOLUME"
docker volume inspect "$VOLUME"
docker volume rm "$VOLUME"
```

- `docker ps` 결과에 사용하는 container가 있으면 삭제 중단

### Docker image와 build cache 삭제

```bash
./lab down "$NAME"

# IMAGE="lab/$NAME" convention을 사용하는 recipe
docker image rm "lab/$NAME"

# 모든 Docker project가 공유하는 오래된 build cache
docker builder prune --filter 'until=168h'
```

- Recipe image 삭제 후에도 공유 upstream layer 유지 가능
- Build cache prune: repository 단위가 아닌 Docker daemon 전체 범위
- `docker system prune -a --volumes`, blanket `docker volume prune`: 사용하지 않음

### Benchmark 결과

- `results/raw/`: cache가 아닌 `tool-eval-bench` native history
- `results/index.jsonl`: recipe hash와 native result 연결
- 실패하여 index에 기록되지 않은 directory: exact path 확인 후 선택 삭제
- 선택한 run directory 삭제 후 `./lab report` 재실행
- Native report가 없는 run: CSV와 HTML에서 자동 제외; catalog 행은 유지

## Recipe 추가

- 시작점: 가장 가까운 starter 복사
- 이름: `모델·규모-엔진-레시피출처[-변형]`; MoE는 total/active 규모 포함
- 예: `qwen38-flash-next-125b-a6b-vllm-salient`, `qwen38-27b-sglang-lab-dflash2`
- `community/<작성자>`: 외부 recipe 기반, `local/<참고대상>`: 이 저장소에서 조합한 설정
- `official/<upstream>`: upstream이 배포한 recipe에만 사용. 공식 weight·image 사용 여부와 구분
- UltraFast 등 빌드 이름: 해당 구성을 실제 채택한 경우에만 표시

```bash
cp -r templates/docker recipes/my-recipe
# 또는 templates/sparkrun, templates/shell
```

| 종류 | 수정할 파일 |
|---|---|
| Docker | `recipe.sh`, `Dockerfile` |
| SparkRun | `recipe.sh`, `sparkrun.yaml` |
| Shell/source | `recipe.sh`, `serve.sh` |

- 필수 contract: `NAME`, `MODEL`, `ENGINE`, `BASE_URL`, `build()`, `up()`, `down()`
- 권장 metadata: `SERVED_MODEL`, `SOURCE`; 원본 recipe/가이드는 `SOURCE_URL`
- Docker client 주소가 있으면 `CONTAINER_BASE_URL`
- Benchmark override: `BENCH_BACKEND`, `BENCH_TOKENIZER`

```bash
NAME=$(basename -- "$DIR")
MODEL="org/model"
ENGINE="engine-name"
BASE_URL="http://127.0.0.1:8000/v1"

SERVED_MODEL="served-name"   # 권장
SOURCE="local/your-source"    # 레시피 작성 주체
SOURCE_URL="https://upstream.example/guide"  # 참고한 recipe 또는 guide
CONTAINER_BASE_URL="http://$NAME:8000/v1"  # 선택
BENCH_TOKENIZER="org/model"  # MODEL이 단순 Hugging Face ID가 아닐 때만

build() { :; }
up()    { ...; }
down()  { ...; }
```

- `recipe.sh` source 시점: metadata와 함수 정의만 수행
- 실제 작업: lifecycle 함수 안에 작성
- Engine별 argument, image tag, build flag: recipe 내부에 보관
- Docker: upstream `docker build/run/rm` 또는 Docker Compose 사용
- Docker client URL 제공 시: serving container를 `llm-sandbox` network에 연결
- SparkRun: 기존 YAML과 `sparkrun run/stop` 사용
- Shell/source: upstream build와 실행 script 사용
- `status()`: 선택 사항
- `status()` 미정의 시: `${BASE_URL}/models`에서 `SERVED_MODEL` 확인

## Benchmark와 결과

- Profile: [bench/profiles/](bench/profiles/)의 한 줄당 한 argument인 `*.args`
- 역할 평가: `privacy-routing`, `tool-agent`, `instruction`, `reasoning`
- 성능 평가: `speed-interactive`, `speed-document`, `spec`
- 빠른 점검: `smoke`
- Synthetic privacy pack: [bench/packs/privacy-routing-synthetic/](bench/packs/privacy-routing-synthetic/)
- 실제 개인정보 sample: `bench/private/`에만 두고 commit하지 않음
- 실행 순서: endpoint 확인 → `tool-eval-bench` 실행 → provenance 기록
- 기록 항목: recipe 이름·content hash, engine, model, profile, Git commit, upstream run ID·result 경로

```text
results/raw/          tool-eval-bench native 결과
results/index.jsonl  recipe와 tool-eval run을 연결하는 catalog
results/comparison.csv  recipe hash별 역할·속도 비교 matrix
results/runs.csv     전체 run과 metric
results/throughput.csv  concurrency별 throughput sample
results/report.html  모델별 overview matrix
results/report-{capabilities,speed,runs}.html  상세 표·static SVG
```

- 한 행: 동일 recipe content hash의 한 configuration
- Capability score: profile별로 유지; 임의 종합점수 생성 없음
- Speed 대표값: 같은 hash/profile 반복 run의 중앙값
- 빈 칸: 해당 profile 미측정
- Raw run 폴더 삭제 후 `./lab report`: 비교표에서도 해당 run 제거
- Recipe 이름 변경 시: 이전 이름은 catalog의 `original_recipe`로 보존; 기존 hash·raw 결과는 유지
- Metric 정의와 해석: [Benchmark Data](docs/benchmark-data.md)

## 구조

```text
PROJECT.md
AGENTS.md
docs/index.md                        Project knowledge 진입점
docs/{architecture,benchmark-data}.md
docs/access.md                       Local·remote API, UI, report 접속
docs/open-webui.md                   Docker 연결과 Open WebUI 운영
docs/concepts/                       Quantization·MTP·serving memory 개념
docs/dgx-spark/                      날짜별 platform·ecosystem snapshot
docs/research/                       구현에 필요한 upstream/interface 조사
lab
recipes/<name>/recipe.sh
templates/{docker,sparkrun,shell}/
bench/profiles/*.args
bench/packs/
results/{raw,index.jsonl}
scripts/report.py
tests/
```
