---
type: Field Note
title: DeepSeek V4 Flash 0731 on One DGX Spark
description: 공식 checkpoint와 단일 Spark community recipe의 경계와 검증 기준.
tags: [dgx-spark, deepseek-v4, speculative-decoding, vllm]
timestamp: 2026-09-01
---

# DeepSeek V4 Flash 0731 on One DGX Spark

## Conclusion

- 공식 `deepseek-ai/DeepSeek-V4-Flash-0731`을 stock vLLM/SGLang으로 단일 128GB Spark에 올리는 recipe는 아님
- 공식 repository: 304B parameters, 약 167GB. KV cache와 runtime memory 전에 checkpoint부터 단일 Spark memory를 초과
- 단일 Spark의 현재 recipe: `deepseek-v4-flash-0731-284b-a13b-vllm-exl3-k2-dspark`
- Runtime source: `tpurtell/deepseek-v4-flash-0731-exl3-k2-spark@9b2b1e3d…`
- 해당 recipe는 공식 runtime이 아닌 2-bpw EXL3 quant + patched vLLM/SparkInfer stack. Production 기준으로 보지 않음

## Official Boundary

- Model: `deepseek-ai/DeepSeek-V4-Flash-0731@9e165c30…`
- Target backbone: 284B total / 13B active; bundled DSpark module까지 포함한 Hugging Face 표시는 304B
- 공식 vLLM: integrated DSpark, `num_speculative_tokens=7`; 예시 hardware는 4×GB300
- 공식 SGLang: integrated `DSPARK`; 별도 draft model 경로 불필요
- 공식 single-Spark checkpoint, NVFP4 conversion, 검증 recipe는 확인되지 않음

## Single-Spark Recipe

| Item | Pinned value |
|---|---|
| Upstream recipe | `tpurtell/deepseek-v4-flash-0731-exl3-k2-spark` |
| Checkpoint | `wrldsuksgo2mars/DeepSeek-V4-Flash-0731-EXL3-K2-calibrated-v0@dff9afc6…` |
| Weight layout | 약 84GB, 43 target layers의 256 experts와 native DSpark blocks 유지 |
| Runtime | patched vLLM `30038602…` + SparkInfer `fefb9c5a…` |
| ARM64 image | `ghcr.io/tpurtell/deepseek-v4-flash-0731-exl3-k2-spark@sha256:bf383b32…` |
| Topology | TP1, one GB10 |
| Speculation | integrated K2 DSpark, 5 proposals |
| KV | custom `nvfp4_ds_mla` |
| Configured limit | 1,000,000 context; upstream physical pool 측정은 1,183,301 tokens |

- Upstream compose의 `:latest` 대신 검증 시점 ARM64 manifest digest를 고정
- Upstream prebuilt image를 thin Dockerfile의 base로 사용; patch stack을 이 저장소에 중복 vendoring하지 않음
- Inference 설정은 upstream single-Spark profile 유지. Host cache 경로, loopback publish, `llm-sandbox` network만 project convention으로 변경
- 1M은 server limit과 KV capacity 검증. 실제 semantic cold prefill은 252K, coherence record는 140K까지이므로 1M end-to-end quality로 해석하지 않음
- `build`: prebuilt runtime image pull + thin label layer. Patched vLLM을 local compile하지 않음
- 최초 `up`: 약 78.2GiB tensor checkpoint를 `HF_HOME`에 download. `down` 후에도 weight와 per-recipe runtime cache volume 유지
- Project estimate: compressed image 11.2GB와 unpacked layer/runtime cache까지 고려해 시작 전 130GB 이상 free disk 권장

## Reported Performance

- 모두 recipe 작성자 측정. NVIDIA/DeepSeek 공식 baseline이 아님
- Fixed PP2048/TG128: C1 `24.7 t/s`, C4 aggregate `31.7 t/s`
- Code-heavy 512-token completion set: C1 median `52.47 t/s`
- 252K cold prefill: `1,058.8 t/s`
- DSpark acceptance: workload에 따라 크게 달라짐
- `tool-eval-bench` author run: `92/100`; 2-bpw target의 full-weight 대조 품질을 증명하지는 않음

## Project Decision

- `deepseek-v4-flash-0731-284b-a13b-vllm-exl3-k2-dspark`를 experimental recipe로 추가
- 이름의 284B는 target backbone, 공식 Hugging Face의 304B 표시는 bundled draft 포함 artifact 기준
- Recipe는 full 256 experts K2 checkpoint와 integrated dSpark K5를 고정
- 최소 gate: DSpark on/off matched speed, tool/agent, instruction, reasoning, code, 128K context, 30분 soak
- 추론 반복·언어 혼입·tool stream·structured output을 별도 확인
- Local gate 통과 전에는 community experimental 상태로 유지

## Revalidation Triggers

- Official one-Spark quant/checkpoint 출시
- Stock vLLM/SGLang의 SM121 DeepSeek V4 지원 갱신
- Upstream recipe image, vLLM/SparkInfer commit, model revision 변경
- 2-bpw quant의 독립 quality/long-soak 결과 공개

## Sources

1. [DeepSeek official model card](https://huggingface.co/deepseek-ai/DeepSeek-V4-Flash-0731)
2. [SGLang DeepSeek V4 cookbook](https://docs.sglang.io/cookbook/autoregressive/DeepSeek/DeepSeek-V4)
3. [Pinned one-Spark EXL3 K2 recipe](https://github.com/tpurtell/deepseek-v4-flash-0731-exl3-k2-spark)
4. [Recipe validation record](https://github.com/tpurtell/deepseek-v4-flash-0731-exl3-k2-spark/blob/main/VALIDATION.md)
5. [NVIDIA forum result](https://forums.developer.nvidia.com/t/c1-1058pp-s-52-tg-s-on-1x-dgx-spark-on-deepseek-v4-flash-0731-full-256-experts/379863)
6. [Independent ds4 single-Spark reproduction](https://github.com/emiluzelac/deepseek-v4-flash-0731-on-one-dgx-spark)
