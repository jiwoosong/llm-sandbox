---
type: Field Note
title: Flash Next Blazux Hybrid
description: 단일 Spark의 Flash Next 후보 선정과 Blazux hybrid 실행·검증.
tags: [dgx-spark, qwen3.8, vllm, multimodal]
timestamp: 2026-09-07
---

# Flash Next: Blazux hybrid

## 선택

- 대상: 단일 DGX Spark / GB10 128GB. 문서·코딩·도구 호출의 품질과 속도 균형 우선.
- Recipe: `qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp`
- 기존 SGLang recipe: 비교·복귀용으로 유지.
- 확인일: 2026-09-07. 외부 속도는 작성자 측 측정이며 동일 조건의 순위표가 아님.

| 후보 | 근거 | 판단 |
|---|---|---|
| 현재 SGLang | RadixArk NVFP4, 원본 PLE mmap, BF16 KV, NEXTN3/draft4 | 텍스트 기준선 유지 |
| llama.cpp | 8/27 IQ4_XS 약 25 t/s 후기; 9/2 Q4_K_XL+MTP code 47, prose 24 t/s | 긴 입력·Vision 실측 부족 |
| Azampatti SGLang | HashK R4, dense FP8, FP8 KV, NEXTN3, 200K, text-only | 속도 후보. 추가 변형 많음 |
| Madeye vLLM | NVIDIA NVFP4, MTP3, FP8 KV, prefix cache OFF | 별도 checkpoint/clock 조건. 반복 문서 질의 우선순위 낮음 |
| MiaAI Flash Next | Vision 명시, 큰 KV pool, 추가 압축 checkpoint | 후속 agent 품질 저하 후기는 주관적. 무손실로 간주하지 않음 |
| Blazux hybrid | 원본 PLE, BF16 KV, prefix-cache·deterministic top-k 수정 | 이번 채택 후보 |

- Blazux 작성자 결과: C1 생성 약 31 t/s, 일반 NVFP4 약 26 t/s. 17개 agent 시나리오 × 3회에서 양쪽 45/51.
- 포럼 Azampatti의 43 t/s: 짧은 입력의 completion tokens / 전체 요청 시간. 순수 decode·200K prefill 수치가 아님.
- Mia 후속 후기는 양자화나 FP8 KV가 품질 저하 원인임을 입증하지 않음.
- Vision smoke 통과와 실제 논문 도표/OCR 정확도 검증은 별개.

## 고정 구성

- Blazux source: `b76890d5a033dd00166c792393d39cf908f56034` (2026-09-05).
- Base image: `vllm/vllm-openai:qwen38-flash-next@sha256:fc120ece0a388cc0aa1caad4a9f1cd92113484ab7ec2fd0efadd62585be05bf8`.
- Model: `RadixArk/Qwen3.8-Flash-Next-NVFP4@7b719225242aacd3dbd3f9407468c2ee9a9d2594`.
- NVFP4 routed expert 유지, upstream converter로 GDN/QSA/shared expert 일부를 blockwise FP8 변환.
- PLE 원본 유지, BF16 KV (`auto`), MTP2, 262144 context, YaRN OFF, memory 0.80, max sequences 8.
- Prefix cache / deterministic top-k ON. FP8 M4 padding OFF.
- Vision 차단 flag 없음. 기능 검증 결과는 아래 참조.
- Upstream Dockerfile을 commit URL로 그대로 build한 뒤 converter와 준비 utility만 추가. Patch 자체는 재구현하지 않음.
- 원본 launcher의 무조건 container 삭제·public bind·restart policy는 사용하지 않음.
- Host API: `http://127.0.0.1:8004/v1`. Port override: `LAB_PORT=...`.
- Docker client: `http://qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp:8000/v1`.

## 실행

```bash
NAME=qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp

./lab build "$NAME"
# 다른 큰 모델은 먼저 ./lab down <recipe>
./lab up "$NAME"
docker logs -f "$NAME"
./lab status "$NAME"

# 서버 준비 후 synthetic image 2개와 MTP counter 확인
python3 "recipes/$NAME/smoke.py" http://127.0.0.1:8004/v1 "$NAME"

# Open WebUI container가 같은 Docker daemon에 있을 때
./lab connect open-webui
./lab show "$NAME"    # Docker URL을 Admin Settings > Connections에 등록

./lab down "$NAME"
```

- `up`: 고정 snapshot 확인/필요 파일 다운로드 → 최초 CPU hybrid 변환 → server 시작.
- `build`: image만 생성. Model 변환·GPU serving 없음.
- 최초 준비: CPU 변환 memory 상한 20GiB / 4 CPUs. 변환 실패 시 server 시작하지 않음.
- 이미 변환된 경우 재사용. 기본 image loader는 NVMe에서 수 분 이상 소요 가능.
- HF 원본과 hybrid volume을 server에 read-only mount.
- `down`: 준비 container와 server 종료, weight는 유지.

## 저장 공간

- 원본: 기존 HF cache 공유. 원본 model index/shard 덮어쓰기 없음.
- Hybrid: `qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp-weights` volume. 변환 shard만 추가 저장(작성자 예상 약 13GB).
- PLE: 별도 47.7GiB 파일 생성 없이 원본 safetensors mmap.
- Hybrid의 미변환 파일은 HF blob을 참조. 원본 HF model을 삭제하면 hybrid도 사용 불가.
- Runtime compiler cache: container writable layer. `down` 이후 다음 시작에서 재생성 가능.
- Upstream `.orig`는 image 내부 patch backup. Repository에 생성하지 않음.
- 이미지·HF 원본·volume 삭제는 실행 종료 후 각각 선택. 전체 cache prune 불필요.

## 검증

- 경량 tests: lifecycle 분리, loopback/network, MTP/KV 옵션, 원본 보존, 변환 실패·재사용.
- 경량 suite 46개 통과. ARM64 base manifest와 source/converter pin 확인.
- 실제 image build 완료·weight 변환·server 실행·Vision·MTP 검증은 미수행. 사용자가 별도로 실행할 단계.
- 종합 품질·speed benchmark는 별도 profile로 실행. Synthetic color test를 품질 점수로 사용하지 않음.

## 출처와 재검증

- [Blazux source](https://github.com/blazux/qwen3.8-Flash-DGX/tree/b76890d5a033dd00166c792393d39cf908f56034): maintainer 코드·자체 측정.
- [llama.cpp 초기 후기 94번](https://forums.developer.nvidia.com/t/qwen3-8-flash-next/381228?page=5), [MTP 후속 측정](https://github.com/Weschera/Qwen3.8-Flash-Next-1x-DGX-Spark): community.
- [Azampatti](https://github.com/azampatti/GB10-3.8-Flash-Next), [Madeye](https://github.com/madeye/qwen38-flash-next-on-dgx-spark): community 설정·측정.
- [MiaAI 원본](https://github.com/MiaAI-Lab/Qwen3.8-Flash-Next-Single-DGX-Spark), [9/5–6 후속 평가](https://forums.developer.nvidia.com/t/miaai-lab-new-qwen3-8-flash-next-nvfp4-recipe-for-1x-dgx-spark-1m-context-vision-video-37-tok-s-c1/382446): maintainer와 사용자 경험 구분.
- 재검증: source/image/model revision, converter, KV dtype, MTP, Vision 설정 변경 시. Same prompt/sampling/cache 조건으로 정확도·TTFT·MTP acceptance 비교.
