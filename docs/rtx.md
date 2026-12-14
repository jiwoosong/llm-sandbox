---
type: Guide
title: RTX 3090 and 4090 Recipes
description: DGX Spark의 recipe lifecycle을 유지하면서 단일 Ampere/Ada GPU로 실행 범위를 확장.
tags: [rtx, ampere, ada, docker, opencode, tailscale]
timestamp: 2026-12-14
---

# RTX 3090·4090에서 실행

`lab`의 discovery, lifecycle, recipe hash, benchmark와 report는 동일하게 사용한다. 기존 DGX Spark recipe의 ARM64 image·GPU 설정은 유지한다. RTX recipe는 Linux **amd64**와 지정한 **GPU 한 대**를 사용한다.

| Hardware | Recipe | Host inference / local admin |
|---|---|---|
| RTX 3090 (`sm_86`) | `qwen4-35b-a3b-basalt-ampere-nvfp4-rtx3090` | 18080 / 18081 |
| RTX 4090 (`sm_89`) | `qwen4-35b-a3b-basalt-ada-nvfp4-rtx4090` | 18090 / 18091 |

두 recipe는 동일한 Qwen4-35B-A3B NVFP4 pack(32.02GiB)을 공유한다. INT8 KV, 32K context, 동시 요청 1, VRAM 여유 2GiB, RAM 여유 8GiB, 300초 idle unload와 lazy load가 기본값이다. 5995WX에서 3090 한 대만 쓰는 경우에도 Ampere recipe를 선택한다. NUMA·CPU affinity를 임의로 고정하지 않는다. RAM 64GB 이상과 SSD 여유 60GB 이상을 권장하며, 실제 가용 RAM·GPU 점유량에 따라 성능과 가능한 context가 달라진다.

## 1. Host 준비: 최초 한 번

Ubuntu 24.04+ x86_64, Python 3.12+, 정상 동작하는 NVIDIA 드라이버 **580 이상**이 기준이다. 드라이버 설치·업그레이드는 GPU 작업이 없는 때 수행하고 재부팅한다. CUDA는 컨테이너에 포함되므로 host CUDA Toolkit이나 compiler는 필요 없다.

```bash
# 사용할 recipe 선택. 이하 명령은 repository root에서 일반 사용자로 실행.
NAME=qwen4-35b-a3b-basalt-ampere-nvfp4-rtx3090
# 4090이면:
# NAME=qwen4-35b-a3b-basalt-ada-nvfp4-rtx4090

nvidia-smi -L
bash "recipes/$NAME/setup-host.sh"
```

Host script는 Docker가 없으면 공식 Ubuntu 저장소에서 설치하고, NVIDIA Container Toolkit 1.20.2-1을 설정한다. 다른 컨테이너가 실행 중이면 Docker 재시작 전에 중단하고 안내한다. 다른 배포판은 [Docker](https://docs.docker.com/engine/install/)와 [NVIDIA Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)을 직접 구성한다. 드라이버가 없으면 먼저 `sudo ubuntu-drivers install`과 재부팅을 수행한다.

현재 사용자가 Docker에 접근하지 못하면 Docker 명령에만 sudo를 적용한다. **`sudo ./lab`을 실행하지 않는다.**

```bash
export BASALT_DOCKER_SUDO=1
export BASALT_GPU=0        # nvidia-smi에 표시되는 host GPU 번호. 한 대만 노출.
# export BASALT_DATA_DIR=/absolute/path/on/nvme/basalt  # 선택; 기본 ~/.cache/llm-sandbox/basalt
```

Host GPU 번호와 관계없이 컨테이너 안의 엔진은 보이는 한 대를 `gpu: "0"`으로 사용한다. `up`은 compute capability가 recipe와 다르면 시작 전에 거절한다.

## 2. 모델 준비: 다운로드를 명시적으로 실행

```bash
python3 "recipes/$NAME/prepare.py"
# 같은 NVFP4 pack을 이미 보유했다면 다운로드 대신 checksum 검증 후 hard link/copy:
# python3 "recipes/$NAME/prepare.py" --model-file /path/to/Qwen4-35B-A3B-NVFP4.basalt

export TOOL_EVAL_API_KEY="$(cat "${BASALT_DATA_DIR:-$HOME/.cache/llm-sandbox/basalt}/api-key")"
```

모델 revision·size·SHA-256은 recipe의 `model.json`에 고정된다. 다운로드는 `.part`에서 재개하고 검증 후 확정한다. 키는 새로 생성하여 mode 0600으로 보관하며 재실행 시 유지한다. 이미 `TOOL_EVAL_API_KEY`를 설정한 경우 같은 값을 쓰고, 기존 파일과 다르면 덮어쓰지 않는다. 키 값은 Git·로그에 남기지 않는다.

준비 파일은 recipe 밖의 cache에 생성하므로 `lab show`의 content hash가 다운로드·키 생성에 따라 변하지 않는다. Runtime config와 software pin은 모두 recipe 안에 둔다. `BASALT_DATA_DIR`는 두 recipe가 같은 모델과 키를 공유할 때 같은 경로로 설정한다.

## 3. Build / up / bench / down

```bash
./lab show "$NAME"
./lab build "$NAME"       # amd64 이미지 빌드. 가중치 다운로드나 서버 실행 없음.
./lab up "$NAME"          # 준비된 모델/이미지 사용. build·benchmark 자동 실행 없음.
./lab status "$NAME"      # 처음에는 server metadata 준비 상태. 첫 추론이 모델을 로드.

./lab bench "$NAME" --profile smoke
# 필요한 평가만 별도 실행:
# ./lab bench "$NAME" --profile tool-agent
# ./lab bench "$NAME" --profile speed-interactive

./lab down "$NAME"        # 두 컨테이너를 정리하여 GPU 자원 반환. 모델·상태 볼륨은 유지.
```

기존 고정 버전의 benchmark 도구는 Basalt label을 받지 않아 OpenAI 호환 어댑터 label인 `litellm`을 사용한다. 실제 엔진·catalog는 Basalt로 기록한다. [버전별 호환성](research/rtx-basalt.md#benchmark-adapter-compatibility)을 참고한다.

`build`는 digest-pinned CUDA/uv image와 checksum-pinned upstream engine archive를 사용한다. 실행 사용자의 UID/GID로 이미지를 만들며 `up`은 앱 전용 named volume의 권한을 초기화한다. 실제 서버는 non-root로 동작한다. `up`은 기존 GPU/서버를 임의로 내리지 않으며 host port가 충돌하면 실패한다.

기본적으로 재부팅 후 자동 시작하지 않는다. 다시 `./lab up "$NAME"`을 실행한다. GPU를 실험에 넘길 때는 `down`을 사용한다. Docker `pause`는 VRAM을 반환하지 않는다. 빠른 unload/load가 필요하면 local admin에 API 키로 요청한다.

```bash
# 4090 recipe라면 18091 사용.
curl --fail -H "Authorization: Bearer $TOOL_EVAL_API_KEY" -H 'Content-Type: application/json' \
  -d "{\"model\":\"$NAME\"}" http://127.0.0.1:18081/v1/unload
```

`unload`만 수행하면 다음 추론에 자동 재로딩된다. `/v1/load`로 미리 올릴 수 있다. Context 변경은 `down` → recipe의 `basalt_config.json` 수정 → `up` 순서로 한다. OpenCode template도 `prepare.py --clients-only`로 갱신한다. 변경된 config는 새 recipe content hash로 기록된다.

## OpenCode: 선택적 client

```bash
python3 "recipes/$NAME/prepare.py" --clients-only --opencode
"recipes/$NAME/opencode" project my-project
# 임시 작업: "recipes/$NAME/opencode" temp experiment
```

OpenCode 2.5.1을 checksum 검증 후 cache에 설치한다. 전역 `opencode`, `llm` 명령이나 사용자 전역 설정을 덮어쓰지 않는다. 기본 작업 위치는 `~/Desktop/Projects/OPENCODE/projects/<name>`, 임시 작업은 `sessions/<date-label-random>`이다. `OPENCODE_WORKSPACE`로 root를 바꿀 수 있다. 화면/`run`은 독립 서버 모드가 기본이다. 기본 provider는 `basalt/qwen4`, 실제 API model ID는 recipe의 `SERVED_MODEL`이다.

추론 effort는 high, 출력 한도 8192이며 `/models`에서 off/low/high/xhigh variant를 선택한다. 예: `"recipes/$NAME/opencode" --model basalt/qwen4#low`.

## Tailscale: 선택적 공유

새 host에서 같은 tailnet에 로그인하고 HTTPS를 활성화한 뒤, 기존 Serve 설정을 확인한다. 기존 PC의 Tailscale 상태나 API 키를 복사하지 않는다. 다음은 **3090 recipe**를 `/v1`에 공유하는 예다. **4090은 target port를 18090**으로 바꾼다.

```bash
sudo tailscale serve status
sudo tailscale serve --bg --https=443 --set-path=/v1 http://127.0.0.1:18080/v1
python3 "recipes/$NAME/prepare.py" --clients-only --tailscale-dns your-pc.your-tailnet.ts.net
```

Funnel은 활성화하지 않는다. 두 host port는 loopback이며, tailnet에는 Nginx가 허용한 model list·chat completions·responses만 제공한다. `/v1/unload` 등 관리 route는 404이다. 같은 host에서 둘 다 공유하려면 각자 다른 Serve 경로/포트를 정한다. 생성된 `opencode-remote.json`의 provider와 새 host의 키를 본인 원격 client에 적용한다. 원격 template은 `{env:LOCAL_QWEN_API_KEY}`를 사용한다.

## 검증 범위

Lightweight parser/lifecycle/client tests를 포함했다. 공식 engine binary의 flag/config parser, Ampere mock server + 실제 Nginx의 인증·route 제한·SSE, OpenCode 전용 설정 로딩은 별도 임시 환경에서 확인했다. **이 저장소에 통합한 Docker GPU boot·3090 실기 추론·benchmark는 아직 수행하지 않았다.** 기존 4090 native 실행의 속도 수치를 이 recipe의 측정치로 취급하지 않는다.

[버전별 조사·출처·재검증 조건](research/rtx-basalt.md).
