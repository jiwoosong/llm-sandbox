---
type: Concept Note
title: LLM Serving Memory and Throughput
description: Serving memory의 구성요소에서 KV/state scaling, roofline, batching과 multi-model interference까지.
tags: [concept, serving, memory, kv-cache, moe, roofline]
timestamp: 2026-08-24
---

# LLM Serving Memory and Throughput

## 이 문서의 흐름

1. Model을 serve할 때 무엇이 memory에 올라가는지
2. Context와 concurrency가 KV/state memory를 어떻게 키우는지
3. Prefill과 decode가 왜 다른 hardware bottleneck을 갖는지
4. Quantization, batching, speculation이 병목을 어떻게 이동시키는지
5. 여러 model을 동시에 올릴 때 무엇을 실제로 측정해야 하는지

## Memory의 네 층

Serving process의 memory를 다음 네 층으로 나누면 설정값을 해석하기 쉽다.

| 층 | 내용 | Scaling 변수 |
|---|---|---|
| Model-resident | Weight, embedding, quant scale, draft/vision model | Total parameter, weight format |
| Request state | KV cache, recurrent state, prefix/radix cache | Cached token, sequence/branch 수 |
| Execution | Activation, GEMM workspace, CUDA graph, allocator pool | Batch, prefill chunk, graph shape |
| Host/persistent | OS memory, page cache, downloaded weight, image/JIT cache | Process와 disk 운영 |

`down`은 앞의 세 층을 해제하지만 downloaded weight와 Docker/compiler cache는 지우지 않는다. Disk 정리는 [README](../../README.md#storage와-cache-정리)에서 다룬다.

## Weight memory: 첫 번째 하한

Dense tensor만 있다고 가정한 단순 하한:

```text
M_weight ≈ P_total · b_weight / 8
```

```text
27B BF16 ≈ 54 GB
27B FP8  ≈ 27 GB
27B FP4  ≈ 13.5 GB
```

실제 resident memory:

```text
M_model = M_quantized_weight
        + M_scale/metadata
        + M_high_precision_exceptions
        + M_repacked_weight
        + M_auxiliary_models
```

- Quant scale, zero/min metadata, block padding
- FP16/BF16로 남긴 embedding, `lm_head`, router
- Runtime kernel용 prepacked layout
- Vision encoder, projector
- External speculative draft

Checkpoint file bytes와 runtime resident delta가 다른 이유다.

## MoE: active parameter는 memory 크기가 아니다

Mixture-of-Experts layer:

```text
y_t = Σ_(e in TopK(router(x_t))) g_e(x_t) · Expert_e(x_t)
```

- `P_total`: 모든 expert를 포함한 checkpoint/resident footprint
- `P_active`: token 하나가 통과하는 selected expert의 compute 규모
- `35B-A3B`: 대략 35B를 보관하고 token당 약 3B 규모를 활성화한다는 뜻

MoE가 빠를 수 있는 이유는 resident weight가 작아서가 아니라 token당 실행하는 expert가 적어서다.

시스템적으로는 더 복잡하다.

- Low batch: expert별 token 수가 작아 GEMM shape가 비효율적
- High batch: 같은 expert로 routed된 token을 group해 utilization 개선 가능
- Expert weight가 cache보다 크면 selected expert를 계속 memory에서 읽어야 함
- Router perturbation이 top-k boundary를 바꾸면 compute path 자체가 달라짐
- Multi-GPU expert parallel은 all-to-all communication을 추가

`active parameter가 작다`만으로 C1 latency나 aggregate throughput을 예측하지 않는다.

## KV cache의 유도

Self-attention layer에서 이전 token의 K/V를 저장한다.

한 token, 한 layer의 cache element 수:

```text
K: n_kv_heads · head_dim
V: n_kv_heads · head_dim
```

전체 storage 근사:

```text
M_KV = N_cached_tokens
       · L_attn
       · 2
       · H_kv
       · D_head
       · b_KV
```

- `N_cached_tokens`: 모든 active/cached sequence의 token 합
- `L_attn`: full-attention layer 수
- `H_kv`: K/V head 수
- `D_head`: head dimension
- `b_KV`: element bytes

### MHA, GQA, MQA

- MHA: query head마다 K/V head 보유
- GQA: 여러 query head가 하나의 K/V head 공유
- MQA: K/V head 하나

Query head 수가 같아도 `H_kv`가 줄면 KV storage와 decode KV-read traffic이 감소한다.

### 수치 예

가상의 `L_attn=64`, `H_kv=8`, `D_head=128`, BF16 model:

```text
bytes/token = 64 · 2 · 8 · 128 · 2
            = 262,144 bytes
            = 256 KiB

32,768 cached tokens ≈ 8 GiB
```

FP8 KV는 payload를 대략 절반으로 줄이지만 scale, alignment, page metadata가 추가된다. Quality와 attention-kernel 지원도 별도 문제다.

## Context limit과 cache capacity는 다름

`max_model_len`은 한 sequence가 허용할 logical upper bound다. 실제 cache allocation 정책은 runtime마다 다르다.

- Demand paging: 실제 token에 맞춰 block 할당
- Static/pool reservation: available memory에서 KV block pool을 미리 구성
- CUDA graph: 특정 batch/context shape용 static buffer 확보
- Prefix cache: 종료 request의 KV block을 재사용 목적으로 유지

실제 request state는 다음에 가깝다.

```text
N_cached_tokens = Σ_request (prompt_tokens + generated_tokens retained)
```

Concurrency가 4라고 무조건 `4 × max_context`를 즉시 할당하는 것도 아니고, max context가 memory와 무관한 것도 아니다. Pool sizing과 admission control이 upper bound를 참고한다.

## Paged KV allocation

연속 KV buffer를 sequence별 최대 길이로 예약하면 두 종류의 낭비가 생긴다.

- Internal fragmentation: 예약한 sequence capacity 중 사용하지 않은 부분
- External fragmentation: free space 총량은 충분하지만 큰 연속 buffer를 만들 수 없음

PagedAttention 계열은 KV를 fixed-size block으로 나누고 logical token block을 physical block table에 mapping한다.

```text
logical blocks:   [0] [1] [2]
                    \   |  /
physical blocks: [17] [03] [41]
```

효과:

- Sequence growth에 따라 block 단위 할당
- 거의 마지막 block에서만 internal waste
- Prefix sharing 시 block reference 공유 가능
- Preemption/swap/copy-on-write 구현이 쉬워짐

비용:

- Block table lookup
- Block size에 따른 fragmentation/parallelism trade-off
- Beam/speculative branch의 reference count와 copy-on-write
- Cache eviction policy가 latency 분포에 영향

## Prefix/radix cache

공통 system prompt나 agent history를 여러 request가 공유하면 prefill 결과를 재사용할 수 있다.

- Hash block cache: token block 단위 lookup
- Radix tree: variable-length common prefix를 tree node로 관리
- Cache hit: prefill compute와 새 KV allocation 감소
- Cache retention: idle 시에도 KV/state pool 점유

Benchmark에서 구분할 것:

- Cold unique prompt
- Warm identical prefix
- Shared prefix + unique suffix
- Cache eviction 이후 재요청

Warm-prefix prefill token/s는 model의 raw prefill compute 성능이 아니라 cache lookup/reuse 성능을 포함한다.

## Recurrent/linear-attention state

SSM, GDN, linear attention은 전체 prefix K/V 대신 fixed-size state를 갱신한다.

```text
s_t = F(s_(t-1), x_t)
y_t = G(s_t, x_t)
```

장점:

- State size가 context length `T`에 선형 증가하지 않음
- Long context의 request-state memory 감소

하지만 state가 하나만 있으면 되는 것은 아니다.

```text
M_state ≈ N_state_slots · L_state · state_size · state_dtype
```

- Concurrent request마다 state
- Prefix/radix branch마다 snapshot 또는 replay point
- Speculative candidate branch의 tentative state
- Rejection rollback을 위한 extra slot

Hybrid model은 full-attention layer의 KV와 recurrent layer의 state를 둘 다 사용한다. `KV가 작다`와 `request state가 작다`는 동치가 아니다.

## Inference의 두 phase

### Prefill

Prompt token `T`개를 한 번에 처리한다.

- Linear layer: large `M×K × K×N` GEMM
- Attention score/value path: sequence 축 병렬 처리
- Arithmetic intensity가 높아 compute-bound가 되기 쉬움
- 긴 prompt는 KV/state materialization과 activation peak 증가
- 주요 metric: TTFT, prefill tok/s

Self-attention의 naive intermediate는 `O(T²)`이지만 FlashAttention은 attention matrix를 HBM에 materialize하지 않고 tiling/recomputation으로 HBM I/O를 줄인다. FLOP complexity 자체가 사라지는 것은 아니다.

### Decode

각 iteration에서 request당 새 token 하나를 처리한다.

- GEMM의 token dimension이 작음
- 큰 weight를 매 step 반복해서 읽음
- Attention은 누적 KV를 읽으므로 context 길이에 따라 traffic 증가
- Low concurrency에서는 memory-bandwidth bound가 되기 쉬움
- 주요 metric: TPOT, generation tok/s

## Decode roofline

Dense model의 한 generated token을 단순화하면:

```text
F_token ≈ 2P_active
B_weight ≈ P_active · b_weight/8
B_KV ≈ 2 · T_context · L_attn · H_kv · D_head · b_KV
```

Hardware upper bound:

```text
token/s ≤ min(
  peak_compute / F_token,
  memory_bandwidth / (B_weight + B_KV + B_other)
)
```

이 식이 설명하는 것:

- Weight quantization은 `B_weight` 감소
- KV quantization/GQA는 `B_KV` 감소
- Long context에서는 weight보다 KV traffic 비중이 커질 수 있음
- MoE는 `P_active` compute/read를 줄이지만 routing/kernel efficiency가 추가
- Speculation/batching은 한 번 읽은 weight를 여러 output 후보/request에 재사용

실제값은 cache hierarchy, fused kernel, dequant, sampling, synchronization 때문에 upper bound보다 낮다.

## Batch가 arithmetic intensity를 바꾸는 방식

Batch `B`의 decode GEMM에서 같은 weight tile을 여러 token vector에 사용한다.

```text
Approx. weight bytes per token ≈ M_weight / B
```

`B`가 증가하면 weight amortization으로 arithmetic intensity가 올라간다. 어느 지점부터:

- Compute throughput
- Activation read/write
- KV gather
- Expert imbalance
- Scheduler overhead

중 하나로 병목이 이동한다.

따라서 다음 metric은 서로 다른 목표다.

- C1 tok/s: 한 사용자의 decode latency
- Aggregate tok/s: 전체 server throughput
- Per-user tok/s at C8: batching 중 개인 체감 속도
- TTFT at load: queueing과 prefill interference 포함

## Continuous batching과 chunked prefill

Static batch는 가장 긴 request가 끝날 때까지 slot을 묶는다. Continuous batching은 decode iteration 경계에서 완료된 request를 빼고 새 request를 넣는다.

- GPU utilization 향상
- Sequence length가 다른 workload 처리
- Scheduler가 매 iteration batch와 KV block을 재구성

긴 prefill을 decode batch에 한 번에 넣으면 이미 생성 중인 request의 inter-token latency가 튈 수 있다. Chunked prefill은 prompt를 작은 chunk로 나눠 decode token과 섞는다.

Trade-off:

- 큰 chunk: prefill GEMM 효율, 높은 decode stall
- 작은 chunk: 낮은 stall, scheduling/kernel overhead 증가
- 최적 chunk: hardware, model architecture, target concurrency 의존

## Execution memory

Weight와 request state 외 peak를 만드는 항목:

- Prefill activation
- Attention/GEMM workspace
- Quantization repack/dequant buffer
- Logits와 sampling workspace
- NCCL/collective buffer
- JIT/compile workspace
- Allocator reserved pool과 fragmentation

Model이 idle boot에 성공했어도 long prompt에서 OOM이 나는 이유다. Peak는 workload shape와 함께 측정해야 한다.

## CUDA graph

CUDA graph는 반복 kernel launch sequence와 memory address를 capture한다.

장점:

- CPU launch overhead 감소
- Decode의 작은 kernel sequence에서 latency 안정화

비용:

- Captured shape별 static buffer
- 여러 batch size graph의 resident memory
- Unsupported shape의 eager fallback
- Dynamic control flow/speculation과 graph coverage 상호작용

`cuda-graph-max-bs`는 단순 speed switch가 아니라 capture memory와 fast-path batch 범위를 함께 정한다.

## Quantization이 병목을 이동시키는 방식

자세한 수치 형식은 [Low-Precision Inference](precision-and-quantization.md)를 참고한다.

- W4A16: weight traffic 감소, dequant compute 추가
- W4A4: activation traffic/compute도 감소, quantization overhead 추가
- FP8 KV: context-dependent KV traffic과 capacity 개선
- Weight가 충분히 작아지면 attention/KV/sampling이 새 bottleneck
- C1 decode speedup과 prefill speedup은 서로 다름

`weight bytes 1/2`에서 `tok/s 2x`를 기대하지 않는 이유다.

## Speculative decoding의 memory와 compute

Speculation은 target pass를 amortize하지만 다음 항목을 추가한다.

- Draft weight와 cache
- Candidate token/logit/probability buffer
- Target block verification workspace
- Tentative KV/state branch
- Accepted prefix commit과 rejected suffix free

Native MTP는 external full draft보다 footprint가 작을 수 있지만 candidate state와 verifier workspace는 남는다. 세부 모델은 [Speculative Decoding](speculative-decoding.md)을 참고한다.

## 여러 model을 동시에 올릴 때

두 server의 총 memory를 다음처럼 본다.

```text
M_total = Σ_model (
    M_weight
  + M_request_pool
  + M_graph/workspace
  + M_draft/aux
)
+ M_OS
+ M_safety_headroom
```

중요한 점:

- 각 engine이 독립적으로 free memory를 보고 pool을 예약
- `gpu_memory_utilization=0.5`와 `mem_fraction_static=0.5`는 동일 contract가 아님
- 먼저 뜬 server가 큰 pool을 선점하면 두 번째의 initialization이 달라짐
- 두 model의 peak workload가 동시에 발생할 수 있음
- Shared Hugging Face disk cache는 runtime weight memory를 공유하지 않음

### 실험 순서

1. Model A 단독: idle, long-prefill, target concurrency peak
2. Model B 단독: 같은 측정
3. Cache/graph/context/concurrency pool을 각 recipe에서 명시적으로 제한
4. A→B와 B→A 두 startup order 확인
5. 두 endpoint에 동시 load를 걸어 TTFT, TPOT, aggregate throughput, host memory 관찰
6. 한 model의 burst가 다른 model의 latency tail에 주는 영향 기록

Co-residency는 합산 checkpoint size가 아니라 peak pool과 bandwidth interference 문제다.

## Unified memory 환경

DGX Spark 같은 UMA에서는 CPU와 GPU가 같은 physical memory pool을 경쟁한다.

- GPU allocation이 별도 VRAM 숫자로 완전히 보이지 않을 수 있음
- OS, page cache, Docker, model weight, KV pool이 같은 128GB 사용
- Runtime memory fraction이 host safety를 보장하는 cgroup hard limit가 아닐 수 있음
- OOM이 process 종료보다 swap thrash/host freeze로 나타날 수 있음

따라서 theoretical fit과 operational fit을 분리한다.

```text
theoretical fit: checkpoint와 최소 runtime buffer가 들어감
operational fit: target context/concurrency에서 headroom과 latency가 안정적
```

## 측정해야 할 memory

단일 숫자 대신 lifecycle별 delta를 본다.

| 시점 | 확인 목적 |
|---|---|
| Container start 전 | Host baseline |
| Weight load 직후 | Resident model + repack |
| CUDA graph capture 후 | Graph/static pool |
| Long prefill peak | Activation/workspace |
| Steady decode C1 | Weight/KV bandwidth behavior |
| Target concurrency | KV/state pool과 batching |
| Request 종료 후 | Cache retention/allocator reservation |

함께 기록할 configuration:

- Model/draft revision과 quantization
- Context, prefill chunk, max sequences
- KV/state dtype와 cache strategy
- CUDA graph range
- Prefix cache cold/warm 조건
- Engine image와 hardware/driver

## Recipe를 읽는 순서

1. Weight/draft artifact와 format
2. Context 및 max-running/max-sequence
3. KV dtype, recurrent cache strategy
4. Memory fraction과 preallocation contract
5. CUDA graph/compile range
6. Prefix/radix cache
7. Prefill chunk와 scheduler
8. 실제 C1/Cn benchmark

Engine별 설정을 공통 `memory=0.8`로 번역하지 않는다. 값의 의미는 해당 runtime의 allocator와 scheduler에서 확인한다.

## Sources

1. [Efficient Memory Management for Large Language Model Serving with PagedAttention](https://arxiv.org/abs/2309.06180)
2. [FlashAttention: Fast and Memory-Efficient Exact Attention](https://arxiv.org/abs/2205.14135)
3. [Orca: A Distributed Serving System for Transformer-Based Generative Models](https://www.usenix.org/conference/osdi22/presentation/yu)
4. [SGLang: Efficient Execution of Structured Language Model Programs](https://arxiv.org/abs/2312.07104)
5. [Preble: Efficient Distributed Prompt Scheduling for LLM Serving](https://arxiv.org/abs/2407.00023)
6. [vLLM PagedAttention design](https://docs.vllm.ai/en/latest/design/paged_attention/)
7. [SGLang HiCache](https://docs.sglang.io/docs/advanced_features/hicache)
8. [DGX Spark platform notes](../dgx-spark/platform.md)
9. [Benchmark data and metric interpretation](../benchmark-data.md)
