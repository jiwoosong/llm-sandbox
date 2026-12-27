# RTX 3090 한 장에서 Muse Glimmer 1.5 30B 비교하기

| 구성 | 문맥 / KV | 로컬 포트 | 가중치 준비 |
|---|---|---|---|
| [glimmer-turbo 109555b](../recipes/muse-glimmer-1.5-30b-abliterated-turbo-256k-rtx3090/) | 256K / Q8 | 18102 | prepare.py에서 공식 INT4, DFlash2, 비전, rank-2 LoRA 약 19.25GB |
| [Strata 0.2.44](../recipes/muse-glimmer-1.5-30b-chips-strata-rtx3090/) | 256K / Q8 | 18103 | 첫 up에서 CHiPS UD-Q4_K_XL 및 부속 파일 약 19.4GB |
| [기존 glimmer-turbo 37769c2](../recipes/muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx3090/) | 512K / Q4, 초안 Q8 | 18101 | 256K turbo와 동일한 파일 공유 |

두 신규 구성 모두 GPU 비전과 동시 요청 한 개를 사용한다. 기존 LoRA를 유지하려면 256K turbo부터 시도한다. Strata는 다른 방식으로 거절 성향을 완화한 모델을 사용하므로 결과에는 모델 차이도 반영된다. 두 구성의 3090 실측은 아직 없다.

## 실행

[호스트 준비](muse-glimmer-rtx.md)를 마친 일반 사용자 계정에서 저장소 루트로 이동한다. Docker에만 sudo가 필요하면 GLIMMER_DOCKER_SUDO=1을 export한다. GPU를 공유하는 다른 서버는 먼저 종료한다.

```bash
export GLIMMER_GPU=0
NAME=muse-glimmer-1.5-30b-abliterated-turbo-256k-rtx3090
# Strata를 선택할 때 위 NAME 대신 아래 줄을 사용한다.
# NAME=muse-glimmer-1.5-30b-chips-strata-rtx3090
./lab show "$NAME"
python3 "recipes/$NAME/prepare.py" &&
  export TOOL_EVAL_API_KEY="$(cat "${GLIMMER_DATA_DIR:-$HOME/.cache/llm-sandbox/glimmer}/api-key")" &&
  ./lab build "$NAME" &&
  ./lab up "$NAME" --follow
```

turbo는 소스에서 CUDA 이미지를 빌드한다. Strata의 prepare.py는 공유 키만 준비하며 build는 다이제스트가 고정된 CUDA 13 이미지를 받는다. Strata의 모델과 설정은 GLIMMER_DATA_DIR 아래 별도 strata 디렉터리에 남는다. 다운로드와 로딩이 끝나면 Ctrl+C로 로그 보기를 종료한다.

```bash
./lab status "$NAME"
# 비교를 마친 후, NAME을 바꾸기 전에 실행한다.
./lab down "$NAME"
```

OpenAI 호환 주소는 http://127.0.0.1 과 표의 포트, /v1 경로를 조합한다. 모델 ID는 ./lab show의 Served model을 사용한다. turbo에서만 300초 유휴 절전을 설정했다. Strata의 초안 모델은 시작 로그에서 실제 선택 여부를 확인한다.

## 검증 기준

- 서버 시작 전 VRAM 사용량을 기록하고 짧은 대화, 긴 문서, 이미지 요청을 같은 순서로 실행한다. 첫 로딩과 절전 복귀 시간은 일반 응답과 분리한다.
- 동일한 입력과 생성 한도에서 첫 토큰 시간, 생성 속도, 최대 VRAM, 한국어 응답과 도구 인자 정확성을 비교한다. 256K는 설정한 문맥 상한이며 전체 길이의 동작 보장은 없다.
- GPU 메모리 부족 시 다른 GPU 작업을 먼저 확인한다. 별도 실험에서 문맥을 131072로 낮추고 다시 시작한다. turbo의 serve.args를 바꾼 경우 prepare.py --clients-only로 클라이언트 설정도 갱신한다.
