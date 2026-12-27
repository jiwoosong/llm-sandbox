"""Resume both Meta checkpoints and Diffbot's tuned drafter in the HF cache."""
import json
from pathlib import Path
import sys

from huggingface_hub import snapshot_download


def prepare(repo, revision, draft=False):
    print(f"Preparing {repo}@{revision}", flush=True)
    root = Path(snapshot_download(repo, revision=revision, max_workers=4,
                                  allow_patterns="drafter/*" if draft else None))
    model = root / "drafter" if draft else root
    index = json.loads((model / "model.safetensors.index.json").read_text())
    shards = set(index["weight_map"].values())
    if not shards:
        raise ValueError(f"{repo} has no weight shards")
    # The server sees only this repository's snapshots and blobs, mounted together.
    for name in ["config.json", *shards]:
        path = model / name
        if not path.is_file() or not path.resolve().is_relative_to(root.parents[1]):
            raise ValueError(f"Missing or inaccessible pinned file: {path}")


if __name__ == "__main__":
    base, revision, nvfp4_revision, diffbot, diffbot_revision = sys.argv[1:]
    prepare(base, revision)
    prepare(base + "-NVFP4", nvfp4_revision)
    prepare(diffbot, diffbot_revision, draft=True)
