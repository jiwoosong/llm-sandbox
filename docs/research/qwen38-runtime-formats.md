---
type: Research Note
title: Qwen3.8 Runtime and Model Formats
description: Bundled Qwen3.8 recipes의 checkpoint 형식, runtime 조건, cache 구조.
tags: [research, qwen3.8, serving, model-format, runtime]
timestamp: 2026-08-26
---

# Qwen3.8 Runtime and Model Formats

## Scope

- 확인일: 2026-08-26
- Configured: 현재 recipe와 Dockerfile에 고정된 값
- Upstream: 공식 문서 또는 model card가 명시한 사실
- Runtime benchmark가 없는 항목: 호환 가능성으로 단정하지 않고 재검증 대상으로 유지
- Image는 digest로 고정되어 있으나 engine semver는 별도 기록되지 않음

## Current Recipe Matrix

| Recipe | Checkpoint / format | Runtime profile | Persistent model cache |
|---|---|---|---|
| `qwen38-27b-llamacpp-q4km` | `ggml-org/Qwen3.8-27B-GGUF@0669b986…`, GGUF Q4_K_M | llama.cpp, 65,536 ctx, Q8 K/V cache, text-only | `llama-cpp-cache` volume |
| `qwen38-27b-vllm-fp8` | `Qwen/Qwen3.8-27B-FP8@017b9c7a…`, blockwise FP8 | vLLM, 262,144 ctx, FP8 KV, MTP 3 | Host `HF_HOME` bind |
| `qwen38-27b-vllm-nvfp4` | `unsloth/Qwen3.8-27B-NVFP4@7d6f8d4d…`, mixed NVFP4 | Custom GB10 vLLM image, FP8 KV, MTP 3 | Host `HF_HOME` bind |
| `qwen38-27b-sglang-fp8` | `Qwen/Qwen3.8-27B-FP8@017b9c7a…`, blockwise FP8 | SGLang, FP8 KV, EAGLE/MTP | Host `HF_HOME` bind |
| `qwen38-27b-sglang-nvfp4` | `RadixArk/Qwen3.8-27B-NVFP4@319f741c…`, ModelOpt NVFP4 | SGLang, FP8 KV, EAGLE/MTP | Host `HF_HOME` bind |
| `qwen38-27b-sglang-nvfp4-dspark` | `RadixArk/Qwen3.8-27B-NVFP4@319f741c…` + DSpark draft `@85ef153b…` | SGLang, FP8 KV, external DSpark block 7; experimental | Host `HF_HOME` bind |

- Bundled image: `linux/arm64`, GPU-enabled, digest-pinned
- Host port publish: loopback only

## Reusable Findings

### Quantization name is not a compatibility contract

- Qwen FP8: Transformers-format blockwise FP8, vLLM/SGLang 지원 명시
- RadixArk NVFP4: ModelOpt mixed W4A4, SGLang runtime 지원 명시
- Unsloth NVFP4: FP8 `lm_head` 조건 때문에 vLLM용 artifact로 안내
- 같은 `NVFP4` label이어도 checkpoint를 engine 사이에서 임의 교체하지 않음
- GGUF Q4_K_M: 별도 format과 quantization; FP8/NVFP4 checkpoint와 같은 weight 형식이 아님

### Weight format and runtime cache precision are separate

- FP8, NVFP4, GGUF Q4_K_M: disk에 저장된 model weight 형식
- FP8 또는 Q8 KV cache: serving 중 attention state 형식
- 성능·memory·quality 비교 시 weight format과 KV cache dtype을 함께 기록
- SGLang hybrid GDN path는 KV cache 외 recurrent state slot도 사용

### MTP has engine-specific controls

- vLLM: `speculative_config`의 `method=mtp`, speculative token 수로 제어
- SGLang: EAGLE algorithm, step, top-k, draft-token flag로 in-checkpoint head 사용
- 같은 model feature라도 CLI contract와 scheduling이 다름
- Server boot만으로 speculation 효율을 판단하지 않고 acceptance와 throughput 측정

### Operating point is part of the recipe

- Native context capability와 recipe의 실제 context limit은 구분
- llama.cpp baseline: 65,536 context와 text-only `--no-mmproj`
- vLLM/SGLang recipe: 262,144 context를 설정
- Tool/reasoning parser: structured API output에 영향; engine별 provenance로 유지
- Stable client model ID: upstream repository ID 대신 `SERVED_MODEL` alias 사용

### Image, model and hardware form one compatibility unit

- Recipe content hash: repository 내부 configuration 변경 추적
- Model revision과 image digest: 외부 artifact 변경 고정
- Floating tag/branch: recipe hash가 같아도 실제 runtime 변경 가능
- Custom NVFP4 vLLM image의 SM121a 설정: image와 target GPU 조건을 분리해서 해석하지 않음

### Persistent storage is not runtime cache

- `down`: container/process 종료, RAM/VRAM의 KV·prefix·radix cache 해제
- Hugging Face bind cache, llama.cpp volume, Docker image/build cache: 별도 삭제 전까지 유지
- Weight cache 삭제 전: 다른 recipe와 process의 공유 여부 확인

## llama.cpp URL Loading Finding

- 적용 범위: 현재 recipe에 고정된 llama.cpp image build
- 증상: `--model-url`만 전달하면 router mode로 시작하고 `/v1/models`가 빈 목록 반환
- 현재 처리: persistent volume의 `--model MODEL_PATH`와 `--model-url MODEL_URL`을 함께 전달
- 최초 실행: 지정 path로 download; 이후 container 재생성: 같은 file 재사용
- Image update 시 model download와 router argument 동작 재검증

## Current SGLang DGX Spark Pins

- 확인일: 2026-08-26
- Image: cookbook tag `dev-qwen38-27b-dflash2`의 ARM64 manifest `088ce12e…`
- Image build: SGLang `5f55db35…`, CUDA 13.0.3, FlashInfer 0.6.17
- Static pool: `--mem-fraction-static 0.80`
- Prefill chunk: `--chunked-prefill-size 2048`
- Prefill CUDA graph: current cookbook 동작 사용; disable flag 없음
- 이유: 128GB unified pool에서 0.85는 OS 여유 부족으로 scheduler SIGTERM `-15`를 유발했고, cookbook의 48-cell 재검증은 0.80에서 모두 기동
- `--gpus all`: 이 host에서 동작 확인된 Docker/NVIDIA Toolkit 경로 유지; cookbook의 CDI 예시는 host runtime 구성에 따른 대안

Image 또는 cookbook commit 변경 시 동일 workload와 tool-call output을 다시 비교한다.

## 2026-08-24 Cross-Stack Study

[Forum study](https://forums.developer.nvidia.com/t/comprehensive-qwen3-8-27b-study-on-dgx-sparks-quantization-speculative-decoding-and-tp-dp-scaling/381102)는 1~4대 Spark에서 11개 구성을 비교했다.

- Workload: input 128, output 128, concurrency별 10회
- Pass 기준: TTFT `< 1s`, TPS `>= 15 tok/s`
- Harness: CordatusAI LLM Benchmark Tool; 이 저장소의 `tool-eval-bench` 결과와 직접 비교하지 않음

단일 Spark 결과:

| Stack | C1 TPS | Pass 범위 |
|---|---:|---|
| BF16, vLLM | 4.5 | 없음 |
| BF16 + MTP3, vLLM | 9.9 | 없음 |
| FP8, vLLM | 7.9 | 없음 |
| FP8 + MTP3, vLLM | 17.1 | C1~C4 |
| InferAct NVFP4, vLLM | 9.7 | 없음 |
| InferAct NVFP4 + MTP3, vLLM | 18.5 | C1~C8 |
| RadixArk NVFP4 + DSpark, SGLang | 36.6 | C1~C4 |

Multi-node SGLang + DSpark:

| Topology | C1 TPS | 최대 pass concurrency | 판단 |
|---|---:|---:|---|
| TP=2, 2 Sparks | 51.8 | C16 | 단일 group의 균형점 |
| TP=4, 4 Sparks | 77.3 | C16 | Low-concurrency 속도 우선 |
| TP=2 + DP=2, 4 Sparks | 54.6 | C32 | High-concurrency capacity 우선 |

- 같은 4대에서 TP=4는 C1, TP=2+DP=2는 C8 이후 우세
- DP 구성은 두 개의 TP=2 deployment와 SGLang Model Gateway round-robin을 사용
- `lab`에 router abstraction을 추가하지 않고 필요할 경우 별도 recipe가 upstream gateway lifecycle을 소유

해석:

- 같은 vLLM stack 안에서는 MTP가 BF16·FP8·NVFP4 모두 약 `1.9~2.2x` 개선
- Precision 축소만으로는 실제 kernel 효율을 설명할 수 없음. NVFP4 no-spec은 bandwidth-only ceiling보다 낮았음
- SGLang + DSpark가 single-Spark C1 최고였지만 checkpoint, engine, image, compiler, speculation이 함께 바뀐 비교
- SGLang C8 TTFT 급증은 `--cuda-graph-max-bs 4` 경계와 일치하지만 원인으로 분리 검증되지는 않음
- Reply 3의 DFlash2 C1 `56.6 tok/s`는 C1용 tuned result. C4 TTFT `3.938s`, C8 `10.598s`이며 exact recipe가 없어 현재 default 근거로 사용하지 않음

현재 MTP와 DSpark recipe는 speculative 경로와 운영 목적이 다르다.

| 항목 | Current MTP recipe | Current DSpark experimental recipe |
|---|---|---|
| Speculation | In-checkpoint EAGLE/MTP + ReplaySSM | External `RadixArk/Qwen3.8-27B-DSpark`, block 7 |
| Image | Pinned `088ce12e…` | Pinned `088ce12e…` |
| Memory fraction | `0.80` | `0.80` |
| CUDA graph / compile | Cookbook prefill graph + ReplaySSM | Graph max BS 4, Torch compile max BS 4 |
| Decode scheduler | 기본 | Continuous decode steps 2 |

- 기존 recipe를 같은 configuration으로 간주하지 않음
- DSpark는 `qwen38-27b-sglang-nvfp4-dspark`로 별도 추가; DFlash2는 아직 후보
- DSpark recipe는 forum의 compile/decode 설정을 보존하되, memory·prefill·image는 현재 cookbook의 DGX Spark 기준으로 갱신
- [SGLang #35150](https://github.com/sgl-project/sglang/issues/35150)의 GDN state-drift 보고가 열려 있으므로 production/default로 승격하지 않음
- Local build, boot, tool quality, long-context, C1/C4 재검증 전까지 experimental 상태 유지

## Revalidation Triggers

- Model revision, quantization artifact, image digest 변경
- Runtime model support matrix, parser, speculative decoding 변경
- Context, KV dtype, cache slot, container mount 변경
- llama.cpp model download/router behavior 변경

# Sources

1. [Qwen FP8 model card](https://huggingface.co/Qwen/Qwen3.8-27B-FP8)
2. [vLLM Qwen3.8 recipe](https://recipes.vllm.ai/Qwen/Qwen3.8-27B)
3. [SGLang Qwen3.8 cookbook](https://docs.sglang.io/cookbook/autoregressive/Qwen/Qwen3.8-27B)
4. [RadixArk NVFP4 model card](https://huggingface.co/RadixArk/Qwen3.8-27B-NVFP4)
5. [Unsloth NVFP4 model card](https://huggingface.co/unsloth/Qwen3.8-27B-NVFP4)
6. [ggml-org GGUF model card](https://huggingface.co/ggml-org/Qwen3.8-27B-GGUF)
7. [llama.cpp server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)
8. [Bundled recipes](../../recipes/)
9. [Qwen3.8 cross-stack DGX Spark study](https://forums.developer.nvidia.com/t/comprehensive-qwen3-8-27b-study-on-dgx-sparks-quantization-speculative-decoding-and-tp-dp-scaling/381102)
10. [Qwen3.8 SGLang + DSpark forum recipe](https://forums.developer.nvidia.com/t/qwen3-8-27b-at-34-38-tok-s-on-dgx-spark-open-source-one-command-setup-sglang-nvfp4-dspark/380257)
11. [SGLang Qwen3.8 DSpark GDN state-drift issue](https://github.com/sgl-project/sglang/issues/35150)
