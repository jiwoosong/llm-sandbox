"""GPU-free checks for the launch, cache verification and container ownership."""

import json
import os
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
NAME = "mistral5-nano-95b-a7b-vllm-djordje"
MODEL = "mistralai/NemoChonk-Nano-95B-A7B-Preview"
REVISION = "8b1fcd46eae2d962c3ccdab0d1dc929990ac2a07"
TUNE = "d85f0c07b127ec36c74899fc0e0f1169c59ff29e"


def run_lab(tmp_path, action, case):
    docker = tmp_path / "docker"
    docker.write_text(r'''#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
with open("commands.jsonl", "a") as f:
    f.write(json.dumps(args) + "\n")
case = os.environ["CASE"]
if args[:2] == ["image", "inspect"]:
    print("old" if case == "old" else "Djordje-Stojanovic/dgx-spark-inferencetune@" + os.environ["TUNE"])
if args[:2] == ["container", "inspect"]:
    if case not in ("ours", "other") or args[-1].endswith("-prepare"):
        sys.exit(1)
    print("id", args[-1] if case == "ours" else "other")
if args[:2] == ["run", "--rm"]:
    if case == "failed":
        sys.exit(1)
    repo = args[-2].replace("/", "--")
    (pathlib.Path(os.environ["HF_HUB_CACHE"]) / ("models--" + repo)).mkdir()
''')
    docker.chmod(0o755)
    env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", TUNE=TUNE,
               CASE=case, MIN_FREE_GIB="0", LAB_PORT="8006", HF_TOKEN="sample-secret",
               HF_HUB_CACHE=str(tmp_path / "hub"))
    result = subprocess.run([str(ROOT / "lab"), action, NAME], env=env, cwd=tmp_path,
                            text=True, capture_output=True)
    calls = [json.loads(line) for line in (tmp_path / "commands.jsonl").read_text().splitlines()]
    return result, calls


def test_mistral_build_is_independent(tmp_path):
    result, calls = run_lab(tmp_path, "build", "")
    assert result.returncode == 0, result.stderr
    build, = calls
    assert build[:3] == ["build", "--platform", "linux/arm64"]
    assert f"TUNE_REVISION={TUNE}" in build
    assert any("nightly-5443de9e" in arg and "@sha256:c5386f49" in arg for arg in build)


@pytest.mark.parametrize("case", ["old", "other", "failed", ""])
def test_mistral_starts_only_after_preparation(tmp_path, case):
    result, calls = run_lab(tmp_path, "up", case)
    assert bool(result.returncode) == bool(case), result.stderr
    assert all(a[0] not in ("build", "stop", "pull", "rm") for a in calls)
    servers = [a for a in calls if a[:2] == ["run", "-d"]]
    if case:
        assert not servers
        return
    prepare, = [a for a in calls if a[:2] == ["run", "--rm"]]
    server, = servers
    assert prepare[-2:] == [MODEL, REVISION]
    assert "--gpus" not in prepare and "HF_TOKEN" in prepare
    assert "sample-secret" not in str(calls) and "HF_TOKEN" not in server
    code = prepare[prepare.index("-c") + 1]
    compile(code, "<mistral-preparation>", "exec")
    assert "weights.sha256" in code and "sha256sum" in code and "check=True" in code
    assert f"{tmp_path}/hub/models--{MODEL.replace('/', '--')}:/hfrepo:ro" in server
    assert "HF_HUB_OFFLINE=1" in server and f"/hfrepo/snapshots/{REVISION}" in server
    assert "MODE=fast" in server and f"SERVED_MODEL={NAME}" in server
    assert "127.0.0.1:8006:8000" in server and server[server.index("--network") + 1] == "llm-sandbox"
    assert all(f"io.llm-sandbox.owner={NAME}" in a for a in (prepare, server))


@pytest.mark.parametrize("case", ["ours", "other", "absent"])
def test_mistral_down_only_removes_owned_container(tmp_path, case):
    result, calls = run_lab(tmp_path, "down", case)
    assert bool(result.returncode) == (case == "other")
    assert [a for a in calls if a[0] == "rm"] == ([["rm", "-f", "id"]] if case == "ours" else [])
