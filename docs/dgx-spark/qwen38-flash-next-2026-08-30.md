---
type: Field Note
title: Qwen3.8 Flash Next on One DGX Spark — 2026-08-30
description: NVMe-backed PLE와 SM121 QSA patch를 사용하는 SGLang recipe의 근거와 운영 조건.
tags: [dgx-spark, qwen3.8, sglang, nvfp4, mtp, snapshot]
timestamp: 2026-08-30
as_of: 2026-08-30
---

# Qwen3.8 Flash Next on One DGX Spark — 2026-08-30

## Selected Recipe

- Recipe: `qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp`
- Checkpoint: `RadixArk/Qwen3.8-Flash-Next-NVFP4` revision `7b719225`
- Runtime: SGLang `qwen38flashnext` ARM64 image manifest `14ed5825`
- Shape: 125B / 6B-active body, 51B PLE table, 4B MTP layer; deployed total is about 180B
- Mode: text-only, native 262,144 context, BF16 KV, NEXTN 3-step / 4 draft tokens

The checkpoint is about 126 GiB before runtime memory. On GB10 unified memory,
ordinary host offload does not create a separate memory pool. The recipe instead
backs the 47.7 GiB FP8 PLE table with an NVMe mmap and keeps the active body and
runtime state resident.

## Why the Post Command Was Not Copied Literally

The 2026-08-29 Arca post reports roughly 2,100 prefill tok/s and 27 decode tok/s
at 262K context, with about 105 GB used. Its comment command depends on two
locally generated SGLang files and a mutable image tag. The repository recipe:

- pins the image manifest and model revision;
- vendors the patch scripts and QSA kernel with their MIT/Apache-2.0 notices;
- uses the corrected SM121 Triton varlen fallback published on 2026-08-29;
- explicitly selects BF16 KV because the corrected SM121 QSA fallback does not support FP8 K/V;
- retains the comment's 262K, prefill 1024, memory fraction 0.79, and NEXTN flags.

The earlier patch that widened an SM120 TRT-LLM gate is excluded. It returned
HTTP 200 while producing token-id-0 corruption at long context on SM121.
The post's FP8-KV claim is not reproduced by the published corrected patch:
local warmup failed with BF16 query versus FP8 key/value, matching open SGLang
issue 36545. BF16 KV adds about 3.9 GiB at this recipe's allocated token count
and still fits the observed memory headroom.

## Operation

```bash
./lab build qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp
./lab up qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp
docker logs -f qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp
./lab status qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp
```

- Fresh use needs roughly 135 GB for model cache plus 48 GB for the PLE backing file.
- `up` validates the pinned Hugging Face snapshot with `snapshot_download()` and resumes missing shards before starting SGLang.
- First model boot was reported around 9–10 minutes; no local runtime validation has been performed here.
- `down` removes only the container. Model cache and `~/.cache/llm-sandbox/qwen38-flash-next-125b-a6b-sglang-nvfp4-mtp/ple` remain.
- Override the PLE path with `QWEN38_FLASH_PLE_DIR`; override the host port with `LAB_PORT` for every related `lab` call.

## Revalidation Triggers

- SGLang image digest, model revision, quantization or KV dtype changes
- Upstream merge/replacement of SGLang PRs 36567, 36806, or 36845
- Context above 262K, multimodal serving, or removal of `--language-only`
- Long-context output, tool parser, or token-id-0 repetition symptoms

## Sources

- [Arca post and command](https://arca.live/b/alpaca/181424225), created 2026-08-29; community report
- [`hashd1ve/qwen38-flash-next-one-dgx-spark`](https://github.com/hashd1ve/qwen38-flash-next-one-dgx-spark/tree/bd16dce2017a498d65ca9370ee27ea929f3781e6), checked 2026-08-30; community reproduction and patches
- [`dolf3131/qwen3.8-flash-next-dgx-spark`](https://github.com/dolf3131/qwen3.8-flash-next-dgx-spark/tree/1dab83517eb2683d4119eb76eaeb03585e9f8538), checked 2026-08-30; vLLM baseline linked by the post
- [RadixArk checkpoint](https://huggingface.co/RadixArk/Qwen3.8-Flash-Next-NVFP4/tree/7b719225242aacd3dbd3f9407468c2ee9a9d2594), checked 2026-08-30; model artifact

All performance numbers above are community measurements, not local benchmark results.
