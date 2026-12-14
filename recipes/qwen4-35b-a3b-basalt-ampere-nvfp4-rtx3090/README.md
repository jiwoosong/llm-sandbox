# Qwen4-35B-A3B NVFP4 / RTX 3090

- Target: Linux amd64, one RTX 3090 (`sm_86`); not the ARM64 DGX Spark runtime.
- Engine: [basalt-ampere v0.7.2-ampere.1](https://github.com/dunkman/Basalt-Ampere/releases/tag/v0.7.2-ampere.1); release archive SHA-256 pinned in Dockerfile.
- Model: `model.json` pins the same 32.02GiB NVFP4 pack used by the other RTX recipe.
- Defaults: 32K context, INT8 KV, one request, lazy load, 300-second idle unload; engine flags live in `basalt_config.json`.
- Host API: `http://127.0.0.1:18080/v1`; local admin: `http://127.0.0.1:18081`.
- The gateway shares only inference endpoints with the `llm-sandbox` Docker network; the engine stays on the recipe's private network.
- Configuration and software pins are reproducible; Docker GPU boot and benchmarks remain unverified for this imported recipe.

[Host setup, explicit prepare/build/up/bench/down, OpenCode, Tailscale and VRAM release](../../docs/rtx.md).
