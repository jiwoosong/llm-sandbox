# Muse Glimmer 1.5 30B / RTX 4090

- Linux amd64; one RTX 4090 (`sm_89`). CUDA image build targets `89-real` explicitly.
- Pinned glimmer-turbo `ae78e6a8d62210a5c3fa80c8fb906c81b1fa807c` over llama.cpp `e922afc6eaafefa3aafe1ef5a806643171b46841`.
- Exact official INT4-Q4_K target and INT4 DFlash2 GGUF are pinned in `model.json`; ordinary Q4_K/Unsloth files are not interchangeable with this compact-weight fast path.
- Native idle sleep after 300 seconds: release target/draft/LoRA/KV resources, retain the HTTP endpoint, and reload automatically for the next inference. `/health` and `/v1/models` checks do not wake it.
- Official pinned vision projector is shared in the existing model cache. Native `--mmproj` with `--no-mmproj-offload` runs the encoder on CPU for 24GB VRAM headroom; image processing is slower than GPU offload. OpenCode advertises text + image input.
- Text/image/tool use profile: 64K context, Q8_0 K/V, one slot, DFlash2 15 draft tokens, adaptive tree up to 32 rows, 1536 batch.
- Host API `http://127.0.0.1:18110/v1`; shared-network API `http://muse-glimmer-1.5-30b-glimmer-turbo-int4-dflash2-rtx4090:8080/v1`.
- Upstream tuned and measured the 3090. The 4090 build uses the same fast path with native Ada code; a 4090-specific optimum has not been measured here.
- Keys/models stay outside the recipe. Source patches, images, model files and optional OpenCode download are pinned.

[Prepare, build, up/logs, OpenCode, benchmark, down and validation scope](../../docs/muse-glimmer-rtx.md).
