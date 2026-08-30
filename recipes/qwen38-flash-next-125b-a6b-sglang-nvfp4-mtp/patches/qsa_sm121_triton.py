#!/usr/bin/env python3
"""Install the corrected SM121 QSA varlen fallback from SGLang PR 36845.

Vendored from hashd1ve/qwen38-flash-next-one-dgx-spark at commit bd16dce.
"""
import sys

GATE_WIDENED = "if not (is_sm100_supported() or is_sm120_supported()):"

ANCHOR = """    try:
        from flash_attn import flash_attn_varlen_func
"""

HUNK = """    from sglang.srt.utils import is_sm121

    if is_sm121():
        from sglang.srt.layers.attention.qsa.sm121_varlen import (
            qsa_sm121_varlen_attention,
        )

        return qsa_sm121_varlen_attention
""" + ANCHOR


def main(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        src = f.read()
    if "qsa.sm121_varlen" in src:
        print("ALREADY PATCHED:", path)
        return 0
    if GATE_WIDENED in src:
        print("ERROR: old SM120 gate-widening patch is present")
        return 1
    n = src.count(ANCHOR)
    if n != 1:
        print(f"ERROR: expected 1 varlen fallback anchor, found {n}")
        return 1
    with open(path, "w", encoding="utf-8") as f:
        f.write(src.replace(ANCHOR, HUNK, 1))
    print("PATCHED:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
