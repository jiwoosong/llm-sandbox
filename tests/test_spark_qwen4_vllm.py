"""Protect NVIDIA's single-Spark Qwen4 contract without starting any containers."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
NAME = "qwen4-35b-a3b-vllm-nvidia"
DIR = ROOT / "recipes" / NAME
REVISION = "b5e5f103d0413640b83981af5b9cb932fd0e6d53"


@pytest.mark.parametrize("failure,driver", [
    ("", "580.196.07"), ("", "595.01"), ("", ""),
    ("stale", ""), ("exists", ""), ("memory", ""), ("prepare", ""),
])
def test_nvidia_single_spark_qwen4(tmp_path, failure, driver):
    log = tmp_path / "docker.jsonl"
    docker = tmp_path / "docker"
    docker.write_text('''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
with open(os.environ["LOG"], "a") as f:
    f.write(json.dumps(a) + "\\n")
failure = os.environ["FAILURE"]
if a[:2] == ["image", "inspect"]:
    print("stale" if failure == "stale" else "f247de72ba79b767ef778ec3b8ae042f77f56c13")
if a[:2] == ["container", "inspect"]:
    sys.exit(0 if failure == "exists" else 1)
if a[:2] == ["run", "--rm"] and failure == "prepare":
    sys.exit(1)
''')
    docker.chmod(0o755)
    smi = tmp_path / "nvidia-smi"
    smi.write_text('#!/bin/sh\n[ -n "$TEST_DRIVER" ] || exit 1\necho "$TEST_DRIVER"\n')
    smi.chmod(0o755)
    awk = tmp_path / "awk"
    awk.write_text('#!/bin/sh\nif [ "$FAILURE" = memory ]; then echo 95; else echo 110; fi\n')
    awk.chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", LAB_PORT="8006",
               HF_TOKEN="test-secret", HF_HUB_CACHE=str(tmp_path / "hub"), LOG=str(log),
               FAILURE=failure, TEST_DRIVER=driver)
    result = subprocess.run([str(ROOT / "lab"), "up", NAME], env=env,
                            text=True, capture_output=True)
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert (result.returncode != 0) == bool(failure), result.stderr
    assert not any(a[0] in {"build", "stop", "rm", "pull"} for a in calls)
    if failure:
        assert not any("--gpus" in a for a in calls)
        return
    prepare, server = [a for a in calls if a[0] == "run"]
    assert ("--language-model-only" in server) == (driver != "595.01")
    assert prepare[-3:] == ["/prepare.py", "RadixArk/Qwen4-35B-A3B-NVFP4", REVISION]
    assert "HF_TOKEN" in prepare and "--gpus" not in prepare
    assert "test-secret" not in str(calls) and "HF_TOKEN" not in server
    assert "127.0.0.1:8006:8000" in server and "HF_HUB_OFFLINE=1" in server
    assert f"{tmp_path}/hub/models--RadixArk--Qwen4-35B-A3B-NVFP4:/model:ro" in server
    assert server[server.index(f"lab/{NAME}") + 1] == f"/model/snapshots/{REVISION}"
    for flag, value in {"--name": NAME, "--network": "llm-sandbox", "--served-model-name": NAME,
                        "--tensor-parallel-size": "1", "--max-model-len": "auto", "--max-num-seqs": "8",
                        "--moe-backend": "marlin", "--attention-config.indexer_kv_dtype": "fp8",
                        "--tool-call-parser": "qwen4", "--reasoning-parser": "qwen4",
                        "--tokenizer-mode": "qwen4", "--kv-cache-dtype": "fp8"}.items():
        assert server[server.index(flag) + 1] == value
    assert {"--trust-remote-code", "--enable-auto-tool-choice", "--exclude-tools-when-tool-choice-none"} <= set(server)
    assert json.loads(server[server.index("--speculative-config") + 1]) == {
        "method": "mtp", "num_speculative_tokens": 3, "index_share_for_mtp_iteration": True,
        "draft_lm_head_quantization": "nvfp4",
    }


def test_verify_rejects_modified_code_and_incomplete_download(tmp_path):
    prepare = runpy.run_path(str(DIR / "prepare.py"))
    checksums = prepare["CHECKSUMS"]
    assert len(checksums) == 11 and "tokenization_qwen4.py" in checksums
    for name in checksums:
        (tmp_path / name).write_bytes(b"verified")
        checksums[name] = hashlib.sha256(b"verified").hexdigest()
    (tmp_path / "tokenizer-compat").mkdir()
    for name in ("model.safetensors.index.json", "tiktoken.model", "tokenizer-compat/tokenizer.json"):
        (tmp_path / name).touch()
    for i in range(1, 11):
        (tmp_path / f"model-{i:05d}-of-00011.safetensors").touch()
    with pytest.raises(SystemExit, match="missing model-00011"):
        prepare["verify"](tmp_path)
    (tmp_path / "model-00011-of-00011.safetensors").touch()
    prepare["verify"](tmp_path)
    (tmp_path / "tokenization_qwen4.py").write_bytes(b"changed")
    with pytest.raises(SystemExit, match="checksum mismatch: tokenization_qwen4.py"):
        prepare["verify"](tmp_path)
