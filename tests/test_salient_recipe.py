"""Pinned Salient wiring and cache visibility, without models or a GPU."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "qwen38-flash-next-125b-a6b-vllm-salient"
RECIPE = ROOT / "recipes" / NAME
REVISION = "fc694b54fb0174e0913e6adf86691ef85a4ead47"
COMMIT = "7432036e7d549ed266d16832c43ea960f2cb7d55"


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
    if "--format" in args:
        print("salient-data/qwen38-next-dgx-recipe@" + os.environ["UPSTREAM"])
    sys.exit(int(os.environ.get("IMAGE_MISSING", "0")))
if args[:2] == ["container", "inspect"]:
    sys.exit(0 if os.environ.get("CONTAINER_PRESENT") else 1)
if args[0] == "run" and "--rm" in args:
    sys.exit(int(os.environ.get("PREPARE_RC", "0")))
''')
    exe.chmod(0o755)
    return log, dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}",
                     DOCKER_LOG=str(log), UPSTREAM=COMMIT, MIN_FREE_GIB="0",
                     HF_HUB_CACHE=str(tmp_path / "hub"), LAB_PORT="8126")


def invoke(action, env):
    return subprocess.run([str(ROOT / "lab"), action, NAME], cwd=ROOT, env=env,
                          capture_output=True, text=True)


def commands(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def test_up_prepares_then_starts_offline_with_pinned_settings(docker_stub):
    log, env = docker_stub
    result = invoke("up", env)
    assert result.returncode == 0, result.stderr
    prep, server = [args for args in commands(log) if args[0] == "run"]
    assert "--gpus" not in prep
    assert prep[-2:] == ["nvidia/Qwen3.8-Flash-Next-NVFP4", REVISION]
    assert "HF_HUB_CACHE=/hf/hub" in prep
    assert "127.0.0.1:8126:8000" in server
    assert server[server.index("--network") + 1] == "llm-sandbox"
    assert server[server.index("--memory") + 1] == "112g"
    assert f"/hfrepo/snapshots/{REVISION}" in server
    assert server[server.index("--served-model-name") + 1] == NAME
    assert server[server.index("--max-num-seqs") + 1] == "6"
    assert server[server.index("--max-model-len") + 1] == "262144"
    assert server[server.index("--kv-cache-dtype") + 1] == "fp8_e4m3"
    assert "--use-replayssm" in server
    spec = json.loads(server[server.index("--speculative-config") + 1])
    assert (spec["num_speculative_tokens"], spec["draft_confidence_threshold"],
            spec["draft_confidence_fallback_depth"]) == (6, 0.7, 3)
    assert spec["draft_token_map"] == "/opt/lab/draft-token-map.json"
    assert spec["draft_token_map_max_rows"] == 1
    assert spec["draft_lm_head_quantization"] == "nvfp4"
    assert "QWEN4EXP_DRAFT_VOCAB=65536" in (RECIPE / "serve.env").read_text()
    assert "HF_HUB_OFFLINE=1" in (RECIPE / "serve.env").read_text()
    assert all(args[0] not in ("build", "pull", "stop", "rm") for args in commands(log))


@pytest.mark.parametrize("setting", ["PREPARE_RC", "IMAGE_MISSING", "CONTAINER_PRESENT"])
def test_up_failures_do_not_launch_gpu_container(docker_stub, setting):
    log, env = docker_stub
    env[setting] = "1"
    assert invoke("up", env).returncode != 0
    assert not any("-d" in args for args in commands(log))


def test_low_memory_does_not_download_or_stop_another_server(docker_stub):
    log, env = docker_stub
    env["MIN_FREE_GIB"] = "1000000"
    result = invoke("up", env)
    assert result.returncode != 0
    assert "stop other large models" in result.stderr
    assert not any(args[0] in ("run", "stop", "rm") for args in commands(log))


def test_build_and_down_are_independent(docker_stub):
    log, env = docker_stub
    assert invoke("build", env).returncode == 0
    assert invoke("down", env).returncode == 0
    assert commands(log)[0][:3] == ["build", "--platform", "linux/arm64"]
    assert not any(args[0] in ("run", "volume", "pull") for args in commands(log))


def validator():
    module = types.ModuleType("salient_prepare")
    path = RECIPE / "prepare.py"
    exec(compile(path.read_text(), str(path), "exec"), module.__dict__)
    return module


def snapshot(tmp_path):
    root = tmp_path / "model"
    blobs = root / "blobs"
    blobs.mkdir(parents=True)
    snap = root / "snapshots" / REVISION
    snap.mkdir(parents=True)
    (blobs / "weights").write_bytes(b"weight data")
    (snap / "shard.safetensors").symlink_to("../../blobs/weights")
    (snap / "model.safetensors.index.json").write_text(json.dumps({
        "weight_map": {"layer.weight": "shard.safetensors"}}))
    return root, snap


def test_snapshot_reuse_does_not_change_cached_files(tmp_path):
    root, snap = snapshot(tmp_path)
    before = (root / "blobs/weights").read_bytes()
    assert validator().validate(snap, root) == snap
    assert validator().validate(snap, root) == snap
    assert (root / "blobs/weights").read_bytes() == before


def test_missing_shard_is_rejected(tmp_path):
    root, snap = snapshot(tmp_path)
    (root / "blobs/weights").unlink()
    with pytest.raises(RuntimeError, match="missing weight shard"):
        validator().validate(snap, root)


def test_links_outside_mount_are_rejected(tmp_path):
    root, snap = snapshot(tmp_path)
    outside = tmp_path / "external-weight"
    outside.write_bytes(b"not in the container mount")
    (snap / "shard.safetensors").unlink()
    (snap / "shard.safetensors").symlink_to(outside)
    with pytest.raises(RuntimeError, match="link leaves the mounted"):
        validator().validate(snap, root)


def test_metadata_checksum_is_verified(tmp_path):
    root, snap = snapshot(tmp_path)
    metadata = snap / "config.json"
    metadata.write_text("{}")
    checksum = tmp_path / "checksums"
    checksum.write_text(hashlib.sha256(b"{}").hexdigest() + "  config.json\n")
    validator().validate(snap, root, checksum)
    metadata.write_text('{"changed":true}')
    with pytest.raises(RuntimeError, match="checksum mismatch"):
        validator().validate(snap, root, checksum)


@pytest.mark.parametrize("damage", ["none", "missing", "truncated", "checksum", "external"])
def test_cached_launch_checks_snapshot_before_any_download(tmp_path, docker_stub, damage):
    log, env = docker_stub
    root, snap = snapshot(tmp_path)
    shard = snap / "shard.safetensors"
    shard.write_bytes((2).to_bytes(8, "little") + b"{}" + b"data")
    index = snap / "model.safetensors.index.json"
    index.write_text(json.dumps({"metadata": {"total_size": 4},
                                 "weight_map": {"a": shard.name, "b": shard.name}}))
    recipe = tmp_path / "recipe"
    recipe.mkdir()
    for name in ("prepare.py", "serve.args", "serve.env"):
        (recipe / name).write_bytes((RECIPE / name).read_bytes())
    digest = hashlib.sha256(index.read_bytes()).hexdigest()
    (recipe / "model-files.sha256").write_text(f"{digest}  {index.name}\n")
    if damage == "missing":
        shard.unlink()
    elif damage == "truncated":
        shard.write_bytes(shard.read_bytes()[:-1])
    elif damage == "checksum":
        index.write_text("{}")
    elif damage == "external":
        shard.unlink()
        shard.symlink_to(tmp_path / "outside")
    hub = Path(env["HF_HUB_CACHE"])
    hub.mkdir()
    (hub / "models--nvidia--Qwen3.8-Flash-Next-NVFP4").symlink_to(root)
    result = subprocess.run(["bash", "-euc", 'source "$1"; DIR=$2; up', "test",
                             RECIPE / "recipe.sh", recipe], env=env, capture_output=True, text=True)
    runs = [args for args in commands(log) if args[0] == "run"]
    if damage in ("none", "missing"):
        assert result.returncode == 0, result.stderr
        assert [args[1] for args in runs] == (["-d"] if damage == "none" else ["--rm", "-d"])
        if damage == "missing":
            assert f"{recipe}:/opt/lab:ro" in runs[0]
    else:
        assert result.returncode != 0
        assert not runs
        assert {"truncated": "size mismatch", "checksum": "checksum mismatch",
                "external": "link leaves"}[damage] in result.stderr


def test_outdated_image_fails_before_download(docker_stub):
    log, env = docker_stub
    result = invoke("up", dict(env, UPSTREAM="old"))
    assert result.returncode != 0
    assert "image is outdated" in result.stderr
    assert len(commands(log)) == 1
