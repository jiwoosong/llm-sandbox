"""Chisel launch wiring without Docker, weights, or GPU execution."""
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
NAME = "qwen38-27b-vllm-yuanlin2004-chisel"


def test_chisel_preserves_profile_pins_and_separate_lifecycles(tmp_path):
    log = tmp_path / "docker.jsonl"
    docker = tmp_path / "docker"
    docker.write_text('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["DOCKER_LOG"], "a") as handle:
    handle.write(json.dumps(args) + "\\n")
if args[:2] == ["image", "inspect"]:
    sys.exit(int(os.environ.get("IMAGE_MISSING", "0")))
if args[:2] == ["container", "inspect"]:
    sys.exit(0 if os.environ.get("CONTAINER_PRESENT") else 1)
''')
    docker.chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}",
               DOCKER_LOG=str(log), HF_HOME=str(tmp_path / "hf"),
               LAB_PORT="8112", HF_TOKEN="test-secret")

    def invoke(action, overrides=None):
        return subprocess.run([str(ROOT / "lab"), action, NAME], cwd=ROOT,
                              env=env | (overrides or {}), capture_output=True, text=True)

    result = invoke("up")
    assert result.returncode == 0, result.stderr
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    server, = [call for call in calls if call[0] == "run"]
    assert "127.0.0.1:8112:8000" in server
    for option, value in {
        "--network": "llm-sandbox", "--tensor-parallel-size": "1",
        "--max-model-len": "262144", "--max-num-seqs": "4",
        "--max-num-batched-tokens": "16384", "--gpu-memory-utilization": "0.6",
        "--mamba-ssm-cache-dtype": "bfloat16", "--tool-call-parser": "qwen3_coder",
        "--revision": "f0b7c9e722f5565102fff8481c99e4d86ae099c7",
        "--tokenizer-revision": "f0b7c9e722f5565102fff8481c99e4d86ae099c7",
    }.items():
        assert server[server.index(option) + 1] == value
    assert json.loads(server[server.index("--speculative-config") + 1]) == {
        "method": "dflash", "model": "yuanlin2004/Qwen3.8-27B-Chisel-DFlash2-NVFP4-drafter",
        "revision": "57697fc07c2f7e6475017afbba088caa6cce4a6c", "num_speculative_tokens": 10}
    assert json.loads(server[server.index("--additional-config") + 1]) == {
        "chisel_gdn_replay": 8, "chisel_draft_vocab": "qwen3.8-27b-100k",
        "chisel_draft_vocab_fp8": True}
    assert json.loads(server[server.index("--default-chat-template-kwargs") + 1]) == {
        "enable_thinking": True, "reasoning_effort": "medium"}
    assert "HF_TOKEN" in server and "test-secret" not in str(calls)
    assert all(call[0] not in ("build", "pull", "stop", "rm") for call in calls)

    for condition in ("IMAGE_MISSING", "CONTAINER_PRESENT"):
        log.write_text("")
        assert invoke("up", {condition: "1"}).returncode != 0
        assert all(json.loads(line)[0] not in ("run", "pull", "build", "stop", "rm")
                   for line in log.read_text().splitlines())
    log.write_text("")
    assert invoke("build").returncode == 0
    assert invoke("down").returncode == 0
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert calls[0][:3] == ["build", "--platform", "linux/arm64"]
    assert all(call[0] not in ("run", "volume", "rm") for call in calls)
