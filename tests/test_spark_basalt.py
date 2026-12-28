"""Exercise the Basalt Docker lifecycle without a daemon, network, or weights."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
RECIPES = [
    "qwen4-35b-a3b-basalt-lab",
    "mistral5-nano-95b-a7b-basalt-lab",
    "mistral5-nano-95b-a7b-basalt-lab-unbound",
]


@pytest.fixture(params=RECIPES)
def lab(request, tmp_path):
    name = request.param
    shutil.copy2(ROOT / "lab", tmp_path)
    recipe = tmp_path / "recipes" / name / "recipe.sh"
    recipe.parent.mkdir(parents=True)
    source = (ROOT / "recipes" / name / "recipe.sh").read_text()
    # Check a tiny pack with real sha256sum, while retaining the production launch logic.
    digest = hashlib.sha256(b"fixture").hexdigest()
    source, count = re.subn(r'MODEL_SHA256="[a-f0-9]{64}"', f'MODEL_SHA256="{digest}"', source)
    assert count == 1
    recipe.write_text(source)
    docker = tmp_path / "docker"
    docker.write_text(r'''#!/usr/bin/env python3
import json, os, pathlib, sys
a = sys.argv[1:]
with open("calls.jsonl", "a") as f:
    f.write(json.dumps(a) + "\n")
case = os.environ["CASE"]
if a[:2] == ["image", "inspect"]:
    print("stale" if case == "stale" else "v0.11.0")
if a[:2] == ["container", "inspect"]:
    if case not in ("owned", "foreign") or a[-1].endswith("-prepare"):
        sys.exit(1)
    print("container-id", a[-1] if case == "owned" else "someone-else")
if a[:2] == ["run", "--rm"]:
    if case == "download-failed":
        sys.exit(1)
    repo, filename, flag, revision = a[a.index("download") + 1:]
    assert flag == "--revision" and len(revision) == 40
    root = pathlib.Path(os.environ["HF_HUB_CACHE"]) / ("models--" + repo.replace("/", "--"))
    pack = root / "snapshots" / revision / filename
    pack.parent.mkdir(parents=True, exist_ok=True)
    blob = root / "blob"
    blob.write_bytes(b"corrupt" if case == "corrupt" else b"fixture")
    pack.symlink_to(blob)
''')
    curl = tmp_path / "curl"
    curl.write_text('#!/bin/sh\n[ "$CASE" != offline ] || exit 7\nprintf "%s" "$MODELS"\n')
    for program in (docker, curl):
        program.chmod(0o755)

    def run(action, case="", *, alias=name, state="loaded"):
        models = {"data": [{"id": alias, "status": {"value": state}}]}
        env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", CASE=case,
                   HF_HUB_CACHE=str(tmp_path / "hub"), HF_TOKEN="test-secret",
                   LAB_PORT="8006", MIN_FREE_GIB="0", MODELS=json.dumps(models))
        result = subprocess.run(["./lab", action, name], cwd=tmp_path, env=env,
                                capture_output=True, text=True)
        log = tmp_path / "calls.jsonl"
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        return result, calls
    return name, run


def test_basalt_build_only_prepares_arm64_image(lab):
    name, run = lab
    result, calls = run("build")
    assert result.returncode == 0, result.stderr
    build, = calls
    assert build[:3] == ["build", "--platform", "linux/arm64"]
    assert "BASALT_VERSION=v0.11.0" in build and f"lab/{name}" in build
    assert any(a.startswith("BASE_IMAGE=nvcr.io/nvidia/cuda:13.0.2-runtime-ubuntu24.04@sha256:")
               for a in build)


@pytest.mark.parametrize("case", ["stale", "foreign", "download-failed", "corrupt", ""])
def test_basalt_launch_requires_verified_pack(lab, case):
    name, run = lab
    result, calls = run("up", case)
    assert bool(result.returncode) == bool(case), result.stderr
    assert all(a[0] not in ("build", "pull", "rm", "stop") for a in calls)
    assert "test-secret" not in str(calls)
    starts = [a for a in calls if a[:2] == ["run", "-d"]]
    if case:
        assert not starts
        return
    server, = starts
    prepare, = [a for a in calls if a[:2] == ["run", "--rm"]]
    for command in (prepare, server):
        assert f"io.llm-sandbox.owner={name}" in command
    assert "--gpus" not in prepare and "HF_TOKEN" in prepare
    assert "HF_TOKEN" not in server and "127.0.0.1:8006:8000" in server
    assert server.count("-p") == 1 and "--read-only" in server
    assert "/blob,dst=/models/" in server[server.index("--mount") + 1]
    assert server[server.index("--mount") + 1].endswith(".basalt,readonly")
    for flag, value in [("--name", name), ("--alias", name), ("--network", "llm-sandbox"),
                        ("--allowed-host", name), ("--web-host", "127.0.0.1"),
                        ("--web-port", "8081"), ("--vision", "dynamic")]:
        assert server[server.index(flag) + 1] == value


def test_basalt_cached_pack_skips_download_and_rechecks_sha256(lab, tmp_path):
    _, run = lab
    result, cold = run("up")
    assert result.returncode == 0, result.stderr
    result, warm = run("up", "download-failed")
    assert result.returncode == 0, result.stderr
    assert [a[:2] for a in warm[len(cold):] if a[0] == "run"] == [["run", "-d"]]

    # Keep the same size and revision, so only the checksum exposes the corruption.
    next((tmp_path / "hub").glob("models--*/blob")).write_bytes(b"corrupt")
    result, calls = run("up", "download-failed")
    assert result.returncode != 0
    assert not any(a[0] == "run" for a in calls[len(warm):])


def test_basalt_offline_status_skips_json_parser(lab, tmp_path):
    _, run = lab
    python = tmp_path / "python3"
    python.write_text("#!/bin/sh\ntouch parser-ran\n")
    python.chmod(0o755)
    assert run("status", "offline")[0].returncode != 0
    assert not (tmp_path / "parser-ran").exists()


def test_basalt_ready_requires_expected_loaded_alias(lab):
    _, run = lab
    assert run("status")[0].returncode == 0
    assert run("status", state="loading")[0].returncode != 0
    assert run("status", alias="another")[0].returncode != 0


@pytest.mark.parametrize("case", ["owned", "foreign", "absent"])
def test_basalt_down_checks_ownership(lab, case):
    _, run = lab
    result, calls = run("down", case)
    assert bool(result.returncode) == (case == "foreign")
    removed = [a for a in calls if a[0] == "rm"]
    assert removed == ([["rm", "-f", "container-id"]] if case == "owned" else [])
