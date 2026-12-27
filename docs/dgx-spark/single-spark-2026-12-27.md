---
type: Field Note
title: Single Spark — December 2026
description: 128 GB GB10 한 대에서 쓸 Qwen4, Mistral 5 Nano, Muse Glimmer 1.5, Hy4.1 Flash의 실행 조건과 선정 근거
tags: [dgx-spark, qwen4, mistral, muse, hy4, basalt, strata, vllm, hyperflare, warpgrid]
timestamp: 2026-12-27
---

# 단일 DGX Spark에서 모델 고르기 · 2026-12-27

한 명이 코딩할 때는 **Qwen4 Basalt**, 긴 문서에 그림과 표가 많으면 **Muse Diffbot**, 여러 클라이언트가 긴 대화를 이어 가면 **Mistral 5 Nano vLLM**부터 시험한다. 기존 주력 서버의 설정은 유지하고 같은 한국어 작업으로 비교한다. 아래 추천은 공개 자료로 추린 후보로, 이 장비에서 직접 측정한 순위는 아직 없다.

## 추가한 레시피

링크에서 원본, 리비전, 플래그와 기동 조건을 확인할 수 있다. 용량은 첫 실행에 필요한 모델 파일의 대략적인 십진 GB다. 컨테이너 이미지, 변환 중간 파일, 커널 캐시는 별도다.

| 용도 | 레시피 | 포트 | 모델 GB | 설정 |
|---|---|---:|---:|---|
| 대화·코딩, 단일 요청 | [qwen4-35b-a3b-basalt-lab](../../recipes/qwen4-35b-a3b-basalt-lab/CONFIG.md) | 8013 | 34.4 | NVFP4, DFlash2 8, 128K, INT8 KV |
| 대화·문서, 다른 모델로 교차 확인 | [mistral5-nano-95b-a7b-basalt-lab](../../recipes/mistral5-nano-95b-a7b-basalt-lab/CONFIG.md) | 8014 | 59.2 | MXFP4, MTP 4, 128K, INT8 KV |
| Qwen4의 다른 양자화·비전 비교 | [qwen4-35b-a3b-strata-lab-ultra](../../recipes/qwen4-35b-a3b-strata-lab-ultra/CONFIG.md) | 8015 | 41–51 | Ultra, MTP, 128K, GPU 비전, 인증 필수 |
| 긴 문서·이미지·도구 호출 | [muse-glimmer15-30b-vllm-diffbot](../../recipes/muse-glimmer15-30b-vllm-diffbot/CONFIG.md) | 8016 | 79 | BF16 및 NVFP4 체크포인트, DFlash 23/15, 최대 1M |
| 대형 MoE 비교, 동시 요청 | [hy41-flash-220b-a12b-warpgrid-cglab](../../recipes/hy41-flash-220b-a12b-warpgrid-cglab/CONFIG.md) | 8017 | 89.8 | FITQ2 3.05 bpw, DFly2.1, 4 × 256K, FP8 KV |
| 저장 공간이 적을 때의 Muse | [muse-glimmer15-30b-hyperflare-sparkarena](../../recipes/muse-glimmer15-30b-hyperflare-sparkarena/CONFIG.md) | 8018 | 21.4 | 서명된 GB10 TP1 코어, DFlash2, 비전, 최대 1M |
| Qwen4 표준 API와 도구 호출 비교 | [qwen4-35b-a3b-vllm-nvidia](../../recipes/qwen4-35b-a3b-vllm-nvidia/CONFIG.md) | 8019 | 46.9 | RadixArk NVFP4, Marlin, MTP 3, 자동 문맥, 최대 8개 요청, 비전은 R595 이상 |
| 긴 대화·동시 요청 | [mistral5-nano-95b-a7b-vllm-djordje](../../recipes/mistral5-nano-95b-a7b-vllm-djordje/CONFIG.md) | 8020 | 63.3 | 원본 MXFP4 기반 fast, 가변 MTP, 304,640 토큰, 최대 10개 요청 |

## 첫 실행

128 GB 단일 GB10의 CPU와 GPU가 메모리를 공유한다. 사용 가능한 RAM과 디스크를 확인한 다음 한 모델씩 실행한다. 첫 실행에 여덟 모델을 모두 받으면 모델 파일만 약 435~445 GB다. 가중치가 준비되기 전에 중단해도 캐시가 남을 수 있다.

```bash
free -h
df -h "$HOME"
./lab status
NAME=qwen4-35b-a3b-basalt-lab
./lab show "$NAME"
./lab build "$NAME"
./lab up "$NAME"
docker logs -f "$NAME"       # Ctrl+C로 로그 조회 종료
./lab status "$NAME"
curl -fsS http://127.0.0.1:8013/v1/models
# 비교가 끝나면 다음 모델을 올리기 전에 종료
./lab down "$NAME"
```

- 호스트에는 루프백 포트만 공개한다. NVIDIA Sync의 터널이 8006이면 실행 셸에서 `export LAB_PORT=8006`을 먼저 설정한다. `show`, `up`, `status`, `bench`에 같은 값을 사용하고 클라이언트에서는 터널이 연결된 동안 `http://127.0.0.1:8006/v1`을 쓴다.
- 같은 Docker 데몬의 Open WebUI는 `./lab connect open-webui`를 한 번 실행한 뒤 `./lab show "$NAME"`의 Docker URL과 Served model을 쓴다. 같은 네트워크의 컨테이너에서 접근할 수 있으므로 신뢰하는 클라이언트만 연결한다. Strata 키는 해당 레시피 문서에서 확인한다.
- Hyperflare는 첫 실행 전에 게시자 공개키와 이용 조건을 확인한다. 승인은 해당 컨테이너에만 적용된다. Diffbot 등 외부 확장 코드는 고정한 리비전으로 설치한다. 버전을 바꾸면 실행 코드를 다시 검토한다.

## 추천의 근거와 한계

**Qwen4.** [Basalt 0.11.0의 커뮤니티 원자료](https://github.com/jesdga95/basalt/blob/afb849f454f6999fea9907a857a838c5e2b718e5/docs/community/runs/qwen4-35b-a3b/6b0cfb6fafea.json)에서 같은 GB10 계열 ASUS GX10의 대화·산문 생성은 149.2·111.6 tok/s였다. 이 레시피의 128K보다 짧은 최대 66,661 토큰 환경이다. [다른 런타임 비교](https://forums.developer.nvidia.com/t/391526)에서는 빠른 양자화 구성의 과제 성공률이 낮아지는 사례가 있었다. vLLM 품질 평가는 별도 RTX PRO 6000에서 수행됐다. 이를 Spark에서 Basalt와 Strata를 직접 비교한 결과로 해석할 수 없다. [NVIDIA의 실험 구성](https://github.com/NVIDIA/local-ai-inference-recipes/blob/9ba35fd7c76e1fcd09456fdd51e3ee9cd85f2e85/models/qwen/qwen4-35b-a3b/dgx-spark/linux/vllm/128gb/nvfp4/recipe.yaml)을 함께 두고 동일한 도구 호출을 확인한다.

**Strata.** [실제 GB10에서의 Qwen4 GGUF 조사](https://github.com/Niko1221/Strata/issues/8751)는 UD-Q4_K_XL을 다룬다. 이 레시피는 [통합 메모리용 선택 로직](https://github.com/Niko1221/Strata/blob/464a7bde8c67caf98a65a971fa8bc9856720941c/terminal/strata_control/qwen4_fit.py)에 따라 용량 여유를 활용하는 Ultra를 택했다. 두 파일의 속도와 정확도는 별도 측정 대상이다. Strata 0.2.44의 공식 CUDA 컨테이너는 amd64라서, 같은 배포 목록의 ARM64 제어 프로그램과 두 SM121 엔진으로 이미지를 구성한다.

**Mistral 5 Nano Preview.** [원 모델](https://huggingface.co/mistralai/NemoChonk-Nano-95B-A7B-Preview)은 95.2B 중 약 6.7B를 활성화한다. [Basalt 커뮤니티 측정](https://github.com/jesdga95/basalt/blob/afb849f454f6999fea9907a857a838c5e2b718e5/docs/community/runs/mistral-5-nano/cd6b7a41574c.json)은 대화 65.9, 산문 68.0 tok/s였다. [Djordje의 측정](https://forums.developer.nvidia.com/t/393119)은 한 요청에서 49.4, 동시 10개에서 합산 201.2 tok/s였다. 입력과 측정 방식이 다르다. [Relay의 84.6 tok/s 보고](https://forums.developer.nvidia.com/t/392910)와 [Alzeo의 원본 가중치 구성](https://forums.developer.nvidia.com/t/393283)도 후보지만 이번에는 설정과 패치를 고정해 독립적으로 실행할 수 있는 두 조합을 우선했다.

**Muse Glimmer 1.5.** [동일 Spark에서 네 가지 구성을 비교한 글](https://forums.developer.nvidia.com/t/393738)에서 Diffbot은 도구 평가 184/192, 합성 이미지 3/3, 단일 요청 생성 속도 4K에서 138.1, 524,288에서 59.4 tok/s였다. 524,288 토큰의 첫 응답에는 약 244초가 걸렸다. TensorFold는 4K 생성에서 더 빨랐고, tonyd FP8은 도구 평가가 187/192로 약간 높았다. [SGLang의 289.8 tok/s](https://forums.developer.nvidia.com/t/393000)는 8개 코딩 요청 합계다. [Spark Arena 코어](https://huggingface.co/sparkarena/Muse-Glimmer-1.5-30B-NVFP4-DFlash2-Vision-1M-FLARE/tree/34b62058302b424364882e4d2fb05ac7ad94646e)는 용량 절약용으로 채택했다. 코어 제작자의 0.7.8과 이 레시피의 Hyperflare 0.7.11은 다르다.

**Hy4.1 Flash.** 156B 본체와 64B Engram을 합한 220B 구성이다. [WarpGrid 팀의 0.12.1 측정](https://forums.developer.nvidia.com/t/393822)에서 단일 요청 평균 32.16, 코딩 요청 4개 합산 127.36 tok/s였다. 저비트 FITQ2로 Engram까지 메모리에 올린다. 최소 가용 메모리 100 GiB를 확인한다. [원본 INT4와 NVMe를 쓰는 vLLM](https://forums.developer.nvidia.com/t/393485)과 정확도·스토리지 특성이 다르다.

## 검토한 다른 경로

| 후보 | 이번 판단 |
|---|---|
| [DeepSeek V4.1 Flash 1214 단일 기기](https://forums.developer.nvidia.com/t/392718) · [MiaAI](https://github.com/MiaAI-Lab/DeepSeek-V4.1-Flash-1214-One-DGX-Spark) | 약 106 GiB와 디스크 여유 330 GB가 필요한 경로, 부팅·메모리 설정을 바꾸는 경로가 있다. 평소 데스크톱과 함께 쓰기 어려워 제외했다. |
| [GLM 5.3 Flash TensorFold](https://forums.developer.nvidia.com/t/393122) · [GLM 5.4](https://forums.developer.nvidia.com/t/393484) | 5.3은 111.7 GB 팩과 비전 변환 조건, 4개 요청 합산 저하를 확인했다. 5.4 NVFP4 사례는 8대였다. |
| [VeloGB10](https://forums.developer.nvidia.com/t/392112) · [Atlas](https://github.com/Atlas-Inf/sparkrun-recipes/tree/075274a7fdfd5f1423b5d92e982e64ed57e8075c/recipes/qwen4) · [DGPP](https://forums.developer.nvidia.com/t/392888) | Qwen4 비트 수와 초안 모델, 동시성에 따라 결과가 크게 다르다. 같은 모델 변형은 현재 세 가지 구성과 동일 과제를 비교한 뒤 확대한다. |
| [기존 Qwen3.8 Flash Next의 Basalt 비교](https://forums.developer.nvidia.com/t/393047) | 같은 모델에서도 기본 MTP가 DFlash2보다 빨랐다는 사례다. 최고 속도에는 별도 expert pruning이 쓰였다. 기존 설정의 대체 근거로 삼지 않았다. |
| [NVIDIA 단일 기기 목록](https://github.com/NVIDIA/local-ai-inference-recipes/tree/9ba35fd7c76e1fcd09456fdd51e3ee9cd85f2e85/models) | Nemotron, Gemma, Inkling 2 Mini 등도 CSV에 포함했다. 64 GB 전용 설정과 실험용 백엔드는 구분해 원본을 확인한다. |

## 조사 범위와 재검증

- [NVIDIA DGX Spark 포럼](https://forums.developer.nvidia.com/c/accelerated-computing/dgx-spark-gb10/719)의 최근 12페이지에서 고유 주제 360개를 확인하고 그중 관련 글 21개의 본문과 공개 댓글 표본을 검토했다. 마지막 활동일 기준 2026-11-07~12-27 UTC다. 전체 댓글이나 비공개 자료까지 포함한 전수 조사는 아니다.
- [설정 187개와 고정 원본 링크](recipe-catalog-2026-12-27.csv)는 eugr 45개, Spark Arena 55개, 커뮤니티 18개, Atlas 48개, NVIDIA Linux DGX Spark 21개다. 중복 변형과 다중 노드를 포함한다. 상속하는 YAML은 원본과 덮어쓴 노드 설정을 함께 확인했다.
- CSV의 `single-declared` 97개는 단일 노드 허용을 명시했다. `tp1` 19개는 노드 조건 없이 TP1을 선언했다. `cluster` 56개와 `tp>1` 15개는 해당 기본값으로 단일 Spark 후보에서 제외했다. 이 분류만으로 메모리 적합성이나 실제 기동을 보장할 수 없다.
- Bash 문법, Dockerfile 정적 검사, `lab` 메타데이터, Docker 대역을 사용한 기동·실패 경로와 Strata ARM64의 `launch --plan`을 확인했다. 이미지 빌드, 가중치 다운로드, GPU 추론, 한국어 품질과 속도 측정은 수행하지 않았다. 외부 수치를 `results/`에 넣지 않았다.
- 드라이버, 모델, 이미지, 초안 또는 문맥 한도를 바꾸면 다시 검사한다. 다음 실측에서는 같은 한국어 코드 수정과 문서 표 추출 과제로 도구 호출 성공·답변 완료·첫 토큰 시간·단독 생성 속도·동시 요청 합계를 각각 기록한다.
