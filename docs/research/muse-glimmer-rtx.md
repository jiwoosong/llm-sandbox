---
type: Research Note
title: Muse Glimmer 1.5 RTX Build Pins
description: 24GB recipe selection, exact pins and measured GPU vision validation scope.
tags: [research, muse-glimmer, glimmer-turbo, cuda, compatibility]
timestamp: 2026-12-22
---

# Muse Glimmer RTX Build Pins

## 24GB Recipe Selection (2026-12-22)

The selected default is official QAD INT4-Q4_K target + official INT4 DFlash2 + pinned glimmer-turbo, target Q4_0 K/V, draft Q8_0 K/V, 524,288 context, GPU vision, one slot, batch/microbatch/image-prefill 256/128/256. It preserves the existing rank-2 abliterated LoRA variant, OpenCode/API identities, Docker lifecycle and native 300-second idle sleep. Q4 refers to the **target KV cache** here; the model weights remain the exact official INT4 pack.

This is the best-supported fit for the combined requirements on the tested desktop, not an established winner of an identical-prompt, identical-hardware quality/speed benchmark. No public result found covers both GPUs, both model variants, GPU vision, this cache configuration and a full 512K workload together.

| Candidate and primary evidence | What the evidence supports | Selection |
|---|---|---|
| [glimmer-turbo Linux 3090 benchmark](https://github.com/NevermindNilas/glimmer-turbo/tree/37769c21b5dd7a5bb2115a127153a37ac525bb2d) | Official INT4 + DFlash2/Q8 KV: public 256K suite, 192 token-weighted tok/s vs stock 113; a private 512K-window agent replay reports 235 tok/s at 7K–37K actual prompts. Its documented image setup uses CPU vision. | Retain engine, compact weights and DFlash2; do not copy its speed claims to this Q4/GPU-vision configuration. |
| [Official INT4 vs other GGUFs on a 24GB L4](https://www.alekseialeinikov.com/en/blog/topics/ai/muse-glimmer-1-5-30b-24gb-gpu-benchmark-vram-speed-quality) | 400-question MMLU-Pro: official INT4 325/400 vs ggml-org Q4_K_M 329/400, inconclusive paired difference; official pack uses less VRAM. DFlash2 helps one client, loses at high concurrency. | Retain the official pack and one-slot draft profile; this is not 3090/4090 or full-512K quality evidence. |
| [glimmer-turbo-win v0.3.0](https://github.com/ApatheticMioz/glimmer-turbo-win/releases/tag/v0.3.0) | 3090/Windows, Q8 KV at 505K input; hybrid Q4_1-global/Q8-SWA experiments at longer contexts. Different patches/platform, no matching GPU-vision/LoRA test. | Useful long-context follow-up; no untested fork/approximate attention path imported into the Linux default. |
| [LiteRT-LM / TensorRT RTX](https://huggingface.co/blog/litert-community/muse-glimmer-1p5-in-litertlm) | Original INT4, FP16 KV, 4090 full-512K text workload: 38.9 tok/s, 21,327MiB peak. Bundles vision; DFlash2 is upcoming. No 3090 or this GGUF LoRA validation is supplied. | Promising quality-oriented alternative; not a verified replacement for the requested shared original/LoRA recipe and fast draft decoding. |
| [Basalt-Ada Muse guide](https://github.com/KurrynDev13/Basalt-Ada/blob/main/docs/models/museglimmer.md) | Ada-compatible routes and dynamic GPU vision exist; its headline speed table explicitly uses a 5090. | Do not treat Blackwell measurements as Ada/Ampere results or change engine without comparable host measurements. |
| vLLM/SGLang | No primary report located that validates this exact single-24GB, 512K, GPU-vision and GGUF-LoRA combination. | Not selected solely from unrelated multi-GPU or Blackwell throughput reports. |

The Q8-target/Q8-draft profile failed on this 4090 desktop while allocating the additional 1,587.17MiB projector, even after all three patches were included. That is a failure under this host's ~3.8GiB desktop baseline, not proof that Q8 cannot fit on an otherwise idle 24GB card. The chosen Q4-target/Q8-draft profile passed the current host smoke workload. Q4 target cache uses generic CUDA flash attention: **Q8-only fused/mask-free target attention and its quality/speed claims do not apply**. No Q4-vs-Q8 long-context quality comparison was performed.

## Pinned Inputs

| Input | Revision / digest |
|---|---|
| glimmer-turbo | `37769c21b5dd7a5bb2115a127153a37ac525bb2d` |
| llama.cpp base | `e922afc6eaafefa3aafe1ef5a806643171b46841` |
| main patch SHA-256 | `b91b6654a6ca18e773630da09d2fc0f545e017cfa18bd279f58242223ba1cc56` |
| W8 patch SHA-256 | `94a7385f20fa910a542d202cd8a66faa1a749a60e6b6011c59d8a91bc173bbaf` |
| mask-free patch SHA-256 | `77a196d353d9cec69b3dc214eacd040d7d56b65f83437f13d86e4478efd92ec6` |
| CUDA devel | `13.0.2-devel-ubuntu24.04@sha256:5dc1bca23d05bd37b011be68ec470c03b403a5da07ec3a86e41af9470e9d0cc6` |
| CUDA runtime | `13.0.2-runtime-ubuntu24.04@sha256:6a0e31b59e70890446f2c17356d6efc0d54260090a8c63d6ca7c2ad049db95d2` |
| Official model repo | `meta-models/Muse-Glimmer-1.5-30B-GGUF@916bf4e6737f6e99751310a7d4c569f21da516aa` |
| INT4 target | 15,686,273,440 bytes; `ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91` |
| INT4 DFlash2 | 1,883,980,192 bytes; `f60ab6dee1087d830cea161e8b9aa0190fe4e1dd857a78caa892aa2664f461d2` |
| INT4 vision projector | 1,664,293,760 bytes; `7b7ccaf0d05732d42c6c41add16616086cffdf426c7c55b9460db82429da2827` |

All three upstream patches must apply, in order (turbo, W8, mask-free), to the exact base commit. Docker build verifies each patch hash before `git apply --check`. It does not run upstream's installer, which combines GPU auto-detection, source build and model download. Source build and model preparation remain explicit independent steps.

## Runtime Choices

- RTX 3090 builds `86-real`; RTX 4090 builds `89-real`. `GGML_NATIVE=OFF` keeps the CPU code portable to e.g. a 5995WX. These are separate Linux amd64 recipes from the existing ARM64 DGX Spark recipes.
- CUDA 13.0.2 images built and ran on the RTX 4090 host; the 3090 image/inference remain untested. Upstream tuned its kernels on 3090 with CUDA 13.5. Native GPU code does not establish a per-GPU optimum.
- `SPEC_TREE_N=32`, `SPEC_TREE_GROW=0.01,0.5,0.8,0.1`, max draft 15, `GLIMMER_ATTN_W8=0`, `GGML_CUDA_U4_BITS=12` follow the selected upstream configuration. Stock/patched arithmetic and RNG ordering may differ. Distribution-preserving speculative sampling does not establish identical text across engines or unchanged quality after KV quantization.
- The source includes the mask-free patch and the image is stamped with its SHA. The host verifier rejects stale images. `GLIMMER_MASK_FREE=1` remains set for compatible Q8 configurations; the current target Q4 cache does not activate that path.
- Native `--mmproj-offload` explicitly runs vision on GPU. No automatic CPU-vision fallback or context reduction is used for a budget pass.
- The official template accepts low/medium/high/xhigh and defaults to xhigh. Server/OpenCode explicitly default to high; unsupported off/max variants are not advertised. Runtime image tests explicitly request low to bound output. This is not a benchmark of default high reasoning.
- Native `--api-key-file` is mounted read-only; only the selected GPU is exposed. Keys/models stay in the user's shared cache. Lifecycle actions only remove owned recipe containers. Existing ports, IDs, credentials and Tailscale routing remain unchanged.

## RTX 4090 Host Result (2026-12-22)

Host run ID `1797945126143701784`, branch configuration `f318692632c5687037883a59464356ecb394679e`; 0.2-second memory sampling. Both corrected images passed the required mask-free SHA label check. Source/model pins are in the table above. Each variant ran separately and was stopped after the check.

| Measurement | Official | Abliterated LoRA |
|---|---|---|
| API context / vision | 524,288 / true | 524,288 / true |
| Actual synthetic prefill | 20,156 tokens | 20,156 tokens |
| Target / draft K/V | Q4_0 / Q8_0 | Q4_0 / Q8_0 |
| Model-process peak | 19,850MiB / 19.3848GiB | 19,886MiB / 19.4199GiB |
| Model-process decimal GB | 20.8142 | 20.8520 |
| Whole-GPU peak incl desktop | 23,741MiB / 23.1846GiB | 23,681MiB / 23.1260GiB |
| GPU usage before start | 3,923MiB | 3,825MiB |
| 1024×1024 image wall time | 0.995s | 1.010s |
| Image answer | red / green / blue / yellow, correct positions | same, correct positions |
| 20GiB model-process budget | pass | pass |
| Decimal 20GB budget | fail | fail |

The original peak leaves only 823MiB of the reported 24,564MiB GPU free. Larger images, longer prompts or other GPU workloads can exceed that margin. These are sampled smoke-test peaks, not a guarantee for every request.

The short image answer has high speculative acceptance and is not a coding throughput benchmark. The approximately 20K repeated-text prefill validates the exercised memory/API path; it does **not** establish quality or peak memory at a full 512K input. No complete RULER/GPQA/HumanEval comparison, original-vs-LoRA quality parity, 3090 result, or post-vision idle/wake timing is claimed. Use `--prompt-tokens 500000` for a longer allocation/prefill check; this alone is still not a retrieval-quality benchmark.

## Build, Client and Lifecycle Checks

- All three required patches apply cleanly to the exact base; each download is SHA-256 checked. The CPU-only server build, native CLI flag inspection, upstream `test-tree` and `test-tree-sampling 5000 8 1` passed. CPU checks do not establish CUDA numerical parity.
- The actual pinned projector was downloaded into the shared cache and verified (1,664,293,760 bytes). Existing target/draft files are reused; old two-file imports fetch the missing projector. Normal prepare verifies exact file sizes/hashes. All four recipes share the same projector and API key.
- Abliterated adapter: `mrfakename/Muse-Glimmer-1.5-30B-abliterated@ab706eaaf09371da243405ac1c270a35347b28ca`, `abliteration-lora.gguf`, 15,563,232 bytes, SHA-256 `97a585bd2b44ab335f3612791dc581679fbf6e980e3a3c77fcbbdcc90a64a123`. Actual GGUF metadata: rank 2, 208 F32 tensors across 52 attention/FFN projection pairs. Native LoRA applies to target only; draft is unchanged. Rank-2 uses additional/general operations because the fused LoRA branch only supports rank 1. Runtime smoke success does not establish equal quality or speed.
- Native `--sleep-idle-seconds 300` destroys target/draft/projector/LoRA/KV resources and reloads on inference. `/health`, `/v1/models`, `/props` bypass wake-up. Source/lifecycle tests cover this behavior; a timed GPU-vision sleep/wake test remains pending.
- OpenCode 2.5.1 local/remote configs advertise `text,image`, context from `serve.args`, output 8192. The actual pinned CLI rejects root `--model`; use `recipes/$NAME/opencode project my-project` for TUI and `run --model glimmer/muse --file image.png` for CLI. PNG/JPEG/GIF/WebP attachment formats were checked against the pinned docs. No PDF/audio/video input is advertised.
- Actual OpenCode 2.5.1 `run --standalone --model glimmer/muse --file attachment.png` passed against a temporary mock OpenAI provider: the captured request contained the correct model ID and a base64 PNG `image_url`. This tests client transport; the separate real GPU image test above tests Muse image inference, not a complete live OpenCode-to-GPU round trip.
- Lightweight tests cover declarative sourcing, exact model reuse/downloads, SHA rejection, keys, local/remote image capabilities/context, missing-projector guards, selected-GPU/owned-container lifecycle, sudo/log dispatch, image patch stamps, memory boundaries and failure diagnostics/cleanup. Raw host reports/logs stay local and are not inserted into the benchmark catalog.
- The agent cannot access the Docker socket or elevate via sudo (`no_new_privs`). CUDA build/runtime results above came from the user's execution of the tracked host verification script, then review of its saved report/logs. The runner preserves prior reports and captures state/logs before cleanup.

## Earlier Failure and Correction

The first 4090 attempts failed during startup, before API readiness or image inference. Logs confirm `cudaMalloc` failed on the additional 1,587.17MiB GPU projector. An initial Dockerfile omission of the separately distributed third mask-free patch was corrected; all three patches and the image SHA guard now have regression checks. The complete-patch Q8-target retry still failed with model-process startup peaks 19,048/19,072MiB and whole-GPU peaks 22,946/22,973MiB. Those are partial allocations and must not be presented as successful vision footprints. The Q4-target profile above is the first successful combined run.

## Revalidation Triggers

Change source/patch pins, CUDA/driver, quant file/revision, GPU architecture, context/KV/slot count, draft settings, precision bits, reasoning defaults or OpenCode version → repeat relevant build/correctness/benchmark checks. Use identical prompts/sampling for comparisons; distinguish single-stream latency from queued/aggregate throughput. Test the 3090 on its actual host before treating the 4090 measurements as portable results.

## Sources

- [Meta deployment guide](https://dev.meta.ai/docs/muse-glimmer/deploy)
- [Pinned official GGUFs](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/tree/916bf4e6737f6e99751310a7d4c569f21da516aa)
- [Pinned glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo/tree/37769c21b5dd7a5bb2115a127153a37ac525bb2d)
- [Pinned llama.cpp](https://github.com/ggml-org/llama.cpp/tree/e922afc6eaafefa3aafe1ef5a806643171b46841)
- [llama-server CLI/API](https://github.com/ggml-org/llama.cpp/blob/e922afc6eaafefa3aafe1ef5a806643171b46841/tools/server/README.md)
- [Pinned adapter and publisher instructions](https://huggingface.co/mrfakename/Muse-Glimmer-1.5-30B-abliterated/tree/ab706eaaf09371da243405ac1c270a35347b28ca)
- [Pinned OpenCode attachment handling](https://github.com/anomalyco/opencode/blob/v2.5.1/services/site/src/docs/content/attachments.mdx)
