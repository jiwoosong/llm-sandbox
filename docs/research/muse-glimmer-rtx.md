---
type: Research Note
title: Muse Glimmer 1.5 RTX Build Pins
description: glimmer-turbo source/patch/model compatibility and validation boundary for Ampere/Ada.
tags: [research, muse-glimmer, glimmer-turbo, cuda, compatibility]
timestamp: 2026-12-22
---

# Muse Glimmer RTX Build Pins

## Selection

확인일 2026-12-21. 최신 Muse Glimmer 1.5 dense 30B를 선택했다. 24GB Ampere/Ada에서는 BF16 모델 전체를 GPU에 담을 수 없으며, 이번 recipe는 공식 INT4-Q4_K와 DFlash2를 사용하는 glimmer-turbo fast path다. NVFP4 checkpoint를 Blackwell native 경로로 가정하지 않는다.

Glimmer-turbo upstream은 RTX 3090에서 tuned compact INT4·fused operations·Q8 attention·adaptive draft tree를 공개했다. CUDA 13.5에서 테스트했다고 명시하며 RTX 30 이상은 build 가능 대상으로 설명하지만, maintainer의 직접 성능 검증은 3090이다. 이 recipe의 CUDA 13.0.2 선택은 기존 RTX host의 driver 580+와 native SASS build를 기준으로 한 configured compatibility다. 이 CUDA 버전으로 실제 GPU image를 빌드/실행한 검증은 아직 없다.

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

## GPU and Runtime Choices

- 3090 uses `CMAKE_CUDA_ARCHITECTURES=86-real`; 4090 uses `89-real`. It does not depend on the build machine's GPU or target an ARM64 DGX image.
- `GGML_NATIVE=OFF` keeps the CPU portion portable between the build host and e.g. a 5995WX. CMake Release build and patched CUDA kernels provide the selected optimization; global host-specific compiler flags are not inferred.
- Runtime defaults use 512K context, q8_0 K/V, one slot, batch/microbatch 512/256, image prefill batch 512, max draft 15 and tree up to 32. `GLIMMER_MASK_FREE=1` enables the upstream position-based attention path to reduce long-context mask memory. GPU vision and 512K fitting under the target VRAM budget remains an unverified objective.
- `GLIMMER_ATTN_W8=0` is upstream default. It is not universally faster when enabled, even across 3090 hosts. Ada is a candidate for separate measurements.
- `GGML_CUDA_U4_BITS=12` is upstream compact activation default. Stock and patched arithmetic/RNG order can differ. The patch's distribution-preserving tree design is not a guarantee of bit-identical text or unchanged downstream quality for every prompt.
- The official template (checked at `meta-models/Muse-Glimmer-1.5-30B@4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa`) accepts low/medium/high/xhigh and defaults to xhigh. Server and OpenCode explicitly start at high; unsupported off/max variants are not advertised.
- Exact official GGUF layout matters to the compact weight path. Unsloth or arbitrary renamed Q4_K files are not treated as interchangeable despite similar sizes.
- Authentication uses native `--api-key-file`, mounted read-only. Only the selected GPU is exposed. Cache/key ownership stays with the invoking UID/GID, and only owned containers are restarted/removed.

## Validation Performed

- Official HF model sizes/SHA-256 and revisions checked; no full target/draft model download was performed here.
- All three required patches applied cleanly to the pinned base, including `--check` before application.
- Patched source built successfully in CPU-only mode with GCC; `llama-server --help` accepted every selected option name.
- Upstream `test-tree` passed on its toy Muse model; `test-tree-sampling 5000 8 1` returned OK. These validate the exercised CPU tree path only, not CUDA kernel numerical parity or real model quality.
- Actual OpenCode 2.5.1 standalone config loading confirmed `glimmer/muse` in the earlier 64K config, without sending inference requests.
- Lightweight recipe tests cover source-without-side-effects, immutable file verification/reuse, credentials, OpenCode config, single GPU selection, owned-container restart/down, wrong-GPU rejection, sudo dispatch and logs.

Docker socket access is denied in this execution environment, and sudo is blocked by `no_new_privs`. CUDA image compilation, GPU inference, VRAM footprint, cold/warm startup, shutdown timing, quality benchmarks and 3090-vs-4090 speed comparisons remain unverified. These are the next runtime checks, not completed results. Upstream throughput numbers are not inserted into this repository's result catalog.

## Abliterated Variant (2026-12-21)

- Adapter: `mrfakename/Muse-Glimmer-1.5-30B-abliterated@ab706eaaf09371da243405ac1c270a35347b28ca`, `abliteration-lora.gguf`, 15,563,232 bytes, SHA-256 `97a585bd2b44ab335f3612791dc581679fbf6e980e3a3c77fcbbdcc90a64a123`.
- Downloaded the actual adapter and verified its size/hash. GGUF v3 metadata reports `general.architecture=muse-glimmer`, `general.type=adapter`, `adapter.type=lora`; 208 F32 tensors cover 52 attention-output and FFN-down projection pairs with rank 2. Full target/draft weights were not downloaded for this work.
- Publisher documents this LoRA against the exact official `Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf`. The speculative drafter is unchanged; the publisher says acceptance may decrease. Publisher evaluations are not this repository's quality results.
- Pinned `llama-server --help` confirms native `--lora FNAME`. Source inspection confirms target graph LoRA handling and separate draft initialization without adapter loading. The CUDA `ggml_cuda_u4_make_plan` fused LoRA match in `ggml/src/ggml-cuda/u4.cu` requires rank 1; this rank-2 LoRA uses additional/general adapter operations. Base weights remain the exact official INT4 pack, but equal throughput or GPU correctness is not established by source inspection.
- New standalone RTX variants retain existing engine/build pins and use distinct recipe hashes, model IDs, client configs and ports 18101/18111. No LoRA hot-swap management layer was added. `down`/`up` selects the variant.
- Offline lifecycle/download tests cover the required adapter, official-file hard-link reuse, per-file pinned adapter URL, hash rejection, repeat prepare without redownload, native LoRA argument and client/model identity. Real CUDA build, model inference, DFlash2 acceptance, VRAM, quality and performance remain unverified under the Docker/sudo restriction described above.

## Idle Sleep (2026-12-21)

- All four official/abliterated RTX recipes pass native `--sleep-idle-seconds 300`. This is a runtime argument change; engine/build/model pins stay unchanged, and an existing image can be reused after `down`/`up` recreates the container.
- Checked the pinned CPU-built server's CLI help and source: `server_queue::start_loop()` waits for idle time with no inflight response; `handle_sleeping_state(true)` destroys target and speculative resources, while waking calls `load_model(params_base)` with the same LoRA configuration. This uses the engine's own lifecycle without an external timer/watchdog.
- `/health`, `/v1/models` and `/props` use `create_response(true)` to bypass wake-up; Docker health polling and `lab status` therefore do not defeat idle sleep. Inference requests use the wake path. `/props` exposes `is_sleeping`.
- Offline lifecycle checks assert that the actual `docker run` command for each of the four recipes contains exactly one 300-second sleep option. GPU sleep/wake, released VRAM and real model reload latency remain unverified because Docker access is denied in this execution environment.

## OpenCode 2.5.1 Launch Flags (2026-12-21)

The installed, pinned binary's `--help` rejects root `--model`; `run --help` explicitly supports `--model provider/model#variant`. Interactive launches use the generated config's top-level `model=glimmer/muse` and the recipe wrapper's `OPENCODE_CONFIG`. Use `recipes/$NAME/opencode project my-project` without `--model`. The same correction applies to the Basalt OpenCode guide. Checked actual version/help output with temporary XDG directories; model inference was not needed for this CLI correction.

## Vision Enablement (2026-12-22)

- All four recipes pin `mmproj-Muse-Glimmer-1.5-30B-INT4.gguf` at the same official revision as the target/draft. Downloaded the actual 1,664,293,760-byte file into the existing shared model cache and verified its SHA-256. Startup rejects a missing projector; old `--model-dir` imports containing only target/draft fetch the new sidecar while retaining base-file reuse and checksum validation.
- Pinned `llama-server --help` supports `--mmproj` and `--mmproj-offload`. The recipe offloads the vision encoder to GPU as requested. Upstream reports only a quick CPU-encoder image/video test, so that report does not validate this GPU vision profile. Source inspection shows image embeddings passing through speculative processing and `destroy()` frees the projector during idle sleep. This is compatibility evidence, not a completed CUDA/quality benchmark.
- Prepared local and remote OpenCode model capabilities now accept `text,image` and output text. The pinned v2.5.1 attachment guide lists PNG/JPEG/GIF/WebP; no PDF/audio/video capability is advertised. Existing provider/model IDs, keys, ports and workspace behavior are unchanged.
- Actual OpenCode 2.5.1 `run --standalone --model glimmer/muse --file attachment.png` completed against a temporary local mock OpenAI provider. Captured `/v1/chat/completions` contained a base64 PNG `image_url` part and the correct abliterated model ID. This verifies attachment transport, not Muse visual understanding.
- Offline tests cover image capability in both generated client configs, required projector guards and CLI arguments across all four recipes, old two-file cache reuse, pinned projector/adapter fetch URLs, checksum failure and repeat prepare without downloads. Docker remains inaccessible, so real image answers, CPU/GPU vision latency, VRAM peaks and post-image DFlash2/idle-sleep behavior require validation after the host recreates its container. The new memory-saving engine pin requires rebuilding runtime images.

## GPU Vision and 512K Candidate (2026-12-22)

- Updated glimmer-turbo to `37769c21b5dd7a5bb2115a127153a37ac525bb2d`; llama.cpp base and official model files are unchanged. All three required patches now apply cleanly. The updated source builds in CPU-only mode, native selected CLI options are present, `test-tree` passes and `test-tree-sampling 5000 8 1` returns OK. These checks do not validate CUDA kernels.
- The 512K candidate retains Q8 target KV and DFlash2, explicitly quantizes the draft KV from its FP16 default to Q8, enables GPU mmproj and mask-free attention, and reduces batch/microbatch/image prefill sizes to 512/256/512 to reduce temporary buffers. The server process memory target is not yet achieved by evidence. No automatic CPU-vision fallback or context reduction is used to claim compliance.
- A standard-library host runner builds/tests both variants for the detected sm_86/sm_89 device and records sampled model-process and total GPU peaks, image answers, 512K properties and budget failures. Offline checks cover its 20GiB boundary and cleanup; default prefill is approximately 20K tokens, distinct from full-window quality testing. Actual GPU reports are still pending because the agent has neither Docker socket permission nor sudo elevation (`no_new_privs`), and no host CUDA compiler is installed.

## First RTX 4090 Host Attempt (2026-12-22)

Both variants failed during server startup before `/props`, text prefill or image inference completed. Observed sampled process peaks were 19,646 / 19,670 MiB (19.19 / 19.21 GiB); whole-GPU peaks were 23,664 / 23,579 MiB. These are incomplete startup observations, not operational VRAM or successful budget results. They exceed decimal 20GB even though they are below 20GiB. The user reported another GPU workload was running during the attempt; that alone does not establish the failure cause.

The preserved retry logs confirm `cudaMalloc` failed while allocating a further 1,587.17 MiB for the GPU projector. A build omission was then found: the newer upstream installer requires a third `glimmer-mask-free-attn.patch`, which the initial Dockerfile did not apply, so setting the mask-free environment flag alone had no effect. The corrected Dockerfiles now fetch/hash/apply all three patches and label the mask-free patch SHA; the GPU runner rejects images without that stamp. Target KV stays Q8 and draft KV is explicitly Q8. The resulting complete three-patch source passes CPU build/tree/sampling checks; corrected GPU builds and measurements are pending.

The initial runner removed containers without preserving their detailed startup logs. The runner now archives previous reports and captures container state/logs before cleanup, records baseline GPU memory and failure stage, and tests this failure path. The corrected mask-free image requires rebuilding; a subsequent no-rebuild retry is allowed only after the stamp matches. No successful GPU vision/512K/budget result is claimed and the PR remains draft.

## Complete-Patch RTX 4090 Retry (2026-12-22)

The corrected images passed the required mask-free SHA stamp check and reached CUDA model allocation, confirming the sm_89 image build completed with the third patch. With target/draft Q8 and 512K requested, the two variants still aborted on the GPU projector's additional 1,587.17 MiB allocation (`cudaMalloc ... out of memory`). Sampled process peaks before this failed allocation were 19,048 / 19,072 MiB; whole-GPU peaks were 22,946 / 22,973 MiB with 3,815 / 3,882 MiB baseline usage. No `/props` success, image response or operational memory-budget pass was obtained. These partial peaks must not be advertised as the final vision footprint.

The next candidate requires a stated tradeoff between lower target KV precision and disabling the optional DFlash2 drafter while retaining the requested 512K/GPU vision. The base INT4 target weights need not change. GPU compilation is now observed on RTX 4090; RTX 3090 compilation/inference and final vision/budget validation remain pending. PR stays draft.

## Next Memory Candidate

The currently prepared, unvalidated candidate keeps 512K, GPU vision, official INT4 weights, LoRA and DFlash2, but changes target K/V cache to Q4_0 while retaining Q8 draft cache. Batch/microbatch/image-prefill sizes are 256/128/256. Source inspection confirms generic CUDA flash attention supports Q4_0, while the specialized fused and mask-free target attention requires Q8_0 and therefore cannot be counted as active for this profile. This trades cache precision and potentially speed/long-context quality for memory. It is a test candidate, not an established optimal or budget-compliant default. Host reports now record the exact KV/buffer settings for each run. Existing corrected CUDA images can be reused; no new image code is introduced by this candidate.

## Revalidation Triggers

Change engine/base/patch pins, CUDA/driver, quant file/revision, GPU architecture, context/KV/slot count, draft tree settings, precision bits, reasoning defaults or OpenCode version → repeat the corresponding build, correctness and benchmark checks. Use identical prompts/sampling when comparing runs and report C1 separately from queued C2/C4.

## Sources

- [Meta deployment guide](https://dev.meta.ai/docs/muse-glimmer/deploy)
- [Pinned official GGUFs](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/tree/916bf4e6737f6e99751310a7d4c569f21da516aa)
- [Pinned glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo/tree/37769c21b5dd7a5bb2115a127153a37ac525bb2d)
- [Pinned llama.cpp](https://github.com/ggml-org/llama.cpp/tree/e922afc6eaafefa3aafe1ef5a806643171b46841)
- [llama-server CLI/API](https://github.com/ggml-org/llama.cpp/blob/e922afc6eaafefa3aafe1ef5a806643171b46841/tools/server/README.md)
- [CUDA driver compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html)

- [Pinned adapter files and publisher instructions](https://huggingface.co/mrfakename/Muse-Glimmer-1.5-30B-abliterated/tree/ab706eaaf09371da243405ac1c270a35347b28ca)

- [Pinned OpenCode 2.5.1 attachment formats and CLI-visible image handling](https://github.com/anomalyco/opencode/blob/v2.5.1/services/site/src/docs/content/attachments.mdx)
