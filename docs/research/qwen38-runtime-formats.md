---
type: Research Note
title: Qwen3.8 Runtime and Model Formats
description: Bundled Qwen3.8 recipes의 checkpoint 형식, runtime 조건, cache 구조.
tags: [research, qwen3.8, serving, model-format, runtime]
timestamp: 2026-11-12
---

# Qwen3.8 Runtime and Model Formats

## Scope

- 최신 검토: 2026-11-12. 현재 목록 13종과 이전 Qwen 조사 기록을 구분. 변경하지 않은 baseline의 검증 시점은 개별 section 기준
- Configured: 현재 recipe와 Dockerfile에 고정된 값
- Upstream: 공식 문서 또는 model card가 명시한 사실
- Runtime benchmark가 없는 항목: 호환 가능성으로 단정하지 않고 재검증 대상으로 유지
- 최신 선택·측정 조건·적용 순서: [11/12 single-Spark snapshot](../dgx-spark/single-spark-2026-11-12.md)

## Current Recipe Matrix

| Recipe | Checkpoint / format | Runtime profile | Persistent model cache |
|---|---|---|---|
| `qwen38-flash-next-125b-a6b-vllm-salient` | NVIDIA NVFP4 `@fc694b54…`, upstream mixed precision | Salient 10/22 vLLM 0.32.1rc1.dev197, target FP8 KV, MTP BF16 KV, adaptive MTP, 262K | Host HF hub + PLE/compile volumes |
| `qwen38-flash-next-125b-a6b-vllm-blazux` | RadixArk Flash Next `@7b719225…`, 별도 FP8 hybrid snapshot | Blazux vLLM 0.31, BF16 KV, MTP2, 262K | Host `HF_HOME` + 기존 hybrid volume |
| `qwen38-flash-next-125b-a6b-vllm-eugr-fp4-local` | NVIDIA FP4-Local `@b9ce18a6…`, QAD + compressed scales | eugr 11/02 B12X, allocator cap, FP8 KV, MTP4, 262K | Host `HF_HOME` + 기존 B12X/compile volumes |
| `qwen38-flash-next-125b-a6b-vllm-blazux-mtp-fast` | NVIDIA NVFP4 `@fc694b54…`, 별도 FP8 hybrid snapshot | vLLM 0.33, MTP3 NVFP4 head, FP8 KV 13GiB, BF16 SSM, 500K YaRN | HF hub + 새 NVIDIA hybrid volume |
| `qwen38-27b-vllm-yuanlin2004-chisel` | Unsloth target `@f0b7c9e7…` + Chisel draft `@57697fc0…` | vLLM 0.31.1rc1 + Chisel replay8, DFlash10, 영어 draft vocab, text-only | Host HF + 독립 kernel volumes |
| `glm53-flash-320b-a18b-vllm-gitcommit90` | turboderp EXL3 `@51058cd5…` + incoai DFlash2 `@6cc6c481…` | General23, K5, FP8 KV, 262K/C4 | HF hub + 독립 kernel volumes |
| `nemotron35-bolt-74b-a9b-tensorfold-miaai` | NVIDIA mixed 24GB `@a326822a…` + LiLiCorr `@4c6a5613…` | Source-built TensorFold1.1.6/libbolt, BF16 KV, 262K/C16 | HF hub + 독립 CUDA cache |
| `qwen38-27b-sglang-lab-dflash2` | RadixArk target `@554ebba9…` + maurienne-ai NVFP4 drafter `@bd7a9342…` | Official SGLang v0.5.21에 로컬 설정, BF16 KV/SSM, draft16 | Host `HF_HOME` + 기존 tactic volume |
| `qwen38-27b-vllm-drowzeys` | `unsloth/Qwen3.8-27B-NVFP4@7d6f8d4d…`, mixed NVFP4 | drowzeys GB10 vLLM image, FP8 KV, MTP3 | Host `HF_HOME` bind |
| `qwen38-27b-llamacpp-lab-q4km` | `ggml-org/Qwen3.8-27B-GGUF@0669b986…`, GGUF Q4_K_M | llama.cpp, 65,536 ctx, Q8 K/V, text-only | `llama-cpp-cache` volume |
| `qwen36-35b-a3b-vllm-nnntrance` | `unsloth/Qwen3.6-35B-A3B-NVFP4-Fast@24ccf90e…` | NNNtrance runbook, FP8 KV, MTP, 262K | Host HF/runtime cache bind |
| `deepseek-v4-flash-0731-284b-a13b-vllm-miaai-reap216` | `0xSero/deepseek-v4-flash-0731-spark@22f28d32…`, REAP216, EXL3 K3 | MiaAI, DSpark K5, 384K, C1 | Host HF + 기존 models/runtime volumes |
| `gpt-oss-20b-llamacpp-lab-mxfp4` | `ggml-org/gpt-oss-20b-GGUF@ef9b12f2…`, MXFP4 | llama.cpp, 32K, C1, Harmony | `llm-sandbox-gpt-oss-20b` volume |

- Bundled base image: `linux/arm64`, GPU-enabled, digest-pinned. Bolt·Blazux는 pinned source build도 필요하며 compiler/package resolver의 완전 재현까지 보장하지 않음
- Host port publish: loopback only
- 11/12 추가·갱신 runtime: 이 host의 build·GPU boot·품질·속도 검증 대기
- 이전 FP8·DSpark·draft8·Flash Next SGLang·GPT-OSS 120B·Qwen3.5 122B recipe는 운영 목록에서 제거. 아래 dated finding과 과거 benchmark는 당시 구성으로 보존
- 이름 변경과 cache 이름은 별개. Volume 이름은 기존 값을 유지하며 현재 `recipe.sh`에서 확인

## Recipe Provenance

- `SOURCE`는 recipe 작성 주체, `SOURCE_URL`은 원본 recipe·guide. Runtime image와 weight 배포자는 별도 표시
- Salient·Blazux·eugr는 서로 다른 runtime·patch·weight 조합. Salient와 eugr 모두 NVIDIA weight를 사용하지만 checkpoint repository·loader가 다름
- Qwen 35B의 recipe 작성자는 NNNtrance, weight는 Unsloth. 공식 weight/image만으로 recipe를 official로 분류하지 않음
- 27B DFlash2는 공식 image·cookbook·community 설정을 조합한 local recipe. `official`은 실제 upstream-published recipe에만 사용
- `lab show <recipe>`에서 원본 URL·runtime image·model revision 확인. 이름이 바뀌어도 기존 hash·native run은 원래 구성의 기록

## Reusable Findings

### Quantization name is not a compatibility contract

- Qwen FP8: Transformers-format blockwise FP8, vLLM/SGLang 지원 명시
- RadixArk NVFP4: ModelOpt mixed W4A4, SGLang runtime 지원 명시
- Unsloth NVFP4: FP8 `lm_head` 조건 때문에 vLLM용 artifact로 안내
- 같은 `NVFP4` label이어도 checkpoint를 engine 사이에서 임의 교체하지 않음
- NVIDIA FP4-Local의 lossless compressed scale은 지정 B12X loader 필요. 기존 RadixArk hybrid converter·stock vLLM과 호환을 가정하지 않음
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

## 2026-09-01 SGLang Baseline Pins

- 확인일: 2026-09-01
- Image: cookbook tag `dev-qwen38-27b-dflash2`의 ARM64 manifest `088ce12e…`
- Cookbook source pin: SGLang `1cf2b8c5…`; image build는 `5f55db35…`, CUDA 13.0.3, FlashInfer 0.6.17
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
- DFlash2 공개 수치는 prompt와 concurrency에 따라 편차가 큼. 고정 길이 C1, code prompt, prose prompt를 같은 `generation t/s`로 합치지 않음

당시 MTP·DSpark·DFlash2 recipe는 speculative 경로와 운영 목적이 달랐음. 아래 세 구성은 현재 목록에서 제거했으며 역사적 비교로 보존.

| 항목 | 당시 MTP baseline | DSpark experimental | DFlash2 experimental |
|---|---|---|---|
| Speculation | In-checkpoint EAGLE/MTP + ReplaySSM | External DSpark, block 7 | External DFlash2, block 8 |
| Target | `RadixArk/Qwen3.8-27B-NVFP4@319f741c…` | Same target | Same target |
| Image | Pinned `088ce12e…` | Pinned `088ce12e…` | Pinned `088ce12e…` |
| SSM state | float32 | bfloat16 | float32 |
| Intended use | 현재 local 기준점 | forum DSpark 재현 | C1·coding speed challenger |

- 기존 recipe를 같은 configuration으로 간주하지 않음
- DFlash2 recipe는 local quality 기준점과 target revision·FP8 KV·float32 SSM·C4를 맞춰 speculative path의 효과를 비교하도록 구성
- Cookbook의 DGX Spark DFlash2 검증은 boot-and-serve 수준. 이 저장소의 속도·품질 검증을 대체하지 않음
- Community 고속 결과는 bfloat16 SSM, 낮은 memory fraction, autotune/CUDA graph patch를 함께 바꾸므로 현재 recipe에 일괄 반영하지 않음
- DSpark recipe는 forum의 compile/decode 설정을 보존하되, memory·prefill·image는 현재 cookbook의 DGX Spark 기준으로 갱신
- [SGLang #35150](https://github.com/sgl-project/sglang/issues/35150)의 GDN state-drift 보고가 열려 있으므로 production/default로 승격하지 않음
- DFlash2도 local build, boot, tool quality, long-context, C1/C4, speculation acceptance 재검증 전까지 experimental 상태 유지

## Revalidation Triggers

### 2026-09-07 pinned overlay notes

- 당시 구현 기록. Draft16 overlay는 10/18 공식 이미지 전환으로 제거; Flash Next legacy recipe는 목록에서 제거
- 세부 선택: [단일 Spark speculation snapshot](../dgx-spark/qwen38-speculation-2026-09-07.md).
- Draft16 image: `3c0abdf4…` base + `pangoleen@2c7c3821…`의 6 runtime files / 2 tests. Source archive SHA256를 Dockerfile에서 확인 후 적용. 기존 cookbook image와 별개.
- 해당 image의 alias resolver는 draft revision 없이 config를 읽는 경로가 있음. `up`에서 pinned snapshots 완료 후 exact local path를 전달하여 shared HF refs 변경 없이 offline 시작.
- Tactic cache는 runtime 성능에 영향을 줌. 같은 recipe hash라도 autotune 결과가 달라질 수 있으므로 boot/cache 조건을 함께 비교.
- Flash Next QSA는 `hashd1ve@4f425ca5…`의 merged KDA package 사용. 기존 PLE/fallback pin은 유지. KDA의 BF16/shape 계약 밖은 기존 fallback.
- Draft16 후보의 BF16 SSM과 Flash Next BF16 KV를 혼동하지 않음. 서로 다른 모델·커널의 제약.

### When to revalidate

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
12. [SGLang Qwen3.8 cookbook config source](https://github.com/sgl-project/sglang/blob/main/docs/src/snippets/configs/Qwen/qwen3.8-27b.jsx)
13. [DGX Spark DFlash2 verification contribution](https://github.com/sgl-project/sglang/issues/35860)
