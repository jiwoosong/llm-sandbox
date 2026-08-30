---
type: Concept Note
title: Low-Precision Inference and Quantization
description: Quantization error, block scaling, GEMM dataflow, NVFP4와 MXFP4의 수치·시스템적 차이.
tags: [concept, quantization, fp8, nvfp4, mxfp4, inference]
timestamp: 2026-08-24
---

# Low-Precision Inference and Quantization

## Scope

- 기초 표현 형식에서 시작해 quantization error와 GEMM dataflow까지 연결
- 관심 대상: local LLM inference에서 checkpoint format이 quality·memory·kernel에 미치는 영향
- 핵심 관점: `몇 bit인가`보다 `어떤 tensor를, 어떤 scale granularity로, 어떤 kernel에서 계산하는가`

## 개념 지도

Low-precision inference에는 서로 다른 네 결정이 들어간다.

1. Representation: 한 scalar를 FP16, FP8, FP4, INT4 중 무엇으로 표현하는가
2. Quantization scheme: tensor range를 scale·zero point·block으로 어떻게 mapping하는가
3. Compute path: operand를 어떤 dtype으로 읽고 어떤 precision으로 accumulate하는가
4. Runtime state: weight와 별개로 activation·KV cache·recurrent state를 어떤 dtype으로 둘 것인가

`NVFP4 model + FP8 KV`는 첫 번째 weight 표현과 네 번째 cache 표현을 따로 선택한 구성이다. Model 이름 하나로 전체 numerical path를 설명할 수 없다.

## Floating-point 표현의 출발점

Binary floating-point는 대략 다음 구조다.

```text
x = (-1)^sign · significand · 2^exponent
```

- Exponent bit: 표현할 수 있는 magnitude range
- Mantissa/fraction bit: 같은 exponent bin 안의 상대 resolution
- BF16: FP16보다 exponent가 넓고 mantissa가 짧음
- E4M3와 E5M2: 같은 8 bit 안에서 precision과 range를 다르게 배분
- E2M1: scalar 자체의 codebook이 매우 작아 shared scale 없이는 tensor 분포를 담기 어려움

| 형식 | Bit layout | Bytes/value | 주된 성격 |
|---|---:|---:|---|
| FP32 | E8M23 | 4 | Reference/accumulation |
| FP16 | E5M10 | 2 | 좁은 range, 높은 mantissa precision |
| BF16 | E8M7 | 2 | FP32에 가까운 range |
| FP8 | E4M3 또는 E5M2 | 1 | Scale을 전제로 한 low precision |
| FP4 | E2M1 | 0.5 | Microscaling을 포함해야 실용적 |

여기서 `0.5 bytes`는 payload만 센 값이다. Block scale, padding, metadata 때문에 checkpoint의 effective bits/weight는 더 크다.

## Quantization pipeline

일반적인 path:

```text
high-precision tensor
  → range/statistics 측정
  → scale과 clipping rule 결정
  → narrow codebook으로 rounding
  → packed tensor + scale metadata 저장
  → kernel에서 dequantize 또는 block-scaled GEMM
```

- PTQ: 학습 완료 후 calibration/optimization으로 변환
- QAT: forward에 quantization noise를 노출하며 학습
- Native low-precision training/post-training: 처음부터 특정 hardware format과 scale contract를 목표로 최적화

같은 E2M1 payload라도 이 pipeline이 다르면 checkpoint quality와 kernel compatibility가 달라진다.

## Quantization을 perturbation으로 보기

Symmetric uniform quantizer의 단순 모델:

```text
Q_s(x) = s · clip(round(x / s), -Qmax, Qmax)
e(x)   = Q_s(x) - x
```

Clipping이 없고 bin 안의 값이 균일하다는 강한 가정 아래 quantization error는 다음 근사를 갖는다.

```text
|e| ≤ Δ/2
Var[e] ≈ Δ²/12
Δ = amax / Qmax
```

중요한 부분은 `Δ`가 bit 수만 아니라 scale을 공유하는 집합의 `amax`에 의해 결정된다는 점이다.

- Per-tensor scaling: 한 outlier가 tensor 전체 resolution을 악화
- Per-channel scaling: channel 간 range 차이를 분리
- Per-block scaling: local outlier의 영향 범위를 block 안으로 제한
- Block 축소: 평균 error 감소, scale metadata와 kernel/layout 비용 증가

Heavy-tailed activation에서는 Gaussian noise model보다 clipping과 hot-channel error가 지배적일 수 있다. `MSE가 작다`와 downstream token distribution이 보존된다는 것도 동치가 아니다.

## GEMM error가 전파되는 방식

Linear layer `Y = XW`에서 quantized operand를 다음처럼 두자.

```text
Xq = X + Ex
Wq = W + Ew
```

출력 오차:

```text
Yq - Y = X Ew + Ex W + Ex Ew
```

해석:

- Weight-only quantization: 주로 `X Ew`
- Weight-activation quantization: `Ex W`와 2차 교차항까지 추가
- Activation outlier: `Ex W`가 output channel 전체로 증폭될 수 있음
- 깊은 network: layer마다 생긴 perturbation이 normalization, residual, gating을 거쳐 누적

그래서 W4A16은 상대적으로 안정적이고 W4A4는 scale 설계, outlier 처리, accumulator precision이 더 중요하다.

### Accumulation precision

Operand precision과 accumulator precision은 분리된다.

```text
FP4 × FP4 → FP16/FP32 accumulation → BF16/FP16 output
```

- 좁은 operand: memory traffic과 tensor-core throughput에 영향
- 넓은 accumulator: 긴 dot product의 rounding accumulation 억제
- Epilogue: bias, activation, residual add가 다른 precision에서 수행될 수 있음

`FP4 model`은 전체 inference graph가 4-bit arithmetic이라는 의미가 아니다.

## Storage format과 compute path

동일 checkpoint도 runtime에 따라 다른 dataflow를 사용할 수 있다.

### W4A16: weight-only path

```text
packed W4 ──load──> dequant/repack ──┐
                                    ├─ GEMM with BF16/FP16 X
BF16/FP16 X ────────────────────────┘
```

- Weight bandwidth 절감
- Activation은 high precision
- Marlin 계열 kernel이 대표적
- Low-concurrency decode에서 유리한 경우가 많음
- Dequantization과 scale load가 compute path에 포함

### W4A4: native weight-activation path

```text
X_high → block quantize X4 + scales
W4 + scales → native block-scaled tensor-core GEMM
accumulate high → output cast
```

- Weight와 activation traffic 감소
- Native FP4 tensor-core path가 있어야 의미가 큼
- Activation quantization overhead와 error 추가
- Prefill처럼 compute-bound인 구간에서도 theoretical throughput 이점을 얻을 가능성

Checkpoint의 `NVFP4` label만으로 W4A4 실행을 보장하지 않는다. Hardware architecture, CUDA primitive, runtime kernel, shape alignment이 모두 맞아야 한다.

## Roofline 관점

단일-request decode에서 dense model은 매 token마다 weight 대부분을 읽는다고 근사할 수 있다.

```text
FLOPs/token  ≈ 2P
Bytes/token  ≈ P · bw/8
Arithmetic intensity ≈ 16/bw  FLOP/byte
```

`P`는 parameter 수, `bw`는 weight bit 수다.

| Weight | 근사 arithmetic intensity |
|---|---:|
| BF16, 16 bit | 1 FLOP/byte |
| FP8, 8 bit | 2 FLOP/byte |
| FP4, 4 bit | 4 FLOP/byte |

이는 dequantization, KV access, MoE routing, cache hit를 제외한 하한 모델이다. 그래도 decode가 memory-bandwidth bound이고 quantization이 weight bytes를 줄이는 이유를 설명한다.

Batch `B`가 커지면 같은 weight tile이 여러 token에 재사용되어 intensity가 대략 `B`에 비례해 증가한다. 이때 compute, activation, scheduler가 병목으로 이동하므로 C1에서 좋은 quant가 C16 aggregate throughput에서도 같은 순위를 보장하지 않는다.

## Floating-point quantization의 grid

INT quantization은 일정한 step을 갖는 선형 grid에 가깝다. FP quantization은 exponent 구간마다 absolute spacing이 달라지는 logarithmic grid다.

- Exponent bit: representable dynamic range
- Mantissa bit: 각 exponent bin 내부의 상대 resolution
- FP8 E4M3: 상대 precision 쪽에 더 많은 bit
- FP8 E5M2: range 쪽에 더 많은 bit
- FP4 E2M1: element 자체의 range와 precision이 모두 매우 작아 microscale이 사실상 format의 일부

NVIDIA Transformer Engine encoding 기준:

| Element format | Max finite magnitude | 대표 역할 |
|---|---:|---|
| FP8 E4M3 | 448 | Forward operand, block scale |
| FP8 E5M2 | 57,344 | 더 넓은 range가 필요한 tensor |
| FP4 E2M1 | 6 | Fine-grained scale과 함께 사용 |

## Block scaling의 통계적 의미

한 block의 scale이 `max_i |x_i|`로 정해지면 typical value의 effective resolution은 다음 ratio에 좌우된다.

```text
outlier ratio = max_i |x_i| / median_i |x_i|
```

Block size가 작아지면 extreme value가 포함될 확률이 줄어 typical value에 더 촘촘한 code를 배정한다. 반대급부:

- Scale overhead 증가
- Tensor padding과 alignment 증가
- Scale load 및 swizzle 비용
- Rowwise/columnwise GEMM layout 간 일관성 문제

Block quantization은 단순 compression이 아니라 error locality와 hardware tile을 함께 설계하는 문제다.

## NVFP4

현재 serving 문맥에서 `NVFP`는 보통 `NVFP4`를 가리킨다. Element는 E2M1이지만 실제 tensor contract에는 2-level scaling이 포함된다.

```text
x_hat = x_e2m1 · s_block · s_global
```

- `x_e2m1`: 4-bit E2M1 value
- `s_block`: 16개 element가 공유하는 FP8 E4M3 scale
- `s_global`: tensor 전체의 FP32 scale

Transformer Engine의 대표 construction:

```text
s_global = global_amax / (448 · 6)
s_block  = (block_amax / 6) / s_global
```

### 왜 scale이 두 단계인가

- E4M3 local scale은 mantissa가 있어 E8M0보다 block range를 정밀하게 표현
- 하지만 E4M3 자체의 range가 제한됨
- FP32 global scale이 tensor 전체 magnitude를 먼저 normalize
- 결과적으로 E2M1은 block 내부, E4M3은 block 간, FP32는 tensor 전체 range를 담당

1D block의 nominal storage는 다음과 같다.

```text
4 bit/value + 8 bit scale / 16 values ≈ 4.5 bit/value
```

Global scale, padding, selective high-precision tensor는 별도다. Weight의 2D 16×16 scaling layout은 forward와 transpose 방향에서 일관된 quantized representation을 만들기 위한 설계다.

### NVFP4 training recipe가 format보다 큰 이유

NVFP4 pretraining은 E2M1 cast만으로 안정화되지 않는다.

- Random Hadamard Transform(RHT): norm을 보존하면서 hot-channel energy를 여러 coordinate로 분산
- 2D weight scaling: forward/backward의 row/column view 일관성 확보
- Stochastic rounding: gradient quantization의 systematic bias 완화
- Selective high precision: attention 또는 민감 layer의 error amplification 차단

Hadamard transform을 단순화하면:

```text
x' = Hx,  HᵀH = I
```

`||x'||₂ = ||x||₂`를 유지하면서 coordinate별 peak를 줄여 block `amax`가 typical value를 압도하는 현상을 완화한다. 이는 checkpoint inference quantization과 training-time NVFP4 recipe를 구분해야 하는 이유다.

## MXFP4

MXFP4는 OCP Microscaling specification의 concrete format이다.

```text
32 × FP4 E2M1 elements + 1 × E8M0 shared scale
```

- Block size: 32
- Scale: E8M0, 즉 mantissa 없는 power-of-two scale
- Nominal storage: `4 + 8/32 = 4.25 bit/value`
- Scale multiplication이 shift-like hardware path에 잘 맞음
- E8M0는 range는 넓지만 block magnitude를 power-of-two 단위로만 맞춤

GPT‑OSS의 MoE expert weight는 MXFP4를 고려해 post-training된 native artifact다. `4.25 bit/parameter`는 quantized MoE 부분의 표현 비용이며 attention, embedding, metadata를 포함한 model 전체 평균과 같지 않다.

## NVFP4와 MXFP4는 왜 호환되지 않나

| 축 | NVFP4 | MXFP4 |
|---|---|---|
| Element | E2M1 | E2M1 |
| Block | 16; weight는 2D variant | 32 |
| Block scale | E4M3 | E8M0 |
| Global scale | FP32 per tensor | 기본 format에는 없음 |
| Scale resolution | Mantissa 포함 | Power-of-two |
| Quantized storage | 1D 단순값 약 4.5 bit | 4.25 bit |
| Kernel contract | NVIDIA NVFP4 block scaling | OCP MX block scaling |

동일한 E2M1 payload라도 scale tensor의 dtype, stride, swizzle, decode equation이 다르다. Model loader와 GEMM kernel이 format-specific metadata를 이해해야 한다.

## GGUF Q4_K_M은 또 다른 계열

`Q4_K_M`의 `4`는 FP4 E2M1을 의미하지 않는다.

- GGUF: tensor와 architecture/tokenizer metadata를 담는 container
- K-quant: tensor block에 integer-like quantized values와 scale/min metadata 사용
- `M`: tensor 중요도에 따라 일부 tensor를 더 높은 precision으로 두는 mixed profile
- 실제 bits/weight는 nominal 4보다 큼

따라서 `Q4_K_M`, NVFP4, MXFP4는 모두 약 4-bit weight라는 공통점만 있고 numerical representation과 kernel은 별개다.

## LLM에서 민감한 경로

### Attention

Logit perturbation:

```text
S = QKᵀ / sqrt(d)
δS ≈ (δQ Kᵀ + Q δKᵀ + δQ δKᵀ) / sqrt(d)
```

Softmax는 logit gap이 작은 위치에서 작은 `δS`도 attention ordering을 바꿀 수 있다. KV cache quantization error는 이후 모든 decode step에서 재사용되므로 weight-only error와 성격이 다르다.

### MoE routing

- Router logit의 작은 perturbation이 top-k expert 경계를 넘으면 discrete routing이 변경
- Expert weight error보다 router decision error가 더 비연속적
- Total parameter 대부분이 expert에 있어 expert quantization의 memory 이득은 큼
- Router와 shared layer를 높은 precision으로 남기는 설계가 흔함

### LM head와 structured output

- Token 결정은 top logit 간 margin에 의존
- Quantization이 전체 perplexity를 거의 바꾸지 않아도 작은-margin token에서 argmax가 변경
- JSON/tool call은 token 하나의 오류가 syntax와 evaluation score 전체를 무너뜨릴 수 있음

Quality 검증을 perplexity 또는 일반 QA 하나로 끝내지 않는 이유다.

## Runtime에서 실제로 확인할 것

Checkpoint label 대신 다음 tuple을 비교한다.

```text
(weight format,
 activation path,
 accumulator dtype,
 KV dtype,
 kernel backend,
 GPU architecture,
 batch/concurrency)
```

필수 관찰:

- Loader log에 실제 selected quantization/kernel
- Native FP4 path인지 W4A16 fallback인지
- Quantized tensor 중 high-precision exception 목록
- KV cache dtype과 scale 방식
- C1 decode, long-prefill, target concurrency의 각 throughput
- Tool/structured-output score와 long-context regression

## 이 저장소의 mapping

| Recipe 계열 | Weight representation | Runtime에서 분리해 볼 축 |
|---|---|---|
| `qwen38-27b-*-fp8` | Blockwise FP8 checkpoint | FP8 KV, attention backend, MTP |
| `qwen38-27b-*-nvfp4` | Runtime별 NVFP4 artifact | Native W4A4 여부, W4A16 fallback, FP8 KV |
| `qwen38-27b-llamacpp-q4km` | GGUF Q4_K_M | K/V Q8_0, GPU offload kernel |
| `gpt-oss-*-llamacpp-mxfp4` | Native MXFP4 MoE weights in GGUF | MX kernel, unquantized tensors, cache dtype |

## Sources

1. [Pretraining Large Language Models with NVFP4](https://arxiv.org/abs/2509.25149)
2. [NVIDIA Transformer Engine: NVFP4](https://docs.nvidia.com/deeplearning/transformer-engine/user-guide/features/low_precision_training/nvfp4/nvfp4.html)
3. [NVIDIA Transformer Engine: FP8 block scaling](https://docs.nvidia.com/deeplearning/transformer-engine/user-guide/features/low_precision_training/fp8_blockwise_scaling/fp8_blockwise_scaling.html)
4. [OCP Microscaling Formats specification v1.0](https://www.opencompute.org/documents/ocp-microscaling-formats-mx-v1-0-spec-final-pdf)
5. [SmoothQuant](https://arxiv.org/abs/2211.10438)
6. [AWQ](https://arxiv.org/abs/2306.00978)
7. [OpenAI GPT‑OSS model card](https://cdn.openai.com/pdf/419b6906-9da6-406c-a19d-1bb078ac7637/oai_gpt-oss_model_card.pdf)
8. [llama.cpp quantization documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md)
9. [Runtime-specific Qwen3.8 formats](../research/qwen38-runtime-formats.md)
