"""Flare publisher opt-in and TP1 selection, using only a fake Docker CLI."""
import json
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "muse-glimmer15-30b-hyperflare-sparkarena"
REVISION = "34b62058302b424364882e4d2fb05ac7ad94646e"
KEY = "4fbe91b9cfd72842226cacc65bf577f5dd8d5381361cccb8a296cdbbb1715ce2"


@pytest.fixture
def launch(tmp_path):
    docker = tmp_path / "docker"
    log = tmp_path / "docker.jsonl"
    docker.write_text('''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["LOG"], "a") as f:
    print(json.dumps(args), file=f)
if args[:2] == ["image", "inspect"]:
    print("v0.7.11")
if args[:2] == ["container", "inspect"]:
    if os.environ.get("OWNER"):
        print("owned-id", os.environ["OWNER"])
    else:
        sys.exit(1)
''')
    docker.chmod(0o755)

    def run(action="up", key="", owner=""):
        env = dict(os.environ, PATH=f"{tmp_path}:{os.environ['PATH']}", LOG=str(log),
                   LAB_FLARE_TRUST_KEY=key, XDG_CACHE_HOME=str(tmp_path / "cache"),
                   MIN_FREE_GIB="0", OWNER=owner, LAB_PORT="8006")
        result = subprocess.run([str(ROOT / "lab"), action, NAME], env=env,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True)
        return result, [json.loads(line) for line in log.read_text().splitlines()]

    return run


@pytest.mark.parametrize("key", ["", "yes", "sparkarena", "0" * 64])
def test_unapproved_publisher_does_not_start_or_download(launch, key):
    result, calls = launch(key=key)
    assert result.returncode != 0 and "Publisher not approved" in result.stderr
    assert not any(cmd[0] in ("network", "run", "pull") for cmd in calls)


def test_exact_key_allows_only_pinned_tp1_with_local_alias(launch):
    result, calls = launch(key=KEY)
    assert result.returncode == 0, result.stderr
    args, = [cmd for cmd in calls if cmd[0] == "run"]
    assert "127.0.0.1:8006:8000" in args and "--no-advertise" in args
    assert "--verify-weights" in args and "--offline" not in args
    for flag, value in {
        "--revision": REVISION, "--deployment": "gb10-tp1", "--tensor-parallel": "1",
        "--network": "llm-sandbox", "--served-model-name": NAME,
        "--publisher-keys": "/opt/publisher.json", "--trust-store": "/tmp/flare/trust.toml",
        "--dangerously-approve-key": KEY, "--dangerously-accept-publisher": "sparkarena",
    }.items():
        assert args[args.index(flag) + 1] == value
    dockerfile = (ROOT / "recipes" / NAME / "Dockerfile").read_text()
    assert f"/resolve/{REVISION}/publisher.json" in dockerfile
    assert dockerfile.count("ADD --checksum=sha256:") == 2


def test_flare_refuses_unowned_container(launch):
    result, calls = launch(action="down", owner="unrelated")
    assert result.returncode != 0
    assert not any(cmd[0] in ("rm", "stop") for cmd in calls)
