---
type: Field Note
title: DeepSeek V4 Flash 0731 — MiaAI on one Spark
description: K2 대체용 MiaAI 3-bpw REAP216 recipe의 구성과 실행 조건.
tags: [dgx-spark, deepseek-v4, miaai, exl3, dspark]
timestamp: 2026-09-07
---

# DeepSeek — MiaAI 단일 Spark

- 확인일: 2026-09-07. 이전 K2 recipe를 MiaAI 3-bit 구성으로 교체.
- Recipe: `deepseek-v4-flash-0731-284b-a13b-reap216-vllm-exl3-k3-dspark`.
- Model: `0xSero/deepseek-v4-flash-0731-spark@22f28d32…`.
- Image: `ghcr.io/0xsero/deepseek-v4-flash-0731-spark-sparkinfer@sha256:2e077489…`.
- MiaAI source: `fdcd538fbf95fb15b2d6850db9613d22b2c889b8`; archive SHA256 고정.

## 변경 의미

| 항목 | 이전 K2 | 현재 MiaAI |
|---|---|---|
| Expert 양자화 | 2 bpw | 3 bpw |
| MoE scope별 expert 수 | 256 | REAP로 216 유지 |
| 다운로드 weight | 약 84GB | 약 107GB |
| Speculation | native full-expert DSpark K5 | compact K64 draft + DSpark K5 |
| Context / 동시 요청 | 1M / 4 | 384K / 1 |
| Memory fraction | 0.85 | 0.94 |

- 3-bit 선택은 사용자 품질 우선 방향 반영. Expert pruning 영향까지 있어 원본 대비 품질 보존이나 K2 대비 우위를 단정하지 않음.
- 이름의 284B-A13B는 원본 backbone 규모. 실제 pruned 모델을 284B 그대로 유지했다고 해석하지 않음.
- MiaAI 작성자 보고: structured decode 44–47 t/s, 약 370K cold 요청 약 10분. 로컬 수치 아님.
- 기본 thinking=true/effort=max. 짧은 non-thinking 공개 속도와 직접 비교하지 않음.
- K2 benchmark를 새 모델 이름으로 바꾸지 않음. Weight/runtime이 달라 별도 provenance가 필요.

## 실행

```bash
NAME=deepseek-v4-flash-0731-284b-a13b-reap216-vllm-exl3-k3-dspark

# 다른 대형 모델을 내린 뒤 memory/disk 확인
free -h
df -h .
./lab build "$NAME"
./lab up "$NAME"
docker logs -f "$NAME"
./lab status "$NAME"

./lab bench "$NAME" --profile tool-agent
./lab bench "$NAME" --profile reasoning
./lab bench "$NAME" --profile speed-interactive
./lab bench "$NAME" --profile speed-document
./lab report
./lab down "$NAME"
```

- Host API: `http://127.0.0.1:8003/v1`. Docker URL은 `./lab show "$NAME"`에서 확인.
- 기존 K2 container가 다른 host에 남아 있다면 먼저 이름 확인 후 `docker rm -f deepseek-v4-flash-0731-284b-a13b-vllm-exl3-k2-dspark`. 모델 cache와 image는 유지됨.
- 첫 실행은 다운로드·TP1 변환·draft 생성 포함. 250–300GB 여유 공간 권장.
- Source weight와 TP1/draft가 별도 저장됨. `down` 후에도 HF cache와 두 Docker volume 유지.
- 전체 memory의 94%를 예산으로 사용. OS 보호 설정 변경이나 자동 재시작은 하지 않음. 여유가 부족하면 실행하지 않음.

## 구현과 재검증

- 필수 MiaAI backport를 image에 포함: coalescer, entrypoint, serve script, DSpark writer, SparkInfer prefill·MoE kernels.
- Host-network 대신 shared Docker bridge와 loopback publish. Tool-call dependency fix는 startup 대신 build에서 버전 고정.
- Build/boot·GPU 검증 전 상태. 기본 selftest는 실제 `up`에서 upstream 절차로 실행됨.
- Image/source/model/dependency 변경 시 boot, strict JSON/tool stream, DSpark acceptance, 반복 긴 문맥 검사 필요.
- 모델 관련 시행착오와 원래 K2 설정은 [2026-09-01 snapshot](deepseek-v4-flash-0731-2026-09-01.md)에 보존.

## Sources

- [MiaAI pinned recipe](https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark/tree/fdcd538fbf95fb15b2d6850db9613d22b2c889b8): community 실행 설정·패치·측정.
- [0xSero model card](https://huggingface.co/0xSero/deepseek-v4-flash-0731-spark): publisher의 REAP216·3-bpw·artifact 설명. MiaAI가 추가한 native KV 패치는 model card의 stock runtime과 구분.
- [이전 tpurtell recipe](https://github.com/tpurtell/deepseek-v4-flash-0731-exl3-k2-spark): K2 비교 배경.
