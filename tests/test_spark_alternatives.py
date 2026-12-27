"""Single-GB10 launch and readiness checks without using Docker or the GPU."""
import json
import os
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
NAME = "hy41-flash-220b-a12b-warpgrid-cglab"
MODEL = "cglab-org/Hy4.1-flash-FITQ2-3.05bpw"
REVISION = "1675547d07c8fe11a415fd1ede8b1b2259fe11d2"


@pytest.fixture
def invoke(tmp_path):
    log = tmp_path / "calls.jsonl"
    docker = tmp_path / "docker"
    docker.write_text('''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
with open(os.environ["LOG"], "a") as f:
    f.write(json.dumps(a) + "\\n")
failure = os.environ["FAILURE"]
if a[:2] == ["image", "inspect"]:
    print("old" if failure == "stale" else "cglab-public/warpgrid@85b1c4dfdcb60afbbde892a70452f09ef8c8943d")
if a[:2] == ["container", "inspect"]:
    sys.exit(0 if failure == "exists" else 1)
if a[:2] == ["run", "--rm"] and failure == "prepare":
    sys.exit(1)
''')
    awk = tmp_path / "awk"
    awk.write_text('#!/bin/sh\nif [ "$FAILURE" = memory ]; then echo 95; else echo 110; fi\n')
    curl = tmp_path / "curl"
    curl.write_text('''#!/bin/bash
case "${!#}" in
    http://127.0.0.1:8006/health) [[ $FAILURE != unhealthy ]] ;;
    http://127.0.0.1:8006/v1/models) printf '{"data":[{"id":"%s"}]}' "$MODEL_ID" ;;
    *) exit 1 ;;
esac
''')
    for command in (docker, awk, curl):
        command.chmod(0o755)

    def run(action, failure=""):
        env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", LOG=str(log),
                   HF_HUB_CACHE=str(tmp_path / "hub"), HF_TOKEN="test-secret",
                   LAB_PORT="8006", FAILURE=failure, MODEL_ID="other" if failure == "different-model" else NAME)
        result = subprocess.run([str(ROOT / "lab"), action, NAME], cwd=ROOT, env=env,
                                text=True, capture_output=True)
        assert (result.returncode != 0) == bool(failure), result.stderr
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    return run


@pytest.mark.parametrize("failure", ["", "stale", "exists", "memory", "prepare"])
def test_warpgrid_launch(invoke, tmp_path, failure):
    calls = invoke("up", failure)
    assert not any(a[0] in {"stop", "rm", "pull", "build"} for a in calls)
    if failure:
        assert not any("--gpus" in a for a in calls)
        return
    prepare, server = [a for a in calls if a[0] == "run"]
    assert prepare[-2:] == [MODEL, REVISION]
    assert "HF_TOKEN" in prepare and "--gpus" not in prepare
    assert "test-secret" not in str(calls) and "HF_TOKEN" not in server
    assert "127.0.0.1:8006:8000" in server
    assert f"{tmp_path}/hub/models--{MODEL.replace('/', '--')}:/model:ro" in server
    for flag, value in {"--name": NAME, "--network": "llm-sandbox", "--served-model-name": NAME,
                        "--model": f"/model/snapshots/{REVISION}", "--max-seq": "262144",
                        "--max-slots": "4", "--draft-k": "3", "--kv-dtype": "fp8"}.items():
        assert server[server.index(flag) + 1] == value


@pytest.mark.parametrize("failure", ["", "unhealthy", "different-model"])
def test_warpgrid_readiness(invoke, failure):
    assert not invoke("status", failure)
