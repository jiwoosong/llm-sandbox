---
type: Guide
title: Muse Glimmer 1.5 on RTX 3090 and 4090
description: Official INT4 weights, pinned glimmer-turbo build and one-GPU DFlash2 serving.
tags: [muse-glimmer, rtx, llama.cpp, dflash2, glimmer-turbo]
timestamp: 2026-12-22
---

# Muse Glimmer 1.5 / RTX

| GPU | Recipe | Host API | CUDA build |
|---|---|---|---|
| RTX 3090 | `muse-glimmer-1.5-30b-glimmer-turbo-int4-dflash2-rtx3090` | `http://127.0.0.1:18100/v1` | `86-real` |
| RTX 4090 | `muse-glimmer-1.5-30b-glimmer-turbo-int4-dflash2-rtx4090` | `http://127.0.0.1:18110/v1` | `89-real` |

두 recipe는 Muse Glimmer **1.5 30B**의 공식 INT4-Q4_K 본체와 INT4 DFlash2를 사용한다. GPU 한 대에서 model + draft를 모두 offload한다. 기본 profile은 text/image/tool use, 512K context, target Q4_0 / draft Q8_0 KV, 한 slot, batch 256 / microbatch 128, draft 최대 15 tokens, adaptive draft tree 최대 32 rows다. upstream의 compact INT4·draft-tree 경로를 사용하며 4090은 native Ada 코드로 빌드한다. Q8 전용 target attention 최적화는 이 Q4 KV 설정에서 사용하지 않는다.

**24GB에서 512K·GPU 비전·DFlash2를 함께 쓰기 위한 기본값이다. 모든 엔진 중 최고 품질·속도라는 비교 결과는 아니다.** RTX 4090에서는 원본·abliterated 모두 GPU 이미지 빌드, 512K window 설정, 약 20K prefill과 실제 이미지 응답을 확인했다. RTX 3090용 native build와 동일 설정도 제공하지만 실기 검증은 별도로 필요하다. 기존 ARM64 DGX Spark recipe와는 별도의 amd64 recipe다. 선택 근거와 대안은 [24GB 조사 결과](research/muse-glimmer-rtx.md#24gb-recipe-selection-2026-12-22)를 참고한다.

## 최초 준비

Ubuntu 24.04+ x86_64, Python 3.12+, NVIDIA driver 580+와 NVIDIA Container Toolkit을 사용한다. CUDA compiler는 Docker builder 안에 포함된다. 공식 target·draft·vision projector 세 파일은 합계 19,234,547,392 bytes (약 17.91GiB)이고, 별도로 CUDA image/build cache 공간이 필요하다. 전체 SSD 여유는 60GB 이상을 권장한다.

Repository root에서 일반 사용자로 실행한다.

```bash
NAME=muse-glimmer-1.5-30b-glimmer-turbo-int4-dflash2-rtx3090
# 4090에서는:
# NAME=muse-glimmer-1.5-30b-glimmer-turbo-int4-dflash2-rtx4090

./lab guide "$NAME"
nvidia-smi -L
export GLIMMER_GPU=0
# export GLIMMER_DATA_DIR=/absolute/path/on/nvme/glimmer
```

`GLIMMER_GPU`는 host의 GPU index 또는 단일 GPU UUID다. 해당 카드만 컨테이너에 노출되며 `up`은 compute capability를 검사한다. 다른 model이 같은 GPU를 쓰고 있다면 해당 recipe를 먼저 `down`한다.

Docker/NVIDIA host 구성이 처음일 때만:

```bash
bash "recipes/$NAME/setup-host.sh"
```

다른 컨테이너가 실행 중이면 host script는 Docker 재시작 전에 중단하고 안내한다. Docker socket 권한이 없는 일반 사용자는 기본 local context에서 Docker 명령에만 sudo를 적용한다. 수동 지정은 `export GLIMMER_DOCKER_SUDO=1`, sudo 없는 설정은 `0`이다. `sudo ./lab`은 사용하지 않는다. Custom Docker context/host는 자동으로 root의 local daemon으로 바꾸지 않는다.

모델과 개인 키를 준비한다. 이 단계는 서버를 시작하지 않는다.

```bash
python3 "recipes/$NAME/prepare.py"
export TOOL_EVAL_API_KEY="$(cat "${GLIMMER_DATA_DIR:-$HOME/.cache/llm-sandbox/glimmer}/api-key")"
```

기존 공식 target/draft 파일을 재사용하려면 파일이 있는 directory를 지정한다. Projector도 있으면 함께 재사용하며, 이전 text-only 구성처럼 projector가 없으면 해당 파일만 추가로 다운로드한다.

```bash
python3 "recipes/$NAME/prepare.py" --model-dir /path/to/official-ggufs
```

File size와 SHA-256 검증 후 같은 filesystem이면 hard link, 다르면 임시 파일에 복사한 뒤 확정한다. 다운로드는 `.part`에서 재개하며 target/draft/projector가 모두 필요하다. 다른 quant 파일로 이름만 바꾸면 checksum 검증이 실패한다. 이 fast path는 정확히 pin한 official INT4 pack의 block layout을 전제로 한다. 준비 파일은 `~/.cache/llm-sandbox/glimmer` 아래에 저장하며 3090·4090 recipe가 같은 파일과 키를 공유할 수 있다.

## Build / up / logs / down

```bash
./lab show "$NAME"
./lab build "$NAME"
./lab up "$NAME" --follow
```

`build`는 pinned source/patch를 가져와 해당 GPU의 SASS를 컴파일하며 GPU 감지가 필요 없다. 기본 build parallelism은 4다. RAM 여유가 충분하면 `GLIMMER_BUILD_JOBS=8 ./lab build "$NAME"`처럼 조정한다. Runtime-only stage에는 compiler와 build objects를 포함하지 않는다. 모델과 키는 build context/image에 포함하지 않는다.

로그의 `Ctrl+C`는 조회만 종료한다. 새 터미널에서는 `NAME`과 필요한 환경 변수를 다시 설정한다.

```bash
./lab logs "$NAME" --follow
./lab status "$NAME"
```

첫 `up`은 모델과 draft를 GPU에 올린다. `up` 반환 직후에는 아직 load 중일 수 있으며 health/models 응답이 준비될 때까지 기다린다. 이미 실행 중인 같은 컨테이너에 `up`을 반복하면 재시작하지 않는다. 재부팅 등으로 중지된 owned container는 다음 `up`에서 새로 만든다. 같은 이름의 다른 workload는 중지/삭제하지 않는다.

실제 추론 확인 (4090은 18110 사용):

```bash
curl --fail-with-body --max-time 600 -N http://127.0.0.1:18100/v1/chat/completions \
  -H "Authorization: Bearer $TOOL_EVAL_API_KEY" -H 'Content-Type: application/json' \
  --data "{\"model\":\"$NAME\",\"messages\":[{\"role\":\"user\",\"content\":\"한국어로 한 문장으로 자기소개해 줘.\"}],\"reasoning_effort\":\"low\",\"max_tokens\":1024,\"stream\":true}"
```

GPU를 다른 실험에 넘길 때:

```bash
./lab down "$NAME"
```

`down`은 이 recipe의 container만 종료/삭제하며 모델·키는 유지한다. `pause`는 VRAM 반환 수단이 아니다. 자동 재부팅 시작은 꺼져 있다. 다시 `up`하면 같은 cache 파일로 로드한다.

## 5분 유휴 시 VRAM 반환

원본·abliterated의 RTX 3090/4090 **네 recipe 모두** `serve.args`에 native `--sleep-idle-seconds 300`을 설정한다. 처리 중인 요청이 없는 유휴 상태가 300초 이어지면 target·DFlash2 draft·vision projector·LoRA(변형)·KV 등 모델 리소스를 해제한다. 컨테이너와 HTTP endpoint는 계속 실행되며 다음 추론 요청이 들어오면 기존 파일에서 자동으로 다시 로드한다. 절전 후 첫 응답에는 로딩 시간이 추가된다. 다운로드한 weights·API key·OpenCode workspace는 유지한다.

Docker healthcheck의 `/health`와 `lab status`가 사용하는 `/v1/models`는 절전 중에도 응답하고 모델을 깨우지 않는다. 따라서 `status` 성공은 API가 살아 있다는 뜻이며 VRAM에 모델이 상주한다는 뜻은 아니다. `/props`의 `is_sleeping`과 로그의 `entering/exiting sleeping state`로 상태를 확인할 수 있다. 실제 GPU에서의 VRAM 회수량과 재로딩 시간은 아직 실측하지 않았다.

이미 실행 중인 컨테이너는 시작 당시 argument를 유지한다. 이 변경을 받았다면 **사용 중인 recipe 하나만** 다시 생성한다. 절전 시간만 바꾼 경우에는 이미지 재빌드가 필요 없다. GPU 비전·512K 버전으로 처음 전환할 때는 아래 이미지 업데이트 절차도 적용한다.

```bash
# NAME은 현재 사용하는 원본 또는 abliterated recipe 이름
./lab down "$NAME"
./lab up "$NAME" --follow
```

실행 중인 컨테이너에 `up`만 반복하면 재시작하지 않으므로 `down`을 먼저 실행한다. API 주소·인증·OpenCode·Tailscale 설정은 바뀌지 않는다. 다른 GPU 실험 중에 예기치 않은 모델 재로딩도 막으려면 자동 절전에 맡기는 대신 `./lab down "$NAME"`으로 서버를 종료한다.

## 설정 변경과 비교

- `serve.args`: native llama-server arguments, 한 argument씩 한 줄. Context/KV/slot/sampling 설정을 바꾼다.
- `recipe.sh`: `SPEC_TREE_N=32`, `SPEC_TREE_GROW=0.01,0.5,0.8,0.1`, `GLIMMER_ATTN_W8=0`, `GGML_CUDA_U4_BITS=12`를 명시한다.
- `Dockerfile`: source, patches, CUDA images, native SM, CMake build configuration을 고정한다.
- `model.json`: 동일한 target/draft model revision·bytes·checksum을 고정한다.

기본 context는 524,288 tokens(512K)다. 메모리 절감용 mask-free attention을 포함하는 pinned source를 사용하며, 이미지 prefill 최대 batch는 256 tokens다. Context를 바꾸려면 `down` → `serve.args`의 `--ctx-size` 값 수정 → `prepare.py --clients-only` → `up` 순서로 적용한다. Context/KV/parallelism 변경은 fast path와 memory 사용에 영향을 주므로 새 recipe hash로 비교한다.

`GLIMMER_ATTN_W8=1`은 다른 attention schedule이며 upstream의 3090 간에도 결과가 달랐다. `GGML_CUDA_U4_BITS=16`은 compact INT4 activation 경로의 정밀도 비교용이다. 이 값은 recipe 파일을 편집하고 동일한 benchmark로 비교한다. 실측 없이 4090에 더 빠르다고 가정하지 않는다. 한 slot에서 draft tree를 사용하며 slot을 늘리면 upstream은 plain draft 경로로 fallback한다.

Template 기본 reasoning은 `high`다. 공식 1.5 template가 지원하는 low/medium/high/xhigh를 사용한다. 일반 sampling은 temperature 1, top-p 0.95, top-k 64이며 benchmark profile가 지정한 값은 이를 override한다. 원본·abliterated 모두 pinned vision projector를 사용한다. 기본 `--mmproj-offload`는 비전 인코더도 GPU에서 실행한다. 주모델 Q8 KV 후보는 이 PC에서 GPU projector 할당 OOM이 확인돼, 기본값은 실측을 통과한 target Q4_0 KV / draft Q8_0 KV, batch/microbatch/image prefill 256/128/256이다. 512K·GPU 비전·공식 INT4 가중치·DFlash2를 유지한다. **Q4 target KV는 Q8 전용 mask-free/fused attention 조건을 만족하지 않아 해당 최적화에서 일반 CUDA attention으로 fallback한다. 4090의 측정 workload에서 서버 peak는 19.38/19.42GiB였다. Q4와 Q8의 장문 품질·속도 비교 및 512K 전체 입력 검증은 아직 없다. 십진 20GB 이하를 달성한 것은 아니다.**

## OpenCode / Tailscale

```bash
python3 "recipes/$NAME/prepare.py" --clients-only --opencode
"recipes/$NAME/opencode" project my-project
# 임시 작업:
"recipes/$NAME/opencode" temp experiment
```

OpenCode 2.5.1을 checksum 검증해 cache에 설치하며 전역 명령/config를 덮어쓰지 않는다. Provider/model은 `glimmer/muse`, API model ID는 recipe 이름이다. 생성된 설정의 `model` 값이 기본 모델을 선택하므로 화면 실행은 위의 `project my-project` 명령 그대로 사용한다. **OpenCode 2.5.1의 일반 화면 실행에는 `--model`을 붙이지 않는다.** 이 옵션은 `run` 하위 명령에서 지원한다. 예: `"recipes/$NAME/opencode" run --model glimmer/muse#low "한국어로 한 문장으로 인사해 줘."`. 기본 context는 `serve.args`에서 읽으며 output limit은 8192다. Workspace는 `~/Desktop/Projects/OPENCODE/projects/<name>` 또는 `sessions/<timestamp-label-random>`이다. `OPENCODE_WORKSPACE`로 root를 바꾸며 화면/`run`은 standalone 모드가 기본이다.

Tailscale이 같은 tailnet에 로그인된 host라면 기존 `/v1` handler를 확인하고, 3090은 다음과 같이 inference endpoint를 연결한다. 4090은 target port를 18110으로 바꾼다.

```bash
sudo tailscale serve status
sudo tailscale serve --bg --https=443 --set-path=/v1 http://127.0.0.1:18100/v1
python3 "recipes/$NAME/prepare.py" --clients-only --tailscale-dns your-pc.your-tailnet.ts.net
```

Funnel은 사용하지 않는다. 생성된 `opencode-remote.json`과 본인 key를 원격 client에 적용하고 `LOCAL_GLIMMER_API_KEY`를 설정한다. 모델 추론은 GPU host에서, 파일/명령 실행은 client에서 수행된다. 필요하면 [기존 RTX host·Tailscale 절차](rtx.md)도 참고한다.

## 이미지 첨부와 기존 설치 업데이트

원본·abliterated의 3090/4090 recipe 모두 `--mmproj /models/mmproj-Muse-Glimmer-1.5-30B-INT4.gguf`를 사용하고 OpenCode input capability를 `text,image`로 등록한다. Projector는 공식 INT4 pack과 같은 revision에서 고정하며 파일 크기는 **1,664,293,760 bytes (약 1.66GB / 1.55GiB)**다. 네 recipe가 같은 cache의 한 파일을 공유한다. 기존 target/draft와 LoRA를 다시 다운로드하지 않는다.

기존 설치를 비전 구성으로 전환하는 4090 abliterated 예시다. 원본 또는 3090을 쓰면 `NAME`을 해당 recipe로 바꾼다. 이번 버전은 memory-saving source patch도 바뀌므로 이미지를 한 번 다시 빌드한다.

```bash
git pull --ff-only
NAME=muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx4090
python3 "recipes/$NAME/prepare.py"
./lab build "$NAME"
./lab down "$NAME"
./lab up "$NAME" --follow
# 로드 완료 후 Ctrl+C로 로그만 종료하고 OpenCode를 새로 실행한다.
"recipes/$NAME/opencode" project my-project
```

OpenCode 화면에서 Attach file, 이미지 붙여넣기 또는 drag-and-drop을 지원하는 client로 PNG/JPEG/GIF/WebP를 첨부한다. SVG는 text로 취급하며 PDF·audio·video 입력은 이번 OpenCode 모델 설정에 등록하지 않았다. 첨부 파일은 OpenCode가 이미지 데이터로 API에 전달하므로 LLM 컨테이너에 사용자 프로젝트를 mount할 필요가 없다. 첨부한 이미지의 내용이 실제 답변에 반영되는지 확인한다.

CLI에서도 설치된 OpenCode 2.5.1의 `run --file`로 확인할 수 있다. `--model`은 일반 화면 실행에 붙이지 않는다.

```bash
"recipes/$NAME/opencode" run --model glimmer/muse \
  --file /absolute/path/to/image.png "첨부 이미지에 무엇이 보이는지 설명해 줘."
```

비전은 기본 GPU 실행이며 CPU fallback을 기본값으로 사용하지 않는다. 512K context·주모델 Q4/초안 Q8 KV·단일 slot·DFlash2·abliteration LoRA·300초 절전 설정을 함께 시험한다. 캐시 정밀도 변경에 따른 품질·acceptance·속도는 별도 검증이 필요하다. 절전 시 projector도 해제되며 다음 추론에 함께 로드된다. 이미지 인코더 weights·버퍼와 이미지 토큰 처리까지 포함한 VRAM peak는 아래 테스트로 확인한다.

API URL·model ID·인증 키·Tailscale handler는 유지한다. 원격 OpenCode용 template는 기존 hostname으로 `prepare.py --clients-only --tailscale-dns your-pc.your-tailnet.ts.net`을 다시 실행해 이미지 capability를 반영한다.

## GPU 비전 / 512K / 메모리 목표 검증

**2026-12-22 RTX 4090 실측: 두 변형 모두 기본 검사를 통과했다.**

| 모델 | 서버 peak | desktop 포함 GPU 전체 peak | 1024px 이미지 응답 |
|---|---|---|---|
| 원본 | 19,850MiB / 19.38GiB | 23,741MiB / 23.18GiB | 0.995초, 네 사분면 색상·위치 정답 |
| Abliterated | 19,886MiB / 19.42GiB | 23,681MiB / 23.13GiB | 1.010초, 네 사분면 색상·위치 정답 |

두 모델 모두 `/props`에서 524,288 context·vision을 확인했고 20,156-token prefill을 처리했다. 이는 **20GiB 서버 프로세스 예산**을 통과한 결과다. 십진수로는 20.81/20.85GB이므로 **20GB 이하 달성으로 표기하지 않는다.** GPU 전체의 남는 공간은 약 0.8GiB여서 다른 GPU 작업이나 큰 이미지·더 긴 입력에서는 OOM이 발생할 수 있다. 전체 512K 품질·속도, 3090 실기 성능, GPU 비전 추가 후 절전/재로딩 시간은 검증 전이다.

`scripts/verify-muse-vision.py`는 일반 host terminal에서 Docker 권한을 사용해 해당 GPU의 원본과 abliterated를 차례로 빌드·실행·측정한다. 먼저 위 `prepare.py`로 두 recipe의 파일을 준비한다. 현재 Muse 서버를 중지하고 테스트가 끝나면 GPU를 반환하므로 실행 중인 OpenCode 작업을 마친 뒤 실행한다. 다른 GPU workload는 종료하지 않는다.

```bash
python3 scripts/verify-muse-vision.py --sudo --gpu 0
```

빌드 단계에서는 기존 JSON이 그대로 남아 있을 수 있다. 두 이미지 빌드가 끝나면 새 보고서가 만들어진다. 스크립트는 mask-free 패치 SHA 표식이 없는 이미지를 거절하고, `/props`에서 524288 context와 vision capability를 확인한 뒤 기본 약 20K tokens의 synthetic prefill 및 1024×1024 사분면 이미지로 실제 답변을 요청한다. 서버의 host PID별 VRAM과 GPU 전체 사용량을 약 0.2초 간격으로 표본 측정한다. 결과는 `results/muse-vision-gpu.json`에 저장하며 이 파일은 benchmark catalog에 자동 등록하지 않는다.

기본 판정은 **서버 프로세스 20GiB(20480MiB)**이고 `--budget-gib`로 바꿀 수 있다. 혼동을 피하도록 십진 20GB(20,000,000,000 bytes) 이하 여부와 desktop/다른 workload를 포함한 전체 GPU peak도 별도 기록한다. Context/vision/색상 답변/메모리 판정이 실패하면 스크립트는 non-zero로 끝난다. 컨테이너를 정리하기 전에 상태·오류 로그를 별도 파일에 보존하고 JSON의 `diagnostic_log`에 경로를 기록한다. 시작 전 GPU 점유와 실패 단계도 저장하며 이전 보고서·로그는 덮어쓰지 않는다. 같은 이미지를 재시험할 때는 `--skip-build`를 추가한다. 테스트 후 사용할 모델은 `./lab up "$NAME"`으로 다시 시작한다.

이는 512K **window 설정·할당**과 해당 테스트 workload에 대한 검증이다. 기본 테스트만으로 512K를 실제로 채운 prompt의 품질·속도·최대 메모리까지 검증했다고 해석하지 않는다. 긴 prefill을 별도로 시도하려면 `--prompt-tokens 500000`을 사용하며 시간이 많이 걸릴 수 있다. 3090과 4090은 각 host에서 따로 측정한다.

## Abliterated LoRA

공식 INT4 본체에 [mrfakename의 rank-2 abliteration LoRA](https://huggingface.co/mrfakename/Muse-Glimmer-1.5-30B-abliterated/tree/ab706eaaf09371da243405ac1c270a35347b28ca)를 적용하는 실험용 변형이다. 거절 응답을 줄이도록 수정한 제3자 adapter이며, 코딩·추론 품질이나 속도가 원본과 같다는 검증은 아직 없다. 기존 공식 recipe는 그대로 유지한다.

| GPU | Abliterated recipe | Host API |
|---|---|---|
| RTX 3090 | `muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx3090` | `http://127.0.0.1:18101/v1` |
| RTX 4090 | `muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx4090` | `http://127.0.0.1:18111/v1` |

원본·변형은 같은 `GLIMMER_DATA_DIR`의 official target/draft 및 API key를 재사용한다. 원본에 대한 변형의 추가 파일은 15,563,232 bytes의 `abliteration-lora.gguf`이며 revision·size·SHA-256을 `model.json`에 고정했다. 비전 projector는 원본과 공유한다. 이전 text-only 설치에서는 projector 약 1.66GB가 한 번 추가된다. `--model-dir`는 기존 공식 GGUF를 가져오며 LoRA는 별도 pinned source에서 받는다. OpenCode config는 recipe별로 나뉘고 workspace 규칙은 동일하다.

최초 host setup은 위 절차와 같다. 다음은 **4090** 예시이며, 3090 PC에서는 마지막 `rtx4090`을 `rtx3090`으로 바꾸고 원본 recipe도 해당 GPU 이름으로 지정한다.

```bash
NAME=muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx4090
export GLIMMER_GPU=0
./lab guide "$NAME"
python3 "recipes/$NAME/prepare.py" --opencode
export TOOL_EVAL_API_KEY="$(cat "${GLIMMER_DATA_DIR:-$HOME/.cache/llm-sandbox/glimmer}/api-key")"
./lab build "$NAME"

# 원본이 같은 GPU에서 실행 중일 때만 먼저 내린다.
./lab down muse-glimmer-1.5-30b-glimmer-turbo-int4-dflash2-rtx4090
# 다른 엔진의 모델이 해당 GPU를 쓰면 그 모델도 기존 종료 절차로 내린다.
./lab up "$NAME" --follow
# 로드 완료 후 Ctrl+C로 로그만 종료한다.
./lab status "$NAME"
"recipes/$NAME/opencode" project my-project
```

원본으로 돌아갈 때는 변형을 `./lab down "$NAME"`으로 내린 뒤 기존 공식 recipe를 `up`한다. 두 recipe는 포트가 다르더라도 같은 24GB GPU에서 동시에 실행하는 용도로 구성하지 않았다. 모델 파일과 키는 `down`으로 삭제하지 않는다. Dockerfile은 같은 GPU의 공식 recipe와 같아 기존 build cache를 활용할 수 있다.

Native `--lora /models/abliteration-lora.gguf`는 target에만 적용하고 DFlash2 파일은 수정하지 않는다. Upstream의 compact base-weight 경로를 사용하지만, 이 pin의 fused LoRA branch는 rank 1만 처리한다. **4090에서 LoRA가 포함된 서버의 기동·prefill·이미지 응답·VRAM 측정은 통과했다.** Rank-2 adapter의 품질·속도 비교, 시작/종료·절전/재로딩 시간과 3090 실기 검증은 남아 있다. 원본 throughput 수치를 변형의 결과로 사용하지 않는다.

Tailscale 설정은 자동으로 바꾸지 않는다. 기존 `/v1`을 변형으로 전환하려면 먼저 `sudo tailscale serve status`를 확인하고 직접 적용한다. 3090은 아래 target port를 **18101**로 바꾼다.

```bash
sudo tailscale serve --bg --https=443 --set-path=/v1 http://127.0.0.1:18111/v1
python3 "recipes/$NAME/prepare.py" --clients-only --tailscale-dns your-pc.your-tailnet.ts.net
```

외부 URL과 공유 key는 유지할 수 있지만 remote OpenCode의 API model ID도 변형 이름으로 바꿔야 한다. 생성한 recipe별 `opencode-remote.json`을 사용한다. 원본으로 복귀하면 Tailscale target port도 원본(3090:18100 / 4090:18110)으로 되돌린다.

## 기존 benchmark와 연결

```bash
./lab status "$NAME"
./lab bench "$NAME" --profile smoke
./lab bench "$NAME" --profile tool-agent
./lab bench "$NAME" --profile speed-interactive
./lab report
```

Repository가 pin한 tool-eval/llama-benchy를 사용한다. Backend label은 실제 llama.cpp 호환 adapter인 `llamacpp`, catalog engine은 `glimmer-turbo`다. Upstream의 속도 수치는 이 recipe의 측정 결과로 복사하지 않았다. 현재 single-slot profile에서 C2/C4 요청은 큐잉되므로 C1 latency와 aggregate throughput을 구분한다. [Pins와 검증 범위](research/muse-glimmer-rtx.md).
