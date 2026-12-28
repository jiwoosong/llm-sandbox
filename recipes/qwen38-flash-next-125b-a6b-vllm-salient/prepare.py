"""Resume a pinned HF snapshot and check the paths the offline server will see."""
import hashlib
import json
import os
from pathlib import Path
import sys


class IncompleteSnapshot(RuntimeError):
    """Missing files can be repaired automatically by snapshot_download."""


def check_links(root):
    root = Path(root).resolve()
    for path in root.rglob("*"):
        if path.is_symlink() and (path.readlink().is_absolute() or not path.resolve().is_relative_to(root)):
            raise RuntimeError(f"link leaves the mounted model directory: {path}; keep snapshots and blobs together")


def validate(snapshot, root, checksums=None):
    root = Path(root).resolve()
    snapshot = Path(snapshot)
    check_links(root)
    if checksums is not None:
        for line in Path(checksums).read_text().splitlines():
            digest, name = line.split()
            path = snapshot / name
            if not path.is_file():
                raise IncompleteSnapshot(f"missing model metadata: {path}")
            if not path.resolve().is_relative_to(root):
                raise RuntimeError(f"missing or inaccessible model metadata: {path}")
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise RuntimeError(f"pinned metadata checksum mismatch: {path}")

    index = json.loads((snapshot / "model.safetensors.index.json").read_text())
    shards = set(index["weight_map"].values())
    if not shards:
        raise RuntimeError("model index contains no weight shards")
    # The index counts tensor data only. Read just the 8-byte header length
    # per shard to detect truncation without streaming 133 GB on every start.
    expected = index.get("metadata", {}).get("total_size")
    payload = 0
    for name in shards:
        path = snapshot / name
        if not path.is_file():
            raise IncompleteSnapshot(f"missing weight shard: {path}; resume the download")
        if not path.resolve().is_relative_to(root):
            raise RuntimeError(f"weight shard leaves the mounted model directory: {path}")
        if expected is not None:
            with path.open("rb") as stream:
                header = int.from_bytes(stream.read(8), "little")
            size = path.stat().st_size - 8 - header
            if header == 0 or size <= 0:
                raise RuntimeError(f"invalid safetensors shard size: {path}")
            payload += size
    if expected is not None and payload != expected:
        raise RuntimeError(f"weight data size mismatch: expected {expected} bytes, found {payload}")
    return snapshot


if __name__ == "__main__":
    checksums = Path(__file__).with_name("model-files.sha256")
    if sys.argv[1] == "--check":
        root, revision = Path(sys.argv[2]), sys.argv[3]
        try:
            validate(root / "snapshots" / revision, root, checksums)
        except IncompleteSnapshot:
            sys.exit(3)
        sys.exit(0)

    from huggingface_hub import snapshot_download

    model, revision = sys.argv[1:]
    hub = Path(os.environ["HF_HUB_CACHE"])
    root = hub / ("models--" + model.replace("/", "--"))
    check_links(root)
    snapshot = snapshot_download(model, revision=revision, cache_dir=hub, max_workers=8)
    validate(snapshot, root, checksums)
    print("pinned snapshot ready:", snapshot)
