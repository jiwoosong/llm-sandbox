"""Check the Diffbot launch without a network, Docker daemon or GPU."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "muse-glimmer15-30b-vllm-diffbot"
DIR = ROOT / "recipes" / NAME
REVISION = "2be9041faac66e0b8eb0768fc2af0ea63382e639"


@pytest.fixture
def docker(tmp_path):
    exe = tmp_path / "docker"
    log = tmp_path / "calls"
    exe.write_text('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["LOG"], "a") as f:
    print(json.dumps(args), file=f)
if args[:2] == ["image", "inspect"]:
    print("diffbot/Muse-Glimmer-1.5-30B@" + os.environ["REVISION"])
if args[:2] == ["container", "inspect"]:
    sys.exit(1)
if args[0] == "run" and "--rm" in args:
    sys.exit(int(os.environ.get("PREPARE_RC", "0")))
''')
    exe.chmod(0o755)

    def run(action, **overrides):
        env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", LOG=str(log),
                   HF_HUB_CACHE=str(tmp_path / "hub"), HF_TOKEN="test-secret",
                   REVISION=REVISION, MIN_FREE_GIB="0", LAB_PORT="8006")
        result = subprocess.run([str(ROOT / "lab"), action, NAME], cwd=ROOT,
                                env=env | overrides, capture_output=True, text=True)
        return result, [json.loads(line) for line in log.read_text().splitlines()]

    return run


def test_muse_launch_keeps_both_checkpoints_and_diffbot_drafter(docker):
    result, calls = docker("up")
    assert result.returncode == 0, result.stderr
    prep, serve = [args for args in calls if args[0] == "run"]
    assert "--gpus" not in prep and "HF_TOKEN" in prep
    assert "test-secret" not in str(calls) and "HF_TOKEN" not in serve
    assert not any(c[0] in ("build", "pull", "stop", "rm") for c in calls)
    base, bf16, fp4, stack, revision = prep[-5:]
    assert (base, stack, revision) == ("meta-models/Muse-Glimmer-1.5-30B",
                                       "diffbot/Muse-Glimmer-1.5-30B", REVISION)
    assert f"/target/snapshots/{bf16}" in serve
    assert f"G15_NVFP4=/quant/snapshots/{fp4}" in serve
    assert all(any(arg.endswith(f":/{mount}:ro") for arg in serve)
               for mount in ("target", "quant", "draft"))
    assert "127.0.0.1:8006:8000" in serve
    assert serve[serve.index("--network") + 1] == "llm-sandbox"
    assert serve[serve.index("--served-model-name") + 1] == NAME
    assert serve[serve.index("--tool-call-parser") + 1] == "muse_glimmer"
    spec = json.loads(serve[serve.index("--speculative-config") + 1])
    assert spec["model"] == f"/draft/snapshots/{revision}/drafter"
    assert spec["num_speculative_tokens_per_batch_size"] == [[1, 1, 23], [2, 16, 15]]
    assert f"N13_ROWS={spec['num_speculative_tokens'] + 1}" in (DIR / "serve.env").read_text()


@pytest.mark.parametrize("settings", [{"PREPARE_RC": "2"}, {"REVISION": "old"}, {"MIN_FREE_GIB": "99999"}])
def test_muse_does_not_start_on_failed_preflight(docker, settings):
    result, calls = docker("up", **settings)
    assert result.returncode != 0
    assert not any("-d" in args for args in calls)


def test_muse_build_fetches_only_pinned_stack(docker):
    result, calls = docker("build")
    assert result.returncode == 0
    build, = calls
    assert build[:3] == ["build", "--platform", "linux/arm64"]
    assert f"DIFFBOT_REVISION={REVISION}" in build
    dockerfile = (DIR / "Dockerfile").read_text()
    assert "recipe/dgx-spark/stack/*" in dockerfile and "drafter/" not in dockerfile


def test_muse_draft_must_be_readable_inside_the_repo_mount(tmp_path, monkeypatch):
    snapshot = tmp_path / "repo" / "snapshots" / REVISION
    draft = snapshot / "drafter"
    draft.mkdir(parents=True)
    (draft / "config.json").write_text("{}")
    (draft / "model.safetensors.index.json").write_text('{"weight_map":{"a":"weights"}}')
    blob = tmp_path / "repo" / "blob"
    blob.write_bytes(b"example")
    (draft / "weights").symlink_to(blob)
    hub = types.SimpleNamespace(snapshot_download=lambda *args, **kwargs: snapshot)
    monkeypatch.setitem(sys.modules, "huggingface_hub", hub)
    prepare = runpy.run_path(str(DIR / "prepare.py"))["prepare"]
    prepare("diffbot/Muse-Glimmer-1.5-30B", REVISION, draft=True)
    (draft / "weights").unlink()
    (draft / "weights").symlink_to(blob.rename(tmp_path / "elsewhere"))
    with pytest.raises(ValueError, match="inaccessible"):
        prepare("diffbot/Muse-Glimmer-1.5-30B", REVISION, draft=True)
