---
type: Research
title: Benchmark Options
description: Additional quality and serving benchmarks worth considering for this sandbox.
tags: [benchmark, quality, serving, research]
timestamp: 2026-08-25
---

# Benchmark Options

## Current Choice

- Checked: 2026-08-25
- Installed baseline: `tool-eval-bench 2.5.1.dev29+g573a3ec70`
- Applied now: synthetic privacy routing, public tool 84, bounded IFEval/GSM8K, two speed workloads, spec-decode
- Runtime budget: every `lab bench` process is capped at 6 hours; sampled quality profiles are sized conservatively around a 10-token/s model
- Reason: same OpenAI-compatible endpoint, native artifacts, no new project dependency
- Profile boundary: `bench/profiles/*.args` selects one upstream suite; it is not a generic benchmark plugin system

## Candidate Matrix

| Candidate | Best use | Fit | Current decision |
|---|---|---|---|
| NVIDIA AIPerf | Stable load, request-rate/concurrency sweep, TTFT/ITL percentiles, per-user/system TPS | Strong serving benchmark; separate install/container and artifact parser required | Candidate when production-like load becomes P0 |
| BFCL V4 | Broad function-calling correctness and multi-turn tool use | Strong external comparison; separate runner, dataset, and result adapter required | Candidate after current role matrix has local baselines |
| `vllm bench serve` | Endpoint load test with vLLM's client metric definitions | Useful upstream reference; host vLLM dependency is heavy and engine name may mislead cross-engine use | Do not add now |
| `lm-evaluation-harness` | Broad academic task catalog, standard prompts | API support exists; chat endpoints cannot supply loglikelihood needed by many MCQ tasks | Add only for a selected task group and pinned config |
| EvalPlus | HumanEval+/MBPP+ code correctness | OpenAI-compatible backend; generated code execution needs an isolated sandbox | Defer until code quality is a concrete target |
| SWE-bench/agent benchmarks | Repository-level coding and long tool loops | High practical value, but expensive and environment-sensitive | Separate project/workflow, not default recipe smoke test |

## Serving Metric Contract

- Do not publish one unlabeled “tokens/s” number.
- Interactive point: C1 generation t/s, C1 TTFT, fixed input/output lengths.
- Capacity point: maximum aggregate output t/s with its concurrency and latency.
- Stability: warmup policy, request count/duration, percentile latency, errors, sampling, EOS policy.
- Reproducibility: recipe hash, model/image revision, endpoint, tokenizer, prompt set, ISL/OSL, cache state.
- A serving load tool should replace the current one-sample speed claim only after it produces repeated/stable windows.

## Adoption Rule

- Add an external benchmark only for a named comparison question.
- Keep its upstream config and raw result together; do not translate its full argument space.
- Extend `results/index.jsonl` only with the suite/tool identity and native artifact reference actually needed for joining.
- Parse a documented JSON/CSV export. Do not read private databases.
- Keep each score in its own report view; do not average unrelated quality suites.
- Add a new report page only when the new tool has a stable native artifact and a distinct comparison question.

## Sources

| Source | Checked | Type | Relevant point |
|---|---|---|---|
| [NVIDIA AIPerf metric guide](https://docs.nvidia.com/nim/benchmarking/llm/latest/metrics.html) | 2026-08-25 | Official | Per-user/system TPS, TTFT, ITL definitions |
| [NVIDIA benchmarking parameters](https://docs.nvidia.com/nim/benchmarking/llm/latest/parameters.html) | 2026-08-25 | Official | Concurrency/request-rate sweep and EOS/sampling controls |
| [vLLM benchmark CLI](https://docs.vllm.ai/en/latest/benchmarking/cli/) | 2026-08-25 | Official | Client-side serving metric definitions and percentiles |
| [LM Evaluation Harness API guide](https://github.com/EleutherAI/lm-evaluation-harness/blob/main/docs/API_guide.md) | 2026-08-25 | Official upstream | Local OpenAI API support and loglikelihood limitation |
| [EvalPlus](https://github.com/evalplus/evalplus) | 2026-08-25 | Official upstream | HumanEval+/MBPP+ and OpenAI-compatible backend |

## Recheck

- Recheck before integration: CLI version, output schema, OpenAI endpoint behavior, license, dataset revision.
- AIPerf/GenAI-Perf naming and packaging are changing; do not copy old GenAI-Perf commands without current verification.
