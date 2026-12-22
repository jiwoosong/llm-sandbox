# Muse Glimmer 1.5 30B Abliterated / RTX 4090

- Linux amd64; one RTX 4090 (`sm_89`). CUDA image build targets `89-real` explicitly.
- Pinned glimmer-turbo `37769c21b5dd7a5bb2115a127153a37ac525bb2d` over llama.cpp `e922afc6eaafefa3aafe1ef5a806643171b46841`.
- Exact official INT4-Q4_K target and INT4 DFlash2 GGUF are pinned in `model.json`; ordinary Q4_K/Unsloth files are not interchangeable with this compact-weight fast path.
- Experimental [mrfakename rank-2 abliteration LoRA](https://huggingface.co/mrfakename/Muse-Glimmer-1.5-30B-abliterated/tree/ab706eaaf09371da243405ac1c270a35347b28ca), 15,563,232 bytes, applied to the target with native `--lora`. The official draft is unchanged.
- Native idle sleep after 300 seconds: release target/draft/LoRA/KV resources, retain the HTTP endpoint, and reload automatically for the next inference. `/health` and `/v1/models` checks do not wake it.
- Official pinned vision projector is shared in the existing model cache. Native `--mmproj` with `--mmproj-offload` runs the encoder on GPU. On RTX 4090, both variants passed a 20GiB model-process budget during a 20K prefill and 1024px image smoke check (19.38/19.42GiB sampled peaks). This is not decimal 20GB compliance or a full-512K quality test. RTX 3090 still needs host validation. OpenCode advertises text + image input.
- Text/image/tool use profile: 512K context, Q4_0 target / Q8_0 draft K/V, one slot, DFlash2 15 draft tokens, adaptive tree up to 32 rows, 256 batch, 128 microbatch.
- Host API `http://127.0.0.1:18111/v1`; shared-network API `http://muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx4090:8080/v1`.
- Upstream tuned and measured the 3090. The 4090 build uses the same fast path with native Ada code; a 4090-specific optimum has not been measured here.
- Keys/models stay outside the recipe. Source patches, images, model files and optional OpenCode download are pinned.

Base weights and API key reuse the official recipes' shared cache. Client config, model ID and host port are separate. Rank-2 LoRA does not use upstream's rank-1-only fused LoRA branch; RTX 4090 startup, prefill, image response and VRAM smoke checks passed; quality/acceptance/throughput comparisons and RTX 3090 runtime validation remain pending.

[Prepare, switch, OpenCode, Tailscale and verification](../../docs/muse-glimmer-rtx.md#abliterated-lora).

The build applies turbo, W8 and mask-free patches in upstream order. The host verifier rejects images missing the required mask-free stamp; draft cache is explicitly Q8 instead of the upstream FP16 default.

The default 512K profile uses Q4 target KV after the Q8 profile failed GPU projector allocation on the tested desktop. Q8-only fused/mask-free target attention does not apply; cache quality and runtime speed versus Q8 require comparison. The official INT4 model weights are unchanged. [24GB selection and measured scope](../../docs/research/muse-glimmer-rtx.md#24gb-recipe-selection-2026-12-22).
