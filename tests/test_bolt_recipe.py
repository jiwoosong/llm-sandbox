"""Bolt preparation must succeed before GPU launch; never chain build or teardown."""
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "nemotron35-bolt-74b-a9b-tensorfold-miaai"


@pytest.mark.parametrize("failure", ["", "image", "stale", "existing", "prepare"])
def test_bolt_lifecycle_and_prepare_failure(tmp_path, failure):
    log = tmp_path / "commands.jsonl"
    docker = tmp_path / "docker"
    docker.write_text('''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
with open(os.environ["DOCKER_LOG"], "a") as f:
    f.write(json.dumps(a) + "\\n")
failure = os.environ["FAILURE"]
if a[:2] == ["image", "inspect"]:
    if failure == "image": sys.exit(1)
    if "--format" in a:
        print("stale" if failure == "stale" else "MiaAI-Lab/Nemotron-3.5-Bolt-TensorFold-DGX-Spark@6b064a31dd47e4f959e9041d6129eb2bad830481")
if a[:2] == ["container", "inspect"]:
    sys.exit(0 if failure == "existing" else 1)
if a[:2] == ["run", "--rm"] and failure == "prepare": sys.exit(1)
''')
    docker.chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}",
               DOCKER_LOG=str(log), FAILURE=failure, MIN_FREE_GIB="0",
               HF_HUB_CACHE=str(tmp_path / "hub"), HF_TOKEN="test-secret",
               LAB_PORT="8911")
    result = subprocess.run([str(ROOT / "lab"), "up", NAME], cwd=ROOT,
                            env=env, capture_output=True, text=True)
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert (result.returncode != 0) == bool(failure), result.stderr
    assert all(a[0] not in ("build", "pull", "stop", "rm") for a in calls)
    servers = [a for a in calls if a[:2] == ["run", "-d"]]
    if failure:
        assert not servers
    else:
        server, = servers
        prepare, = [a for a in calls if a[:2] == ["run", "--rm"]]
        assert calls.index(prepare) < calls.index(server)
        assert "--gpus" not in prepare
        assert "HF_TOKEN" in prepare and "test-secret" not in str(calls)
        assert "HF_TOKEN" not in server
        assert "127.0.0.1:8911:8000" in server
        assert server[server.index("--network") + 1] == "llm-sandbox"
        assert f"{env['HF_HUB_CACHE']}:/hf/hub:ro" in server
        assert "HF_HUB_OFFLINE=1" in server
