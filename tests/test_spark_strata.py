"""Verify Strata's local token boundary and Spark launch without a GPU or network."""
import os
from pathlib import Path
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAME = "qwen4-35b-a3b-strata-lab-ultra"


@pytest.fixture
def lab(tmp_path):
    trace = tmp_path / "calls"
    for name, body in {
        "docker": """
case "$1 $2" in
    "image inspect") echo 0.2.44-arm64 ;;
    "port "*) echo "$PUBLISHED" ;;
    "container inspect") echo "123 $OWNER" ;;
esac
""",
        "curl": """
read -r header
[[ "$header" == 'Authorization: Bearer test-only' ]] || exit 1
echo '{"data":[{"id":"qwen4-35b-a3b-ultra"}]}'
""",
    }.items():
        tool = tmp_path / name
        tool.write_text('#!/bin/bash\necho "$0 $*" >> "$TRACE"\n' + body)
        tool.chmod(0o755)
    env = dict(os.environ, XDG_DATA_HOME=str(tmp_path), LAB_PORT="8006",
               PATH=f"{tmp_path}:{os.environ['PATH']}", TRACE=str(trace),
               OWNER=NAME, PUBLISHED="127.0.0.1:8006")

    def run(action, **changes):
        result = subprocess.run([ROOT / "lab", action, NAME], capture_output=True, text=True,
                                env=env | changes, timeout=10)
        return result.returncode, trace.read_text() if trace.exists() else ""
    return run


def test_arm64_image_and_single_slot(lab):
    assert lab("show") == (0, "")
    rc, trace = lab("build")
    assert rc == 0 and "build --platform linux/arm64" in trace and " run " not in trace
    rc, trace = lab("up")
    assert rc == 0
    for word in ["--network llm-sandbox", "127.0.0.1:8006:8080", "FAMILY=qwen4-35b-a3b",
                 "MODEL=Ultra", "CONTEXT=131072", "PARALLEL=1", "VISION=gpu", "DRAFTING=mtp",
                 "resolve/7075570aadec5c33168c9295521d032bc2b83c48"]:
        assert word in trace


def test_key_only_goes_to_the_published_port(lab, tmp_path):
    assert lab("status")[0] != 0
    key = tmp_path / "llm-sandbox" / NAME / "state" / "api-key"
    key.parent.mkdir(parents=True)
    key.write_text("test-only\n")
    rc, trace = lab("status", PUBLISHED="127.0.0.1:8015")
    assert rc != 0 and "/curl " not in trace
    rc, trace = lab("status")
    assert rc == 0 and "-H @-" in trace and "test-only" not in trace


def test_refuses_to_stop_a_foreign_container(lab):
    rc, trace = lab("down", OWNER="other")
    assert rc != 0 and " stop " not in trace and " rm " not in trace
    rc, trace = lab("down")
    assert rc == 0 and " stop 123" in trace and " rm 123" in trace
