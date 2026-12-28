"""GLM preparation failure and offline serving wiring, without model downloads."""
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "glm53-flash-320b-a18b-vllm-gitcommit90"
RECIPE = ROOT / "recipes" / NAME


@pytest.fixture
def docker_stub(tmp_path):
    log = tmp_path / "docker.jsonl"
    exe = tmp_path / "docker"
    exe.write_text('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["DOCKER_LOG"], "a") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["image", "inspect"]:
    sys.exit(int(os.environ.get("IMAGE_MISSING", "0")))
if args[:2] == ["container", "inspect"]:
    sys.exit(0 if os.environ.get("CONTAINER_PRESENT") else 1)
if args[0] == "run" and "--rm" in args:
    sys.exit(int(os.environ.get("PREPARE_RC", "0")))
''')
    exe.chmod(0o755)
    return log, dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}",
                     DOCKER_LOG=str(log), HF_HUB_CACHE=str(tmp_path / "hub"),
                     LAB_PORT="8110")


def invoke(action, env):
    return subprocess.run([str(ROOT / "lab"), action, NAME], cwd=ROOT, env=env,
                          capture_output=True, text=True)


def commands(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_pinned_preparation_precedes_offline_bridge_launch(docker_stub):
    log, env = docker_stub
    result = invoke("up", env)
    assert result.returncode == 0, result.stderr
    prep, server = [args for args in commands(log) if args[0] == "run"]
    assert "--gpus" not in prep
    assert prep[-4:] == ["turboderp/GLM-5.3-Flash-exl3",
                         "51058cd551c7e570d87bd32a4adee720edce2349",
                         "incoai/GLM-5.3-Flash-DFlash2",
                         "6cc6c481eee930a5139619ed919f78726371adbc"]
    assert f"{env['HF_HUB_CACHE']}:/hf/hub:ro" in server
    assert "127.0.0.1:8110:8000" in server
    assert server[server.index("--network") + 1] == "llm-sandbox"
    assert "HF_HUB_OFFLINE=1" in (RECIPE / "serve.env").read_text()
    assert not any(args[0] in ("pull", "build", "stop", "rm") for args in commands(log))


@pytest.mark.parametrize("failure", ["PREPARE_RC", "IMAGE_MISSING", "CONTAINER_PRESENT"])
def test_failure_does_not_start_gpu_server(docker_stub, failure):
    log, env = docker_stub
    env[failure] = "1"
    assert invoke("up", env).returncode != 0
    assert not any("--gpus" in args for args in commands(log))


def test_runtime_passes_pinned_draft_and_general23_flags(tmp_path):
    # Do not import/execute the image's patch; intercept its interpreter and vLLM.
    (tmp_path / "python3").write_text("#!/bin/sh\nexit 0\n")
    (tmp_path / "python3").chmod(0o755)
    (tmp_path / "vllm").write_text("#!/bin/bash\nprintf '%s\\0' \"$@\"\n")
    (tmp_path / "vllm").chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}",
               MODEL_PATH="/hf/hub/target/snapshots/pinned",
               DRAFT_PATH="/hf/hub/draft/snapshots/pinned", SERVED_MODEL=NAME)
    result = subprocess.run(["bash", str(RECIPE / "serve.sh")], env=env,
                            capture_output=True, check=True)
    args = result.stdout.decode().split("\0")[:-1]
    assert args[:2] == ["serve", env["MODEL_PATH"]]
    assert args[args.index("--max-model-len") + 1] == "262144"
    assert args[args.index("--max-num-seqs") + 1] == "4"
    assert args[args.index("--kv-cache-dtype") + 1] == "fp8"
    spec = json.loads(args[args.index("--speculative-config") + 1])
    assert spec["model"] == env["DRAFT_PATH"]
    assert spec["num_speculative_tokens"] == 5
    assert spec["rejection_sample_method"] == "standard"
