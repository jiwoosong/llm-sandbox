# Qwen4-35B-A3B NVFP4 / RTX 4090

- Target: Linux amd64, one RTX 4090 (`sm_89`); not the ARM64 DGX Spark runtime.
- Engine: [basalt-ada v0.7.3-ada.3](https://github.com/KurrynDev13/Basalt-Ada/releases/tag/v0.7.3-ada.3); release archive SHA-256 pinned in Dockerfile.
- Model: `model.json` pins the same 32.02GiB NVFP4 pack used by the other RTX recipe.
- Defaults: 32K context, INT8 KV, one request, lazy load, 300-second idle unload; engine flags live in `basalt_config.json`.
- Host API: `http://127.0.0.1:18090/v1`; local admin: `http://127.0.0.1:18091`.
- The gateway shares only inference endpoints with the `llm-sandbox` Docker network; the engine stays on the recipe's private network.
- Configuration and software pins are reproducible; Docker GPU boot and benchmarks remain unverified for this imported recipe.

[Host setup, explicit prepare/build/up/bench/down, OpenCode, Tailscale and VRAM release](../../docs/rtx.md).
