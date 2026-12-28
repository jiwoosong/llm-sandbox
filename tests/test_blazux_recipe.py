"""Blazux lifecycle and conversion isolation; no GPU or model downloads."""
import json
import os
from pathlib import Path
import subprocess
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "qwen38-flash-next-125b-a6b-vllm-blazux"
CACHE_PREFIX = "qwen38-flash-next-125b-a6b-vllm-nvfp4-hybrid-mtp"
RECIPE = ROOT / "recipes" / NAME
UPSTREAM = "a9ec989cdaaa813fcd3755ba87ff6c43ed7c2156"


def module(filename):
    # Do not create __pycache__ inside a content-hashed recipe.
    result = types.ModuleType(filename)
    exec(compile((RECIPE / filename).read_text(), str(RECIPE / filename), "exec"), result.__dict__)
    return result


@pytest.fixture
def docker_stub(tmp_path):
    log = tmp_path / "docker.jsonl"
    exe = tmp_path / "docker"
    exe.write_text("""#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["DOCKER_LOG"], "a") as f:
    f.write(json.dumps(args) + "\\n")
if args[:2] == ["container", "inspect"]:
    if not os.environ.get("CONTAINER_PRESENT"):
        sys.exit(1)
    if "--format" in args:
        print("blazux/qwen3.8-Flash-DGX@" + os.environ.get("CONTAINER_COMMIT", os.environ["UPSTREAM"]))
if args[:2] == ["image", "inspect"]:
    if "--format" in args:
        print("blazux/qwen3.8-Flash-DGX@" + os.environ.get("IMAGE_COMMIT", os.environ["UPSTREAM"]))
    sys.exit(int(os.environ.get("IMAGE_MISSING", "0")))
if args[0] == "inspect":
    print("true")
if args[0] == "run" and "--rm" in args:
    sys.exit(int(os.environ.get("PREPARE_FAILURE", "0")))
""")
    exe.chmod(0o755)
    return log, dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}",
                     DOCKER_LOG=str(log), HF_HOME=str(tmp_path / "hf"), LAB_PORT="8123",
                     UPSTREAM=UPSTREAM)


def run(action, env, name=NAME):
    return subprocess.run([str(ROOT / "lab"), action, name], env=env,
                          capture_output=True, text=True, cwd=ROOT)


def test_launch_and_independent_build(docker_stub):
    log, env = docker_stub
    result = run("up", env)
    assert result.returncode == 0, result.stderr
    commands = [json.loads(s) for s in log.read_text().splitlines()]
    prep, server = [c for c in commands if c[0] == "run"]
    assert "--gpus" not in prep
    assert "--memory" in prep
    assert "127.0.0.1:8123:8000" in server
    assert server[server.index("--network") + 1] == "llm-sandbox"
    assert server[server.index("--kv-cache-dtype") + 1] == "auto"
    assert json.loads(server[server.index("--speculative-config") + 1]) == {
        "method": "mtp", "num_speculative_tokens": 2}
    assert "VLLM_FP8_HYBRID=1" in server
    assert "VLLM_QSA_DET_TOPK=1" in server
    assert "VLLM_MTP_DRAFT_VOCAB=/opt/llm/draft_vocab_65536.npy" in server
    assert "VLLM_PLE_MMAP_MADVISE=random" in server
    assert "VLLM_PLE_MMAP_FAST_ROWS=0" in server
    assert not any("VLLM_FP8_PAD_M4" in arg for arg in server)
    split = json.loads(next(arg.split("=", 1)[1] for arg in server
                            if arg.startswith("-cc.splitting_ops=")))
    assert "vllm::ple_mmap_lookup_ids" in split
    assert "vllm::qwen4_exp_qsa_with_output" in split
    assert "vllm::unified_kv_cache_update" in split
    assert not any("qwen3_8_flash_next" in op for op in split)
    assert server[server.index("--max-model-len") + 1] == "262144"
    assert server[server.index("--gpu-memory-utilization") + 1] == "0.80"
    assert "RadixArk/Qwen3.8-Flash-Next-NVFP4" in prep
    assert server[server.index("--served-model-name") - 1] == "/hybrid/7b719225242aacd3dbd3f9407468c2ee9a9d2594-fp8-v1"
    assert "--enable-prefix-caching" in server
    assert "--language-only" not in server
    assert f"{CACHE_PREFIX}-weights:/hybrid" in prep
    assert f"{CACHE_PREFIX}-weights:/hybrid:ro" in server
    assert server[server.index("--served-model-name") + 1] == NAME
    assert all(c[0] not in ("build", "pull") for c in commands)


@pytest.mark.parametrize("failure", ["IMAGE_MISSING", "PREPARE_FAILURE"])
def test_no_server_after_failed_preparation(docker_stub, failure):
    log, env = docker_stub
    env[failure] = "1"
    assert run("up", env).returncode != 0
    assert not any("-d" in json.loads(s) for s in log.read_text().splitlines())


def test_down_absent_is_safe(docker_stub):
    log, env = docker_stub
    assert run("down", env).returncode == 0
    assert all(json.loads(s)[0] not in ("rm", "volume") for s in log.read_text().splitlines())


def test_build_uses_pinned_upstream(docker_stub):
    log, env = docker_stub
    assert run("build", env).returncode == 0
    commands = [json.loads(s) for s in log.read_text().splitlines()]
    assert len(commands) == 2
    assert commands[0][-1].endswith("#" + UPSTREAM)
    assert commands[0][commands[0].index("--build-context") + 1] == (
        "vllm/vllm-openai:v0.31.0=docker-image://vllm/vllm-openai@sha256:"
        "3f7dd5b777d34d1724456ce71f87385dca288c3bb23029ab27dee358f5d2b971")
    assert f"BASE_IMAGE=lab/blazux-flash-next:{UPSTREAM}" in commands[1]
    assert all(c[0] == "build" for c in commands)


def test_dockerfile_pins_match_recipe():
    dockerfile = (RECIPE / "Dockerfile").read_text()
    assert f'UPSTREAM_COMMIT="{UPSTREAM}"' in (RECIPE / "recipe.sh").read_text()
    assert f"ARG BASE_IMAGE=lab/blazux-flash-next:{UPSTREAM}" in dockerfile
    assert f'io.llm-sandbox.upstream="blazux/qwen3.8-Flash-DGX@{UPSTREAM}"' in dockerfile
    assert f"/{UPSTREAM}/tools/fp8_convert.py" in dockerfile
    assert f"/{UPSTREAM}/LICENSE" in dockerfile
    assert "sha256:52c80c0d6303384dd644fcb60663c28750d9c700343cf2b8258fcf8d1f890629" in dockerfile


@pytest.mark.parametrize("target", ["IMAGE_COMMIT", "CONTAINER_COMMIT"])
def test_up_rejects_old_revision_without_mutation(docker_stub, target):
    log, env = docker_stub
    env[target] = "b76890d5a033dd00166c792393d39cf908f56034"
    env["CONTAINER_PRESENT"] = "1"
    result = run("up", env)
    assert result.returncode != 0
    assert ("image is outdated" if target == "IMAGE_COMMIT" else "older recipe image") in result.stderr
    assert all(json.loads(s)[0] not in ("run", "build", "pull", "stop", "rm")
               for s in log.read_text().splitlines())


def test_up_current_running_container_is_noop(docker_stub):
    log, env = docker_stub
    env["CONTAINER_PRESENT"] = "1"
    result = run("up", env)
    assert result.returncode == 0, result.stderr
    assert "already running" in result.stdout
    assert all(json.loads(s)[0] not in ("run", "build", "pull", "stop", "rm")
               for s in log.read_text().splitlines())


def test_conversion_never_edits_original_and_reuses_output(tmp_path):
    prepare = module("prepare.py").prepare
    source = tmp_path / "source"
    source.mkdir()
    (source / "weights.safetensors").write_bytes(b"original")
    index = {"weight_map": {"layer.weight": "weights.safetensors"}}
    (source / "model.safetensors.index.json").write_text(json.dumps(index))
    converter = tmp_path / "converter.py"
    converter.write_text("""
import json, pathlib, sys
p = pathlib.Path(sys.argv[1])
w = p / "weights.safetensors"
w.rename(p / "weights.safetensors.bf16.bak")
w.write_bytes(b"converted")
i = p / "model.safetensors.index.json"
d = json.loads(i.read_text())
d["weight_map"]["layer.weight_scale_inv"] = "weights.safetensors"
i.write_text(json.dumps(d))
""")
    target = tmp_path / "hybrid"
    prepare(source, target, converter)
    prepare(source, target, converter)
    assert (source / "weights.safetensors").read_bytes() == b"original"
    assert json.loads((source / "model.safetensors.index.json").read_text()) == index
    assert (target / "weights.safetensors").read_bytes() == b"converted"
    converter.write_text("raise RuntimeError('changed')")
    with pytest.raises(RuntimeError, match="identity mismatch"):
        prepare(source, target, converter)


def test_conversion_failure_does_not_publish(tmp_path):
    prepare = module("prepare.py").prepare
    source = tmp_path / "source"
    source.mkdir()
    (source / "model.safetensors.index.json").write_text('{"weight_map": {}}')
    converter = tmp_path / "converter.py"
    converter.write_text("raise RuntimeError('failed')")
    with pytest.raises(subprocess.CalledProcessError):
        prepare(source, tmp_path / "hybrid", converter)
    assert not (tmp_path / "hybrid").exists()
    assert not list(tmp_path.glob(".convert-*"))


def test_synthetic_image_is_png():
    smoke = module("smoke.py")
    assert smoke.png((255, 0, 0)).startswith(b"\x89PNG")
    assert smoke.png((255, 0, 0)) != smoke.png((0, 0, 255))


def test_mtp_fast_uses_separate_nvidia_conversion_and_upstream_profile(docker_stub):
    log, env = docker_stub
    name = NAME + "-mtp-fast"
    env["UPSTREAM"] = "d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b"
    result = run("up", env, name)
    assert result.returncode == 0, result.stderr
    commands = [json.loads(line) for line in log.read_text().splitlines()]
    prep, server = [args for args in commands if args[0] == "run"]
    assert prep[-3:] == ["nvidia/Qwen3.8-Flash-Next-NVFP4",
                        "fc694b54fb0174e0913e6adf86691ef85a4ead47",
                        "/hybrid/fc694b54fb0174e0913e6adf86691ef85a4ead47-fp8-v1"]
    assert f"{name}-weights:/hybrid" in prep
    assert all(CACHE_PREFIX not in arg for arg in prep + server)
    assert "--gpus" not in prep
    assert "127.0.0.1:8123:8000" in server
    assert server[server.index("--network") + 1] == "llm-sandbox"
    assert server[server.index("--kv-cache-memory-bytes") + 1] == "13958643712"
    assert server[server.index("--kv-cache-dtype") + 1] == "fp8_e4m3"
    assert server[server.index("--mamba-ssm-cache-dtype") + 1] == "bfloat16"
    assert server[server.index("--max-model-len") + 1] == "500000"
    assert server[server.index("--max-num-batched-tokens") + 1] == "16384"
    assert server[server.index("--max-num-seqs") + 1] == "16"
    assert "VLLM_USE_V2_MODEL_RUNNER=1" in server
    assert not any(arg.startswith("VLLM_MTP_DRAFT_VOCAB=") for arg in server)
    assert json.loads(server[server.index("--speculative-config") + 1]) == {
        "method": "mtp", "num_speculative_tokens": 3, "max_model_len": 500000,
        "draft_lm_head_quantization": "nvfp4"}
    assert all(args[0] not in ("build", "pull", "stop", "rm") for args in commands)


def test_mtp_fast_failed_conversion_never_launches_server(docker_stub):
    log, env = docker_stub
    env.update(UPSTREAM="d5e0cbd17d2789c045ce9eaa756fe4bcb9002b3b", PREPARE_FAILURE="1")
    assert run("up", env, NAME + "-mtp-fast").returncode != 0
    assert not any("-d" in json.loads(line) for line in log.read_text().splitlines())


def test_effort_alias_only_rewrites_expected_resolution():
    path = ROOT / "recipes" / (NAME + "-mtp-fast") / "template_alias.py"
    mod = types.ModuleType("template_alias")
    exec(compile(path.read_text(), str(path), "exec"), mod.__dict__)
    old = "{%- set resolved_reasoning_effort = reasoning_effort|default('xhigh') %}"
    actual = mod.apply("prefix\n" + old + "\nsuffix")
    assert actual.startswith("prefix\n") and actual.endswith("\nsuffix")
    assert "'high': 'xhigh', 'max': 'xhigh', 'minimal': 'low'" in actual
    with pytest.raises(ValueError):
        mod.apply("changed upstream template")
