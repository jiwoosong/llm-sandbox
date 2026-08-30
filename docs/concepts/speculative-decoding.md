---
type: Concept Note
title: Speculative Decoding, MTP, and Draft Models
description: Exact speculative sampling, expected yield, MTP objective와 modern draft architecture의 이론·시스템 분석.
tags: [concept, inference, speculative-decoding, mtp, eagle, dflash, dspark]
timestamp: 2026-08-24
---

# Speculative Decoding, MTP, and Draft Models

## Scope

- Autoregressive decoding의 기본 loop에서 exact sampling과 systems trade-off까지 단계적으로 전개
- 관심 대상: speculation이 target distribution을 보존하는 이유와 실제 latency를 줄이는 조건
- 핵심 구분: `future token을 제안하는 방법`과 `제안을 정확하게 검증하는 sampling algorithm`

## 개념 지도

Speculative decoding에는 네 역할이 있다.

| 역할 | 의미 |
|---|---|
| Target/verifier | 최종적으로 보존해야 할 distribution `p`를 계산하는 큰 model |
| Drafter/proposer | Target보다 싸게 candidate distribution `q` 또는 token block을 만드는 model/head |
| Acceptance rule | Candidate를 채택하거나 residual에서 다시 뽑아 target distribution을 보존하는 algorithm |
| Runtime | Candidate cache, block verification, rollback과 batching을 구현하는 serving engine |

MTP, EAGLE, DFlash, DSpark는 주로 `어떻게 proposal을 만들 것인가`에 대한 답이다. Exact speculative sampling은 `그 proposal을 어떻게 검증할 것인가`에 대한 답이다.

## Autoregressive bottleneck

Target model의 sequence distribution:

```text
p(x_1:T) = Π_t p(x_t | x_<t)
```

Decode step `t+1`의 입력은 step `t`에서 sampling한 token에 의존한다. Dense target forward를 `T`번 직렬 실행하는 critical path가 생긴다.

Speculative decoding은 target보다 싼 proposal distribution `q`로 future block을 만들고, target `p`가 block의 모든 conditional distribution을 병렬 평가하도록 바꾼다.

```text
serial target:  p1 → p2 → p3 → p4

speculative:    q1 → q2 → q3   # cheap draft
                └── one block verification by p ──┘
```

Drafting은 여전히 직렬일 수 있지만 target보다 훨씬 작거나 parallel drafter라면 critical path가 짧아진다.

## 가장 단순한 draft-verify loop

Draft length가 3인 경우:

```text
known prefix:  A B C
draft:               d1 d2 d3
target verify:       ✓  ✓  ✗
commit:              d1 d2 r
```

1. Drafter가 `d1, d2, d3`를 생성
2. Target이 세 candidate 위치의 conditional distribution을 block으로 계산
3. 앞에서부터 candidate를 accept/reject
4. 첫 rejection 위치는 target-correct residual token `r`로 교체
5. Rejected suffix를 버리고 확정된 prefix에서 다음 round 시작

이 과정이 단순히 draft token과 target argmax를 비교하는 것으로 끝나는지는 sampling mode에 따라 다르다. Temperature가 있는 exact sampling에는 다음 절의 rejection correction이 필요하다.

## Exact speculative sampling

한 위치에서 target과 draft distribution을 각각 `p(v)`, `q(v)`라 하자. Drafter가 `y ~ q`를 제안하면:

```text
a(y) = min(1, p(y) / q(y))
```

확률 `a(y)`로 accept한다. Reject 시 residual distribution에서 token을 뽑는다.

```text
alpha = Σ_v min(p(v), q(v))

r(v) = [p(v) - min(p(v), q(v))] / (1 - alpha)
     = max(p(v) - q(v), 0) / (1 - alpha)
```

### 한 위치에서의 분포 보존

Draft proposal이 accept되어 `v`가 나오는 probability mass:

```text
q(v) · min(1, p(v)/q(v)) = min(p(v), q(v))
```

Reject 후 residual에서 `v`가 나오는 mass:

```text
(1 - alpha) · r(v) = p(v) - min(p(v), q(v))
```

합치면:

```text
Pr(output = v) = p(v)
```

Block에서는 앞 candidate가 accept된 prefix에 조건부로 같은 절차를 반복한다. 첫 rejection 이후의 draft suffix는 버리고 corrected token을 commit한다. Candidate가 모두 accept되면 target의 다음-position distribution에서 token 하나를 추가로 sampling할 수 있다.

결론:

- Draft quality는 output distribution이 아니라 efficiency를 결정
- Exact rejection sampling이면 좋지 않은 drafter도 correctness는 유지하지만 거의 빨라지지 않음
- Quantized target을 쓰면 보존되는 것은 원본 BF16 distribution이 아니라 그 quantized target의 `p`

## Acceptance와 total variation

두 categorical distribution의 overlap:

```text
alpha = Σ_v min(p(v), q(v))
      = 1 - TV(p, q)

TV(p, q) = 1/2 · Σ_v |p(v) - q(v)|
```

따라서 expected acceptance를 직접 높이는 문제는 target과 draft의 total variation을 줄이는 문제다.

Cross-entropy 또는 forward KL로 drafter를 학습해도 acceptance가 간접적으로 좋아지지만 objective가 완전히 같지는 않다.

- Forward KL: target support를 넓게 cover하도록 압박
- Reverse KL: dominant mode에 집중
- TV/overlap loss: acceptance와 직접 연결되지만 low-overlap 구간에서 gradient가 약할 수 있음
- Hard-label CE: greedy agreement에는 유리할 수 있으나 sampling distribution 전체를 맞추지 않음

## 한 round에서 얻는 token 수

Draft length를 `gamma`, 각 위치의 조건부 acceptance를 일정한 `alpha`로 근사하자.

`A`를 accept된 draft token 수라 하면:

```text
Pr(A ≥ i) = alpha^i

E[A] = Σ_(i=1..gamma) alpha^i
     = alpha · (1 - alpha^gamma) / (1 - alpha)
```

Round는 rejection correction 또는 all-accepted 뒤 extra target sample 때문에 항상 한 token을 더 확정한다.

```text
E[tokens committed per round]
  = 1 + E[A]
  = (1 - alpha^(gamma+1)) / (1 - alpha)
```

예시:

| `alpha` | `gamma=3` 기대 확정 token | `gamma=7` 기대 확정 token |
|---:|---:|---:|
| 0.5 | 1.875 | 1.992 |
| 0.7 | 2.533 | 3.141 |
| 0.9 | 3.439 | 5.695 |

Acceptance가 0.5인데 block을 3에서 7로 늘리면 yield는 거의 늘지 않고 verification waste만 커진다. Long draft는 high-acceptance 영역에서만 의미가 있다.

실제로 `alpha_i`가 위치마다 다르면:

```text
E[A] = Σ_(i=1..gamma) Π_(j=1..i) alpha_j
```

Suffix acceptance decay를 평균 acceptance 하나로 숨기면 block-length 선택을 잘못할 수 있다.

## Speedup의 손익분기

Baseline target 1-token step latency를 `T_p(1)`, draft block과 target verification latency를 각각 `T_q(gamma)`, `T_p_verify(gamma)`라 하자.

```text
speedup ≈ E[committed tokens] · T_p(1)
          -----------------------------------------------
          T_q(gamma) + T_p_verify(gamma) + T_bookkeeping
```

Speculation이 이득인 조건:

```text
T_q + T_verify + T_bookkeeping
  < E[committed tokens] · T_p(1)
```

중요한 비선형성:

- Verification은 `gamma`배 target decode와 같지 않음. Candidate token 축을 batch처럼 처리해 parallelism을 얻음
- 그렇다고 cost가 constant도 아님. Attention, logits, cache write는 block 길이에 따라 증가
- Target decode가 bandwidth-bound일수록 block verification으로 weight reuse를 얻기 쉬움
- Baseline batch가 커지면 이미 weight reuse가 있어 speculation의 상대 이점이 감소
- External drafter가 target과 memory bandwidth를 경쟁하면 이론보다 느려질 수 있음

## Greedy verification

Temperature 0의 greedy path에서는 각 position의 target argmax와 draft token이 같은 동안 accept할 수 있다.

- Rejection sampling probability 계산 불필요
- Distribution 보존 문제보다 exact argmax sequence 보존 문제
- Draft top-1 accuracy가 주요 predictor
- Runtime의 floating-point/kernel 차이로 logit tie ordering이 달라질 수 있음

Sampling benchmark와 greedy benchmark의 acceptance를 직접 비교하지 않는다.

## MTP: training objective와 serving head

### Multi-token objective

Next-token training:

```text
L_NTP(t) = CE(p_1(. | h_t), x_(t+1))
```

K-step MTP의 단순형:

```text
L_MTP(t) = Σ_(k=1..K) lambda_k · CE(p_k(. | h_t), x_(t+k))
```

- Shared trunk representation `h_t` 위에 future offset별 head
- 한 context representation이 여러 future token을 예측하도록 압력
- Base next-token head와 auxiliary head를 함께 학습할 수 있음
- `lambda_k`, head depth, embedding 공유 여부는 architecture-specific

### 독립 future head의 한계

`p_k(x_(t+k) | h_t)`는 실제 autoregressive conditional
`p(x_(t+k) | x_≤t, x_(t+1:t+k-1))`와 다르다.

- Future head는 중간에 실제로 sampling될 token을 모름
- Offset이 멀어질수록 multimodality와 uncertainty 증가
- 위치별 acceptance가 suffix로 갈수록 감소하기 쉬움
- Tree proposal, sequential lightweight module, target feature conditioning이 이 한계를 보완

### In-checkpoint MTP의 serving 의미

- Target checkpoint 안에 NextN/MTP layer가 포함
- 별도 full draft model 없이 candidate 생성 가능
- Target hidden state와 embedding을 재사용해 low overhead
- Candidate는 여전히 verifier의 target distribution으로 검사

MTP는 proposal architecture이지 exactness를 만드는 acceptance algorithm이 아니다. `MTP-3`도 세 token을 항상 확정한다는 뜻이 아니라 최대 candidate depth와 관련된 runtime setting이다.

### Training-time MTP와 serving-time MTP

두 효과를 구분한다.

1. Representation learning: auxiliary future prediction이 base model quality를 바꿀 수 있음
2. Inference acceleration: trained head를 drafter로 사용해 target pass 수를 줄임

첫 번째 효과가 없어도 head acceptance가 높으면 serving에 유용할 수 있고, training quality가 좋아져도 draft latency가 크면 serving speedup은 작을 수 있다.

## EAGLE: feature-level autoregression

Token-level drafter는 매 step 전체 vocabulary distribution을 예측한다. EAGLE은 target의 second-to-top-layer feature를 extrapolate하고 target LM head를 재사용한다.

핵심 가정:

- Hidden feature dynamics가 token distribution보다 낮은 entropy/더 smooth할 수 있음
- 단, 같은 feature에서 여러 token이 가능해 feature-only prediction에도 uncertainty 존재
- EAGLE은 one-step-shifted token sequence를 함께 조건으로 넣어 이 uncertainty를 줄임

EAGLE-3 계열은 lightweight autoregressive feature drafter다. Target feature를 잘 모사해 acceptance를 높이지만 `gamma`개 proposal을 만드는 draft critical path는 남는다.

## Parallel block drafters

### DFlash

- Anchored block-diffusion model이 candidate block 전체를 한 forward에서 제안
- Autoregressive draft의 `gamma`번 serial step 제거
- Target hidden feature를 조건으로 사용해 target-specific proposal 구성
- Position 사이 dependency가 약하면 suffix acceptance가 빠르게 감소

### DSpark

- Parallel backbone에 lightweight sequential/Markov component 추가
- 앞 위치의 token 정보를 뒤 위치 proposal에 반영
- Confidence head가 position별 survival probability 예측
- Engine throughput profile과 load에 맞춰 verification length를 줄여 low-confidence suffix 낭비 방지

DSpark의 핵심은 acceptance 자체뿐 아니라 high-concurrency에서 verification slot waste를 줄이는 scheduling이다.

## Verifier의 시스템 구현

Algorithm paper의 `target 한 번 실행`은 runtime에서 다음 작업으로 분해된다.

- Candidate block에 대한 causal/tree attention
- 각 depth의 target logits 계산
- Draft와 target probability gather
- Accept/reject RNG와 residual sampling
- KV 또는 recurrent state의 tentative write
- Accepted prefix만 commit하고 rejected suffix rollback/free
- Request별 variable accepted length를 다음 batch에 재packing

Tree proposal은 여러 branch를 한 verifier pass에 넣을 수 있지만 attention mask와 KV allocation이 복잡해진다. Verification kernel이 빠르더라도 scheduler와 cache commit이 병목일 수 있다.

## Hybrid attention/SSM model

Transformer KV는 candidate block을 append한 뒤 rejected suffix를 버리면 된다. Recurrent layer는 state transition을 순서대로 적용한다.

```text
s_(t+i) = F(s_(t+i-1), x_(t+i))
```

문제:

- Candidate branch마다 tentative state가 필요
- Rejection 지점의 state로 정확히 rollback해야 함
- Prefix/radix branch와 speculation branch가 state slot을 함께 소비
- Parallel verification이 recurrent transition까지 완전히 parallel이라는 보장은 없음

ReplaySSM 계열은 accepted token만 기준으로 recurrent state를 재구성하거나 rejected transition 보관 비용을 줄이는 runtime optimization이다. Pure Transformer의 MTP 결과를 hybrid model에 그대로 외삽하지 않는다.

## Concurrency와 speculation

### Low concurrency

- Target decode가 weight streaming에 지배
- Verification block이 weight reuse를 만들어 큰 latency 이득 가능
- Per-user token/s 개선이 잘 보임

### High concurrency

- Baseline continuous batching이 이미 weight를 여러 request에 재사용
- Request마다 accepted length가 달라 batch shape가 불규칙
- Rejected suffix도 verifier compute와 cache slot을 소비
- Draft model이 추가 memory bandwidth를 사용

따라서 speculation은 latency frontier를 이동시키는 강한 방법이지만 maximum aggregate throughput은 no-spec이 더 높을 수 있다.

## 무엇을 측정해야 하나

### Algorithm metrics

- `alpha_i`: depth별 acceptance probability
- Accepted draft length distribution, 평균만이 아니라 P50/P90
- Proposed token 대비 accepted token 비율
- All-accepted round 비율
- Draft/verify/cache-commit latency breakdown

### Serving metrics

- User-visible generation tok/s
- TPOT/inter-token latency와 jitter
- TTFT
- Aggregate tok/s at C1/C4/target concurrency
- Peak memory와 stable request count
- Same target/no-spec 대비 output distribution 또는 task quality

### 비교 통제

- Target checkpoint와 quantization 고정
- Temperature, top-p/top-k, seed 고정
- ISL/OSL와 prefix reuse 고정
- Draft revision, block length, image digest 기록
- No-spec, native MTP, external drafter를 별도 recipe hash로 관리

SSE event count는 token count가 아니다. Parallel drafter/runtime이 여러 token을 한 event에 묶을 수 있으므로 usage field 또는 tokenizer로 검증한다.

## 이 저장소의 mapping

- vLLM Qwen3.8: native MTP, `num_speculative_tokens=3`
- SGLang Qwen3.8: `EAGLE` execution path로 in-checkpoint NextN/MTP 사용, ReplaySSM 결합
- DSpark/DFlash: external draft checkpoint와 target revision을 하나의 recipe로 고정해야 함
- Recipe 비교: speculation만 다른 no-spec control을 보존해야 원인 분리 가능

## Sources

1. [Fast Inference from Transformers via Speculative Decoding](https://arxiv.org/abs/2211.17192)
2. [Accelerating Large Language Model Decoding with Speculative Sampling](https://arxiv.org/abs/2302.01318)
3. [Better & Faster Large Language Models via Multi-token Prediction](https://arxiv.org/abs/2404.19737)
4. [EAGLE: Speculative Sampling Requires Rethinking Feature Uncertainty](https://arxiv.org/abs/2401.15077)
5. [DFlash: Block Diffusion for Flash Speculative Decoding](https://arxiv.org/abs/2602.06036)
6. [DSpark: Confidence-Scheduled Speculative Decoding](https://arxiv.org/abs/2607.05147)
7. [vLLM Speculators algorithm guide](https://docs.vllm.ai/projects/speculators/en/latest/user_guide/algorithms/decision_guide/)
8. [vLLM Speculators loss functions](https://docs.vllm.ai/projects/speculators/en/latest/user_guide/loss_functions/)
9. [SGLang Qwen3.8 configuration source](https://github.com/sgl-project/sglang/blob/main/docs/src/snippets/configs/Qwen/qwen3.8-27b.jsx)
10. [Runtime-specific Qwen3.8 formats](../research/qwen38-runtime-formats.md)
