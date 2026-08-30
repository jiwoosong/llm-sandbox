# Patch provenance

- Source: `hashd1ve/qwen38-flash-next-one-dgx-spark`
- Commit: `bd16dce2017a498d65ca9370ee27ea929f3781e6`
- Checked: `2026-08-30`
- Patch scripts: MIT; see `LICENSE.upstream`
- SGLang QSA kernel: Apache-2.0; see `LICENSE.sglang`

Vendored files:

- `ple_mmap.py`: backs the FP8 PLE table with an NVMe mmap on GB10 unified memory.
- `qsa_sm121_triton.py`: installs the corrected SM121 QSA varlen fallback.
- `qsa_sm121_varlen.py`: Triton fallback from SGLang PR 36845.

The older SM120 gate-widening patch is intentionally excluded. It can silently
corrupt long-context decode on SM121. Revalidate all patch anchors, long-context
needle retrieval, and tool output before changing the base image digest.
