# Muse Glimmer 1.5 30B Abliterated / RTX 4090

- Linux amd64; one RTX 4090 (`sm_89`). CUDA image build targets `89-real` explicitly.
- Pinned glimmer-turbo `37769c21b5dd7a5bb2115a127153a37ac525bb2d` over llama.cpp `e922afc6eaafefa3aafe1ef5a806643171b46841`.
- Exact official INT4-Q4_K target and INT4 DFlash2 GGUF are pinned in `model.json`; ordinary Q4_K/Unsloth files are not interchangeable with this compact-weight fast path.
- Experimental [mrfakename rank-2 abliteration LoRA](https://huggingface.co/mrfakename/Muse-Glimmer-1.5-30B-abliterated/tree/ab706eaaf09371da243405ac1c270a35347b28ca), 15,563,232 bytes, applied to the target with native `--lora`. The official draft is unchanged.
- Native idle sleep after 300 seconds: release target/draft/LoRA/KV resources, retain the HTTP endpoint, and reload automatically for the next inference. `/health` and `/v1/models` checks do not wake it.
- Official pinned vision projector is shared in the existing model cache. Native `--mmproj` with `--mmproj-offload` runs the encoder on GPU. The 512K profile targets a measured 20GB server budget; fitting that budget is not yet verified. OpenCode advertises text + image input.
- Text/image/tool use profile: 512K context, Q4_0 target / Q8_0 draft K/V, one slot, DFlash2 15 draft tokens, adaptive tree up to 32 rows, 256 batch, 128 microbatch.
- Host API `http://127.0.0.1:18111/v1`; shared-network API `http://muse-glimmer-1.5-30b-abliterated-glimmer-turbo-int4-dflash2-rtx4090:8080/v1`.
- Upstream tuned and measured the 3090. The 4090 build uses the same fast path with native Ada code; a 4090-specific optimum has not been measured here.
- Keys/models stay outside the recipe. Source patches, images, model files and optional OpenCode download are pinned.

Base weights and API key reuse the official recipes' shared cache. Client config, model ID and host port are separate. Rank-2 LoRA does not use upstream's rank-1-only fused LoRA branch; actual CUDA behavior, quality, acceptance and throughput remain unverified.

[Prepare, switch, OpenCode, Tailscale and verification](../../docs/muse-glimmer-rtx.md#abliterated-lora).

The build applies turbo, W8 and mask-free patches in upstream order. The host verifier rejects images missing the required mask-free stamp; draft cache is explicitly Q8 instead of the upstream FP16 default.

The current 512K memory candidate uses Q4 target KV after the Q8 profile failed GPU projector allocation. Q8-only fused/mask-free attention does not apply to target Q4 KV; cache quality and runtime speed require validation. The official INT4 model weights are unchanged.
