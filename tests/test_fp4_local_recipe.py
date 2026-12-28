"""NVIDIA FP4-Local/eugr recipe wiring; no Docker daemon or downloads required."""
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "qwen38-flash-next-125b-a6b-vllm-eugr-fp4-local"
CACHE_PREFIX = "qwen38-flash-next-125b-a6b-vllm-fp4-local-mtp"
REVISION = "b9ce18a6887e18c089fdea8509a33e63429a3300"


@pytest.fixture
def docker_stub(tmp_path):
    log = tmp_path / "docker.jsonl"
    docker = tmp_path / "docker"
    docker.write_text('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["DOCKER_LOG"], "a") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["image", "inspect"]:
    sys.exit(int(os.environ.get("IMAGE_MISSING", "0")))
if args[:2] == ["container", "inspect"]:
    sys.exit(0 if os.environ.get("CONTAINER_PRESENT") else 1)
''')
    docker.chmod(0o755)
    return log, dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}",
                     DOCKER_LOG=str(log), HF_HOME=str(tmp_path / "hf"), LAB_PORT="8125")


def invoke(action, env):
    return subprocess.run([str(ROOT / "lab"), action, NAME], env=env,
                          capture_output=True, text=True, cwd=ROOT)


def test_eugr_launch_flags_and_no_implicit_build(docker_stub):
    log, env = docker_stub
    env["HF_TOKEN"] = "test-secret"
    result = invoke("up", env)
    assert result.returncode == 0, result.stderr
    commands = [json.loads(line) for line in log.read_text().splitlines()]
    server, = [args for args in commands if args[0] == "run"]
    assert "127.0.0.1:8125:8000" in server
    for option, value in {
        "--network": "llm-sandbox", "--revision": REVISION,
        "--tokenizer-revision": REVISION, "--load-format": "b12x",
        "--quantization": "modelopt_mixed", "--kv-cache-dtype": "fp8",
        "--max-model-len": "262144", "--max-num-batched-tokens": "4096",
        "--gpu-memory-utilization": "0.8", "--tool-call-parser": "qwen3_xml",
    }.items():
        assert server[server.index(option) + 1] == value
    assert json.loads(server[server.index("--speculative-config") + 1]) == {
        "method": "mtp", "num_speculative_tokens": 4}
    assert "VLLM_ENGINE_READY_TIMEOUT_S=3600" in server
    assert "PYTORCH_ALLOC_CONF=per_process_memory_fraction:0.8" in server
    assert "VLLM_PLE_TABLE_MEMORY=disk" in server
    assert "B12X_DISK_BACKEND=io_uring" in server
    assert f"{env['HF_HOME']}:/root/.cache/huggingface" in server
    for suffix, destination in {
        "vllm": "/root/.cache/vllm", "flashinfer": "/root/.cache/flashinfer",
        "triton": "/root/.triton", "b12x": "/root/.cache/b12x",
    }.items():
        assert f"{CACHE_PREFIX}-{suffix}:{destination}" in server
    assert server[server.index("--served-model-name") + 1] == NAME
    assert "HF_TOKEN" in server and "test-secret" not in str(commands)
    assert all(args[0] not in ("build", "pull", "stop", "rm") for args in commands)
    assert "--language-only" not in server


@pytest.mark.parametrize("condition", ["IMAGE_MISSING", "CONTAINER_PRESENT"])
def test_up_rejects_unready_lifecycle_without_launch(docker_stub, condition):
    log, env = docker_stub
    env[condition] = "1"
    assert invoke("up", env).returncode != 0
    assert all(json.loads(line)[0] not in ("run", "build", "pull", "stop", "rm")
               for line in log.read_text().splitlines())


def test_build_and_down_keep_separate_lifecycles(docker_stub):
    log, env = docker_stub
    assert invoke("build", env).returncode == 0
    assert invoke("down", env).returncode == 0
    commands = [json.loads(line) for line in log.read_text().splitlines()]
    assert commands[0][:3] == ["build", "--platform", "linux/arm64"]
    assert all(args[0] not in ("run", "rm", "volume") for args in commands)
    dockerfile = (ROOT / "recipes" / NAME / "Dockerfile").read_text()
    assert "eugr/spark-vllm-b12x@sha256:19ab778dd57f019c44caf5df91a671cf688923d1ca9fa8ce92be0c9acb46d215" in dockerfile
    assert 'ENTRYPOINT ["vllm", "serve"]' in dockerfile
