# Tencent Hy4.1 Flash · WarpGrid v0.12.1

2026-12-27에 확인한 [WarpGrid의 단일 Spark 레시피](https://github.com/cglab-public/warpgrid/blob/85b1c4dfdcb60afbbde892a70452f09ef8c8943d/recipes/hy41-flash/dgx-spark-fitq2.sh)를 Docker에서 실행한다.
`official/cglab`은 엔진 개발팀이 배포한 실행 설정을 뜻한다. [Tencent 원본](https://huggingface.co/tencent/Hy4.1-flash)은 Engram 64B를 포함한 220B 중 토큰당 12B를 활성화한다. 사용 전 [Tencent Hy 사용 조건](https://huggingface.co/tencent/Hy4.1-flash/blob/main/LICENSE)을 확인한다.

- [CG/lab FITQ2 3.05 bpw](https://huggingface.co/cglab-org/Hy4.1-flash-FITQ2-3.05bpw/tree/1675547d07c8fe11a415fd1ede8b1b2259fe11d2)는 약 89.8 GB다. 53개 shard에 INT4 Engram, DFly2.1, vision이 포함되며 Engram을 메모리에 상주시킨다. 원본 INT4의 NVMe offload 레시피와 구성이 다르다.
- `build`는 ARM64 CUDA 13.0.2에서 고정 소스의 SHA-256을 확인하고 `sm_121a`용으로 컴파일한다. 단일 노드이므로 RDMA와 io_uring 의존성을 끈다. Docker BuildKit이 필요하다.
- `up`은 다른 대형 모델과 겹치지 않도록 Linux의 사용 가능 메모리가 100 GiB 미만이면 중단한다. 이 값은 로컬 보호 기준이며 기동을 보장하지 않는다. 모델 다운로드 전에 이미지와 캐시를 위한 디스크 공간도 확보한다.
- CPU 준비 컨테이너가 고정 revision을 다운로드하고 필수 파일을 확인한다. 서버는 해당 모델의 HF cache만 읽기 전용으로 사용한다. `down` 후에도 캐시는 남는다.
- 4 slots, 각 최대 262,144 tokens, FP8 KV, chunk 2,048, DFly2.1 K3, 답변용 128 tokens 예약. API는 기본 `127.0.0.1:8017/v1`이며 Sync에서는 `LAB_PORT`를 따른다. `status`는 `/health`와 `/v1/models`의 모델 ID를 함께 검사한다.
- 설치된 tool-eval-bench 2.5.1의 지원 목록에 맞춰 OpenAI 호환 backend 라벨로 `litellm`을 사용한다. 실행 엔진과 lab 결과의 engine은 `warpgrid`이며 별도 프록시는 필요 없다.

```bash
NAME=hy41-flash-220b-a12b-warpgrid-cglab
./lab build "$NAME"
./lab up "$NAME"
./lab status "$NAME"
# 검증을 마친 뒤 별도로 종료
./lab down "$NAME"
```

[개발팀의 GB10 측정](https://forums.developer.nvidia.com/t/393822)에서 C1 평균은 32.16 tok/s이며 C4 합산은 산문 74.02, 코드 127.36 tok/s였다. 91/100 tool 평가는 이전 엔진 v0.12.0에서 측정했다. 이번에는 소스·체크포인트·이미지 정보와 실행 인자를 확인했다. 이 장비의 CUDA 빌드, 메모리 적합성, 한국어·도구 호출·이미지 입력은 아직 실측하지 않았다. 엔진, CUDA 또는 모델 revision을 변경할 때 다시 검증한다.
