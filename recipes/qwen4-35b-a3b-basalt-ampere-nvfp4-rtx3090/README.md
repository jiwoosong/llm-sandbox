# Qwen4-35B-A3B UD-IQ3_XXS / RTX 3090

- Target: Linux amd64, one RTX 3090 (`sm_86`); not the ARM64 DGX Spark runtime.
- Engine: [basalt-ampere v0.7.2-ampere.1](https://github.com/dunkman/Basalt-Ampere/releases/tag/v0.7.2-ampere.1); release archive SHA-256 pinned in Dockerfile.
- Model: `prepare.py` converts the Unsloth GGUF shards pinned in `model.json` to a text-only Basalt pack. The original NVFP4 pack invokes an FP8 prompt kernel that requires `sm_89` or newer. The recipe directory and server model ID keep their original names for client compatibility.
- Defaults: 64K context, INT8 KV, one request, lazy load, 300-second idle unload, RAM-backed PLE (~11 GiB for this pack), automatic GPU expert cache and CPU worker count; engine flags live in `basalt_config.json`.
- Host API: `http://127.0.0.1:18080/v1`; local admin: `http://127.0.0.1:18081`.
- The gateway shares only inference endpoints with the `llm-sandbox` Docker network; the engine stays on the recipe's private network.
- Verified on a single RTX 3090: Docker GPU access, conversion of 1,022 tensors, and authenticated streaming inference. See the RTX guide for local timing samples.

[Host setup, explicit prepare/build/up/bench/down, OpenCode, Tailscale and VRAM release](../../docs/rtx.md).
