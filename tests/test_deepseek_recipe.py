"""Check the MiaAI and JANGHT recipes without downloading weights or touching Docker."""
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "deepseek-v4-flash-0731-284b-a13b-vllm-miaai-reap216"
CACHE_PREFIX = "deepseek-v4-flash-0731-284b-a13b-reap216-vllm-exl3-k3-dspark"


def test_mia_build_checks_tilelang_after_pinned_tool_fix():
    dockerfile = (ROOT / "recipes" / NAME / "Dockerfile").read_text()
    assert "'xgrammar==0.2.4' 'transformers==5.13.1' &&" in dockerfile
    assert "python -c 'import tilelang, xgrammar, transformers;" in dockerfile


@pytest.fixture
def docker_stub(tmp_path):
    log = tmp_path / "docker.jsonl"
    exe = tmp_path / "docker"
    exe.write_text("""#!/usr/bin/env python3
import json, os, sys
with open(os.environ["DOCKER_LOG"], "a") as handle:
    handle.write(json.dumps(sys.argv[1:]) + "\\n")
args = sys.argv[1:]
if args[:2] == ["container", "inspect"]:
    sys.exit(1)
if args[:2] == ["image", "inspect"]:
    sys.exit(int(os.environ.get("IMAGE_MISSING", "0")))
""")
    exe.chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}",
               DOCKER_LOG=str(log), HF_HOME=str(tmp_path / "hf"), LAB_PORT="8003")
    return log, env


def call_lab(action, env):
    return subprocess.run([str(ROOT / "lab"), action, NAME], env=env,
                          capture_output=True, text=True, cwd=ROOT)


def test_mia_launch_matches_profile_and_keeps_caches(docker_stub):
    log, env = docker_stub
    result = call_lab("up", env)
    assert result.returncode == 0, result.stderr
    commands = [json.loads(line) for line in log.read_text().splitlines()]
    runs = [args for args in commands if args[0] == "run"]
    assert len(runs) == 1
    args = runs[0]
    values = [args[i + 1] for i, value in enumerate(args[:-1]) if value == "-e"]
    for expected in ("MAX_MODEL_LEN=384000", "MAX_NUM_SEQS=1",
                     "MAX_NUM_BATCHED_TOKENS=8224", "GPU_MEMORY_UTILIZATION=0.94",
                     "DSPARK_DRAFT_EXPERTS=64", "DSPARK_TOKENS=5",
                     "VERIFY_MODEL_CHECKSUMS=1", "VLLM_DSV4_PADDED_NVFP4=0",
                     "DEFAULT_CHAT_TEMPLATE_KWARGS_THINKING=true"):
        assert expected in values
    assert "127.0.0.1:8003:8000" in args
    assert args[args.index("--network") + 1] == "llm-sandbox"
    assert f"{CACHE_PREFIX}-models:/models" in args
    assert f"{CACHE_PREFIX}-runtime-cache:/cache" in args
    assert f"SERVED_MODEL_NAME={NAME}" in args
    assert not any("DSV4_ABLATE" in value for value in values)
    assert "--restart" not in args
    assert not any(c[0] in ("build", "pull") for c in commands)


def test_mia_up_requires_build(docker_stub):
    log, env = docker_stub
    env["IMAGE_MISSING"] = "1"
    result = call_lab("up", env)
    assert result.returncode != 0
    assert "./lab build" in result.stderr
    assert all(json.loads(line)[0] != "run" for line in log.read_text().splitlines())


def test_mia_down_is_idempotent(docker_stub):
    log, env = docker_stub
    result = call_lab("down", env)
    assert result.returncode == 0
    assert "already stopped" in result.stdout
    assert all(json.loads(line)[0] not in ("rm", "volume") for line in log.read_text().splitlines())


@pytest.mark.parametrize("action", ["up", "down"])
def test_janght_does_not_interrupt_another_start_or_stop(tmp_path, action):
    import fcntl

    recipe = "deepseek-v41-flash-1214-552b-a16b-janght-lab"
    state = tmp_path / ".cache" / "llm-sandbox" / recipe
    state.mkdir(parents=True)
    with (state / "lifecycle.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run([ROOT / "lab", action, recipe], cwd=ROOT, text=True,
                                capture_output=True, env=dict(os.environ, HOME=str(tmp_path)), timeout=5)
    assert result.returncode != 0
    assert "Another start or stop is in progress" in result.stderr


def test_janght_down_without_a_pid_is_idempotent(tmp_path):
    recipe = "deepseek-v41-flash-1214-552b-a16b-janght-lab"
    for _ in range(2):
        subprocess.run([ROOT / "lab", "down", recipe], cwd=ROOT, check=True,
                       env=dict(os.environ, HOME=str(tmp_path)), timeout=5)
