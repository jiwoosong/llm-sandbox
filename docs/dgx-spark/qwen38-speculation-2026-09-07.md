---
type: Field Note
title: Qwen3.8 speculative decoding on one DGX Spark
description: 27B DFlash2 draft16 후보와 Flash Next MTP/QSA 개선의 채택 근거.
tags: [dgx-spark, qwen3.8, dflash2, mtp, sm121]
timestamp: 2026-09-07
---

# Qwen3.8 — 단일 DGX Spark 설정

- 확인일: 2026-09-07. 대상: GB10·128GB unified memory·단일 GPU.
- 기준: C1 응답 지연, C4 처리량, 문서·코드·tool 품질. 두 모델 동시 상주용 설정 아님.
- 공개 측정은 recipe 작성자의 재현 결과. 이 저장소의 동일 profile 재측정 전까지 최적 확정값이 아닌 후보.

## 선택

| 모델 | Recipe | 구성 | 적용 상태 |
|---|---|---|---|
| Qwen3.8 27B | `qwen38-27b-sglang-nvfp4-dflash2-draft16` | NVFP4 target + NVFP4 DFlash2, draft16, BF16 KV/SSM, memory 0.65, C4 | 신규 후보 |
| Qwen3.8 27B | `qwen38-27b-sglang-nvfp4-dflash2` | 기존 draft8, FP8 KV, FP32 SSM | 비교 기준 유지 |
| Qwen3.8 Flash Next 125B-A6B | `qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp` | NEXTN MTP 3 steps/4 tokens, BF16 KV, optimized SM121 QSA, memory 0.79, C4 | 커널 갱신 |

- MTP도 speculative decoding의 한 방식. 위 recipe에서는 DFlash2와 MTP 중 하나의 경로 사용.
- Draft 수 증가만으로 빨라지지 않음. 채택된 토큰 수 대비 draft/verify 비용이 결정적.
- C4는 scheduler 상한. 262K 요청 4개가 동시에 memory에 들어간다는 뜻은 아님.

## 27B: draft16 후보

- [작성자 recipe](https://github.com/pangoleen/qwen3.8-27b-dgx-spark-dflash2/tree/2c7c38216cea410497ae222dc58030c021b74bd7): 2026-09-02 재현, 09-03 commit 고정.
- 코드·thinking off·temperature 0·512 output·문맥별 4회, 두 boot: 약 64–78 tok/s, 일반 대화는 약 30 tok/s 보고. 같은 속도 지표로 일반화하지 않음.
- [NVFP4 drafter](https://huggingface.co/maurienne-ai/Qwen3.8-27B-DFlash2-NVFP4-RTNcal): draft weight read 비용 축소 후보.
- [SGLang PR 35496](https://github.com/sgl-project/sglang/pull/35496): quantized target lm_head의 selector를 draft CUDA graph에 포함. 패치가 빠지면 `kept eager (reason=quantized lm_head)` 로그 확인.
- 기존 draft8 대비 target revision·drafter·image·KV/SSM·memory fraction이 함께 변경됨. 순수 draft 길이 A/B가 아님.
- BF16 SSM은 FP32 SSM 기준점 대비 품질 재검증 필요. Speculative sampling의 이론적 losslessness가 dtype 변경까지 보장하지 않음.
- Upstream CPU pinning과 외부 tactic cache는 미이식. Host에 맞게 autotune 후 recipe별 volume에 보존.
- Thinking은 API 요청에서 선택; 공개 코드 속도를 재현하려면 thinking off 조건을 별도 맞출 것.

## Flash Next: MTP 유지, sparse decode 개선

- [기존 recipe의 갱신판](https://github.com/hashd1ve/qwen38-flash-next-one-dgx-spark/tree/4f425ca561f767997738e894ee578673e79b01b1), 2026-08-30 commit.
- [SGLang PR 36845](https://github.com/sgl-project/sglang/pull/36845): SM121 전용 BF16 tensor-core QSA kernel, FP32 accumulation, split-KV merge. 기존 correct Triton 경로보다 효율적인 sparse decode 제공.
- Kernel speedup은 전체 모델 token/s speedup과 다름. 특히 짧은 prompt만으로 긴 문맥 QSA 개선을 평가할 수 없음.
- 이 저장소는 KDA 경로의 shape/dtype 계약을 검사하고 기존 Triton fallback 유지. 기존 SM120 gate widening은 사용하지 않음.
- MTP 3 steps / draft4 / top-k1 / unquant head 유지. 현재 QSA ring은 draft4까지 지원.
- 작성자의 ring8 실험은 code 42.2→49.8 tok/s, prose 25.6→16.4 tok/s. 문서·기술지원도 사용하는 목적상 기본값으로 채택하지 않음.
- BF16 KV 유지: 현재 패치에 FP8 KV flag만 넣으면 dtype 계약 위반.
- NVMe PLE 47.7GiB는 그대로 사용. 이 변경은 weight·PLE 저장량 절감안이 아님.

## 다른 후보를 바로 채택하지 않은 이유

- [madeye vLLM single-Spark recipe](https://github.com/madeye/qwen38-flash-next-on-dgx-spark/tree/bd1915c375fe2fe4f2ea6e97537716d9ea9b2b18), 2026-09-06: NVIDIA checkpoint, staged PLE, MTP3, FP8 KV, 40-prompt median 43.5 tok/s 보고.
- 해당 결과는 다른 checkpoint·65,536 draft vocabulary·GPU clock 조건이며 prefix cache도 꺼져 있음. 현재 SGLang에 flag만 이식할 수 없고, 문서 반복 질의에서 TTFT 비교가 필요. 별도 runtime 후보로 보류.
- [llama.cpp 단일 Spark MTP sweep](https://github.com/Weschera/Qwen3.8-Flash-Next-1x-DGX-Spark): GGUF+MTP 대안. 현재 NVFP4와 양자화 및 runtime이 달라 단순 상위호환으로 교체하지 않음.

## 사용과 검증

```bash
# 둘 중 하나를 선택하여 순서대로 실행
NAME=qwen38-27b-sglang-nvfp4-dflash2-draft16
# NAME=qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp

./lab build "$NAME"
./lab up "$NAME"
docker logs -f "$NAME"    # Ctrl-C는 log follow만 종료
./lab status "$NAME"

./lab bench "$NAME" --profile speed-interactive
./lab bench "$NAME" --profile speed-document
./lab bench "$NAME" --profile tool-agent
./lab bench "$NAME" --profile reasoning
./lab report
./lab down "$NAME"
```

- 이미 실행 중인 같은 이름의 recipe 갱신: 먼저 `./lab down "$NAME"`. 다른 모델도 memory 확보 후 시험.
- Flash Next: Dockerfile이 바뀌었으므로 `build` 필요. Host 모델/PLE cache 유지.
- 새 27B: 최초 실행에 pinned target/drafter 다운로드 가능. `build`는 image/source만 준비.
- 성능 비교: 같은 prompt/output 길이·thinking·sampling·C1/C4·cache cold/warm 조건으로 최소 3회. C1 generation과 aggregate 구분.
- 품질: tool/reasoning 외에도 실제 문서 요약과 반복 긴 문맥 retrieval 확인. `speed-document`의 8K만으로 120K+ QSA 검증을 대신하지 않음.
- 검증 완료: Bash/recipe discovery, model revision·ARM64 manifest·archive checksum, 두 Dockerfile `--check`, 경량 테스트 35개.
- 설치된 Flash Next image의 기존 fallback을 역적용한 backend에 새 QSA 패치 적용·AST 검사 통과. Kernel GPU 수치 검증은 미수행.
- Image build·모델 다운로드·GPU inference·속도/품질 benchmark 미수행.

## 재검증 조건

- Image/overlay/model revision, KV/SSM dtype, draft budget 변경.
- FlashInfer/tactic cache 변경 후 boot 간 속도 변동.
- QSA kernel·PLE offload·prefix caching 수정 또는 새 DFlash2 checkpoint 공개.
- 한 달 내 재검토하되, 새 수치는 원래 workload와 날짜를 함께 기록.
