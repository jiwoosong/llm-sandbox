---
type: Field Note
title: DGX Spark Model Candidates — 2026-08
description: 단일 DGX Spark에서 다음으로 검증할 serving recipe 후보 snapshot.
tags: [dgx-spark, serving, benchmark, recipe, snapshot]
timestamp: 2026-08-25
as_of: 2026-08-25
---

# DGX Spark Model Candidates — 2026-08

## Scope

- 대상: 단일 DGX Spark GB10, OpenAI-compatible serving
- 확인일: `2026-08-25`
- 기준: 실제 GB10 측정, 공식 실행 방법, tool calling, recipe 재현성
- 제외: 2-node 필수 구성, 큰 모델을 단순히 적재한 사례, 다른 GPU의 속도만 있는 구성
- 목적: 외부 순위를 확정하는 것이 아니라 이 저장소에서 비교할 후보를 좁히는 것
- 현재 Qwen3.8 recipe: planned dense reference. Local SGLang quality benchmark는 아직 없음

## Evidence Labels

- **A**: 공식 DGX Spark 구성과 단일 GB10 측정이 모두 있음
- **B**: 공식 checkpoint/config가 있고 단일 GB10 커뮤니티 측정이 있음
- **C**: 실행 가능성은 확인됐으나 GB10 속도 검증이 부족함

서로 다른 `ISL/OSL`, context depth, concurrency, runtime의 tok/s는 직접 비교하지 않는다.
Single-stream decode와 aggregate throughput도 별도 지표로 취급한다.

## Recommended Recipe Queue

| 단계 | Proposed recipe | 용도 | Runtime / format | 근거 | 판단 |
|---|---|---|---|---|---|
| P0 | `nemotron35-lightning-vllm-nvfp4-dspark` | 빠른 text agent, 긴 context, 여러 worker | vLLM 0.27.1 / NVFP4 + DSpark | A | 가장 먼저 추가할 후보 |
| P0 | `gpt-oss-20b-llamacpp-mxfp4` | 작고 빠른 tool-agent 기준점 | llama.cpp / MXFP4 | A | Smoke-test recipe 추가; local boot·tool-eval 대기 |
| P0 | `qwen36-35b-a3b-vllm-fp8-mtp` | agent/tool quality 기준점 | vLLM / FP8 + MTP | B | NVFP4의 tool regression을 판별할 control |
| P0-exp | `qwen36-35b-a3b-vllm-nvfp4-mtp` | Qwen 계열 저지연 후보 | vLLM 0.25 / mixed NVFP4-FP8 + MTP3 | B | Recipe 추가; local boot·tool-eval 대기 |
| P0-exp | `qwen35-122b-a10b-vllm-int4fp8-dflash` | 대형 agent/tool quality tier | patched vLLM 0.23 / INT4+FP8 hybrid + DFlash12 | B | Recipe 추가; structured workload 우선 검증 |
| Planned reference | `qwen38-27b-sglang-nvfp4` | Dense multimodal·agent 품질 비교 | SGLang / NVFP4 + in-checkpoint MTP | B | Local quality benchmark 후 기준군 승격 |
| P1-exp | `deepseek-v4-flash-0731-ds4` | 고품질 text reasoning, deep context | Custom `ds4` CUDA / asymmetric 2-bit GGUF + DSpark | B | 단일 Spark serving 재현됨; custom engine pin·검증 필요 |
| P1 | `ornith15-vllm-nvfp4-mtp` | coding agent 비교군 | vLLM / NVFP4 + MTP | B | 공개 품질은 높지만 독립 검증이 적음 |
| P1 | `gemma4-26b-a4b-vllm` | multimodal/tool MoE 비교군 | vLLM / NVFP4 | B | dense 31B보다 Spark에 적합한 형상 |
| P1 | `gpt-oss-120b-llamacpp-mxfp4` | 128GB를 활용하는 quality tier | llama.cpp / MXFP4 | A | Smoke-test recipe 추가; local boot·tool-eval 대기 |

## Why These Candidates

### Nemotron 3.5 Lightning 30B-A3B

- 30B total / 3B active hybrid MoE, 최대 1M context
- NVIDIA 공식 DGX Spark 구성: Marlin W4A16, FP8 KV, FlashInfer Mamba, DSpark `n=3`
- [독립 단일 Spark 측정](https://dev.classmethod.jp/articles/dgx-spark-nemotron-3-5-lightning-first-touch/), output 256 / temperature 0:
  - target only: C1 `79.59 tok/s`, C8 aggregate `331.97 tok/s`
  - DSpark: C1 `115.75 tok/s`, C8 aggregate `421.85 tok/s`
- vLLM과 SGLang DSpark를 같은 조건으로 비교했을 때 C1은 비슷하고 C8 aggregate는 vLLM이 높았음
- 공개 agent 품질은 Qwen3.6보다 낮은 항목이 있으므로 fast worker tier로 먼저 평가

Recipe 작성 시 커뮤니티 SparkRun 값보다 [공식 모델 카드](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4)의 DGX Spark command를 기준으로 한다. 특히 `gpu-memory-utilization=0.85`, DSpark `num_speculative_tokens=3`을 먼저 보존한다.

### GPT-OSS 20B

- 21B total / 약 3.6B active, 131,072 context, native function calling과 structured output
- [NVIDIA 단일 Spark llama.cpp 측정](https://developer.nvidia.com/blog/?p=107650), `ISL/OSL=2048/128`, batch 1:
  - prefill `3670.42 tok/s`
  - decode `82.74 tok/s`
- [llama.cpp maintainer의 짧은 `tg32` 측정](https://github.com/ggml-org/llama.cpp/blob/master/benches/dgx-spark/dgx-spark.md)도 약 `83 tok/s`
- image와 llama.cpp commit을 고정한 뒤 이 저장소의 공통 profile로 다시 측정
- Harmony format과 tool response를 반드시 tool-eval로 확인

### Qwen3.6 35B-A3B

- 35B total / 3B active, 262K context, multimodal·reasoning·tool calling
- NVIDIA ModelOpt NVFP4/Marlin은 [공식 vLLM recipe](https://recipes.vllm.ai/Qwen/Qwen3.6-35B-A3B)의 재현성 높은 baseline
- 현재 fast recipe는 [Unsloth mixed-precision checkpoint](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-NVFP4-Fast)와 공식 vLLM `0.25.0` ARM64 image를 사용
- [단일 GB10 runbook](https://github.com/NNNtrance/Qwen3.6-35B-A3B-NVFP4-Fast-DGX-Spark) 측정, ISL 2048 / OSL 512 / temperature 0:
  - C1 `91.5 tok/s`, mean TTFT `320 ms`
  - C16 aggregate `370.8 tok/s`, mean TTFT `1,897 ms`
- target MoE만 FlashInfer B12X로 실행하고 FP8/GDN layer의 backend 선택은 vLLM에 맡김
- MTP3는 안정성 sweep에서 선택; MTP4는 concurrent load에서 illegal-memory-access가 발생
- NVIDIA ModelOpt NVFP4의 복잡한 tool schema 회귀 보고가 있으므로 다음 두 recipe를 함께 비교
  - FP8: quality/tool control
  - mixed NVFP4-FP8 Fast: speed candidate
- `tool-eval-bench`를 통과한 format만 운영 기본값으로 선택
- Recipe 추가: `2026-08-25`; local build, boot, tool-eval은 아직 수행하지 않음

### Qwen3.8 27B Planned Reference

- 현재 저장소의 dense multimodal·tool quality 기준 후보; local SGLang benchmark는 아직 없음
- SGLang cookbook가 DGX Spark 기동 조합을 제공
- [08-24 cross-stack study](https://forums.developer.nvidia.com/t/comprehensive-qwen3-8-27b-study-on-dgx-sparks-quantization-speculative-decoding-and-tp-dp-scaling/381102): single-Spark C1에서 vLLM NVFP4+MTP `18.5`, SGLang NVFP4+DSpark `36.6 tok/s`
- Reply 3 DFlash2 `56.6 tok/s`는 C1-tuned 결과이며 C4부터 TTFT pass 실패; general default가 아닌 별도 실험 후보
- Release-day tokenizer truncation 사례가 있었으므로 model revision과 long-context smoke test가 중요
- 새 speculative variant는 현재 in-checkpoint MTP/no-spec과 동일 profile로 비교
- DSpark variant `qwen38-27b-sglang-nvfp4-dspark` 추가; local validation 전이며 공개 GDN state-drift 이슈 때문에 experimental로 유지

### Qwen3.5 122B-A10B

- 선택한 stack: `bleysg/Qwen3.5-122B-A10B-int4-fp8-hybrid` + `z-lab/Qwen3.5-122B-A10B-DFlash`
- 단일 DGX Spark용 [Entrpi runbook](https://github.com/Entrpi/qwen3.5-122B-A10B-on-spark/tree/a77cbdab26956ef6ac9cdca544e5fb9ec1f3bb2a)을 기준으로 image, model, draft revision과 runtime patch 5개를 고정
- Dense profile: DFlash `n=12`, `gpu-memory-utilization=0.82`, 262K context, max sequences 3, prefix cache, `qwen3_xml` tool parser
- Upstream 측정: no-spec dense 약 `36 tok/s`, 고정 prompt benchmark 약 `59 tok/s`, structured agent turn median 약 `81 tok/s`
- [Forum DFlash 결과](https://forums.developer.nvidia.com/t/dflash-for-qwen3-5-122b-a10b-80-tok-s-on-1x-spark/374328?page=3)는 code/JSON에서 큰 이득을 보이지만 prose·sampling·context에 따라 이득이 작거나 없어 workload-specific optimization으로 취급
- Official NVFP4 checkpoint보다 이 구성을 선택한 이유: 현재 단일 GB10 공개 측정에서 hybrid INT4+FP8와 DFlash 조합이 더 빠른 agent/tool 경로를 제공
- 위험: official vLLM release가 아닌 AEON image와 version-specific monkey patch에 의존. Image/runtime 변경 시 patch anchor와 tool quality를 모두 재검증
- Recipe 추가: `2026-08-25`; ARM64 image manifest·shell·metadata만 검증. Image build, model boot, local benchmark는 미실행

### DeepSeek V4 Flash 0731

- [공식 checkpoint](https://huggingface.co/deepseek-ai/DeepSeek-V4-Flash-0731)를 community `ds4` CUDA fork와 비대칭 2-bit GGUF로 serving
- 단일 Spark footprint: base 약 `81 GiB` + DSpark drafter 약 `6.5 GiB`; 설치 artifact 포함 약 `94 GB`
- [독립 재현](https://github.com/emiluzelac/deepseek-v4-flash-0731-on-one-dgx-spark):
  - Single-request generation 약 `23–37 tok/s`
  - 12 concurrent aggregate 약 `59.7 tok/s`
  - 약 127K prompt 처리, OpenAI-compatible chat, forced tool call 확인
- [Engine maintainer 측정](https://github.com/Entrpi/ds4-on-spark): prefill 약 `960–1,010 tok/s`, plain decode 약 `18–20 tok/s`, DSpark 9-workload 평균 `27.7 tok/s`
- 역할: Qwen3.8보다 빠른 worker가 아니라 text-only deep reasoning 대안
- 제약: 표준 vLLM/SGLang recipe가 아니며 빠르게 변하는 custom engine, repack artifact, drafter 조합에 의존
- Recipe화 시 one-line installer를 직접 실행하지 않고 installer, engine, model, drafter revision을 각각 pin

### Purpose-specific Comparisons

- Ornith 1.5 35B-A3B: [SparkBench](https://sparkbench.dev/) 4K `70.8 tok/s`; coding/agent 품질은 publisher-reported이므로 P1
- Gemma 4 26B-A4B: [community single Spark vLLM 측정](https://github.com/kelnei/vllm-gemma4) C1 `46.3 tok/s`, C8 aggregate `211 tok/s`; DFlash는 C1에 이득이 있으나 aggregate 이득은 작았음
- GPT-OSS 120B: [llama.cpp maintainer 측정](https://github.com/ggml-org/llama.cpp/blob/master/benches/dgx-spark/dgx-spark.md) `tg32` 약 `59 tok/s`; 128GB quality tier의 비용을 재는 비교군

## Experimental Watchlist

### Muse Glimmer 30B GGUF + DFlash

- 16.8GB 또는 19.7GB text weight, vision projector 약 1.4GB, draft 약 1.6GB
- native tools, multimodal, failure recovery가 강한 신규 dense 후보
- 공식 DFlash 수치 `74.9 → 233.4 tok/s`는 RTX 5090 결과이며 Spark 결과가 아님
- llama.cpp `b10353+`, `--jinja`, exact GGUF 선택이 필요
- GB10 baseline과 DFlash를 직접 측정하기 전에는 fast recipe로 분류하지 않음

### DiffusionGemma 26B-A4B

- 긴 출력과 batch generation 실험 후보
- fixed token canvas 때문에 짧은 응답의 tok/s와 일반 autoregressive 모델의 tok/s가 같은 의미가 아님
- interactive agent 기본값이 아니라 별도 benchmark profile 대상

### Not Prioritized

- Qwen3-Coder-Next: community 속도는 좋지만 tool-call 실패 사례가 있어 보류
- Nemotron 3 Super 120B: 빠른 기본 모델보다 128GB quality tier에 가까워 후순위
- 2-node 전용 MiniMax, Step, DeepSeek recipe: 현재 단일 Spark 범위에서 제외

## Project Gate

세부 artifact와 metric 해석은 [Benchmark Data](../benchmark-data.md)를 따른다.

각 후보는 다음 순서로 평가한다.

1. Upstream image/tag, model revision, draft revision을 pin
2. Base와 speculative recipe를 분리
3. `./lab build`, `up`, `status`를 독립 검증
4. 공통 `tool-agent`, `speed-interactive`, `speed-document` profile로 capability와 latency/throughput 기록
5. Long-context profile은 별도 실행; 공통 short profile 결과와 섞지 않음
6. Single tool, parallel tool, multi-turn tool result, reasoning on/off 확인
7. 품질과 속도가 모두 통과한 recipe만 운영 후보로 유지

Speculative decoding은 workload와 concurrency에 따라 느려질 수 있다. 같은 model/runtime에서 base와 동일 조건으로 비교한다.

## Revalidation Triggers

- Runtime image, model/draft revision, parser 또는 chat template 변경
- Quantization format, KV dtype, context, concurrency 변경
- 다른 benchmark harness의 숫자를 현재 결과와 비교할 때
- Community recipe를 import할 때: trust 설정은 성능·안정성 검증 등급이 아님

## Sources

| Source | Evidence type | Date |
|---|---|---|
| [Nemotron 3.5 Lightning NVFP4 card](https://huggingface.co/nvidia/NVIDIA-Nemotron-3.5-Lightning-30B-A3B-NVFP4) | NVIDIA model card | checked 2026-08-24 |
| [Nemotron single-Spark measurements](https://dev.classmethod.jp/articles/dgx-spark-nemotron-3-5-lightning-first-touch/) | Third-party measurement | checked 2026-08-24 |
| [Qwen3.6 NVFP4 card](https://huggingface.co/nvidia/Qwen3.6-35B-A3B-NVFP4) | NVIDIA model card | checked 2026-08-24 |
| [Qwen3.6 official vLLM recipe](https://recipes.vllm.ai/Qwen/Qwen3.6-35B-A3B) | vLLM official recipe | checked 2026-08-25 |
| [Qwen3.6 NVFP4 Fast card](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-NVFP4-Fast) | Community model card | checked 2026-08-25 |
| [Qwen3.6 NVFP4 Fast GB10 runbook](https://github.com/NNNtrance/Qwen3.6-35B-A3B-NVFP4-Fast-DGX-Spark) | Community recipe/measurement | commit `b96570a`, checked 2026-08-25 |
| [Qwen3.5 122B single-Spark runbook](https://github.com/Entrpi/qwen3.5-122B-A10B-on-spark) | Community recipe/measurement | commit `a77cbda`, checked 2026-08-25 |
| [Qwen3.5 122B DFlash forum thread](https://forums.developer.nvidia.com/t/dflash-for-qwen3-5-122b-a10b-80-tok-s-on-1x-spark/374328?page=3) | Community measurements/discussion | checked 2026-08-25 |
| [Qwen3.5 122B NVIDIA NVFP4 card](https://huggingface.co/nvidia/Qwen3.5-122B-A10B-NVFP4) | NVIDIA model card | checked 2026-08-25 |
| [SparkBench](https://sparkbench.dev/) | Community leaderboard/recipes | checked 2026-08-24 |
| [DGX Spark inference measurements](https://developer.nvidia.com/blog/?p=107650) | NVIDIA measurement | checked 2026-08-24 |
| [llama.cpp DGX Spark benchmark](https://github.com/ggml-org/llama.cpp/blob/master/benches/dgx-spark/dgx-spark.md) | Runtime maintainer benchmark | checked 2026-08-24 |
| [GPT-OSS 20B docs](https://developers.openai.com/api/docs/models/gpt-oss-20b) | Model publisher documentation | checked 2026-08-24 |
| [Gemma 4 vLLM measurements](https://github.com/kelnei/vllm-gemma4) | Community repo/measurement | checked 2026-08-24 |
| [Muse Glimmer GGUF card](https://huggingface.co/meta-models/Muse-Glimmer-30B-GGUF) | Model publisher card | checked 2026-08-24 |
| [Qwen NVFP4 tool-call issue](https://github.com/NVIDIA/dgx-spark-playbooks/issues/89) | Community issue report | checked 2026-08-24 |
| [Qwen3.8 vLLM/MTP discussion](https://forums.developer.nvidia.com/t/qwen3-8-27b-nvfp4-on-a-single-dgx-spark-up-to-1m-context-vllm-mtp-measurements/380244) | Community recipe/measurement | created 2026-08-15 |
| [Qwen3.8 SGLang/DSpark discussion](https://forums.developer.nvidia.com/t/qwen3-8-27b-at-34-38-tok-s-on-dgx-spark-open-source-one-command-setup-sglang-nvfp4-dspark/380257) | Community recipe/measurement | created 2026-08-15 |
| [Qwen3.8 cross-stack study](https://forums.developer.nvidia.com/t/comprehensive-qwen3-8-27b-study-on-dgx-sparks-quantization-speculative-decoding-and-tp-dp-scaling/381102) | Community cross-stack study | created 2026-08-24 |
| [DeepSeek V4 Flash 0731 card](https://huggingface.co/deepseek-ai/DeepSeek-V4-Flash-0731) | Model publisher card | checked 2026-08-24 |
| [`ds4-on-spark`](https://github.com/Entrpi/ds4-on-spark) | Engine maintainer recipe/measurement | checked 2026-08-24 |
| [Independent single-Spark reproduction](https://github.com/emiluzelac/deepseek-v4-flash-0731-on-one-dgx-spark) | Independent community reproduction | checked 2026-08-24 |

- 현재 추천 순서는 snapshot이며 새 image, model revision, 실제 benchmark에 따라 변경
