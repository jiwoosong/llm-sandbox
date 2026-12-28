"""Prepare a separate hybrid snapshot with Blazux's unchanged CPU converter."""
import fcntl
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

CONVERTER = Path("/opt/lab/fp8_convert.py")


def prepare(source, destination, converter=CONVERTER):
    source, destination = Path(source), Path(destination)
    identity = {"source": str(source), "converter_sha256":
                hashlib.sha256(converter.read_bytes()).hexdigest()}
    marker = destination / ".prepared.json"
    if marker.is_file():
        if json.loads(marker.read_text()) != identity:
            raise RuntimeError("hybrid identity mismatch; use a new destination")
        index = json.loads((destination / "model.safetensors.index.json").read_text())
        if not all((destination / shard).is_file() for shard in set(index["weight_map"].values())):
            raise RuntimeError("hybrid/source shards missing; restore the original HF snapshot")
        print("hybrid snapshot ready:", destination)
        return
    if destination.exists():
        raise RuntimeError(f"unrecognized hybrid directory; inspect manually: {destination}")
    index = json.loads((source / "model.safetensors.index.json").read_text())
    missing = [s for s in set(index["weight_map"].values()) if not (source / s).is_file()]
    if missing:
        raise RuntimeError(f"incomplete source snapshot: {missing}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # On failure only this newly created workspace is removed. Never edit HF blobs.
    with tempfile.TemporaryDirectory(prefix=".convert-", dir=destination.parent) as work:
        staging = Path(work) / "snapshot"
        staging.mkdir()
        for file in source.rglob("*"):
            if not file.is_file():
                continue
            target = staging / file.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            if file.name == "model.safetensors.index.json":
                shutil.copyfile(file, target)
            else:
                target.symlink_to(file.resolve())
        subprocess.run([sys.executable, str(converter), str(staging)], check=True)
        converted = json.loads((staging / "model.safetensors.index.json").read_text())
        if not any(k.endswith("weight_scale_inv") for k in converted["weight_map"]):
            raise RuntimeError("conversion produced no blockwise FP8 tensors")
        (staging / ".prepared.json").write_text(json.dumps(identity) + "\n")
        staging.rename(destination)
    print("hybrid snapshot ready:", destination)


if __name__ == "__main__":
    from huggingface_hub import snapshot_download
    model, revision, target = sys.argv[1:]
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    with (Path(target).parent / ".prepare.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        source = snapshot_download(model, revision=revision, max_workers=8)
        prepare(source, target)
