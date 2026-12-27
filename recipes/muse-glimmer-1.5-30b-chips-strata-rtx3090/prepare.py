"""Prepare only the shared local API key. Strata manages weights on first up."""
import os
from pathlib import Path
import secrets

if os.geteuid() == 0:
    raise SystemExit("Run as your normal user")
root = Path(os.environ.get("GLIMMER_DATA_DIR", "~/.cache/llm-sandbox/glimmer")).expanduser()
if not root.is_absolute():
    raise SystemExit("GLIMMER_DATA_DIR must be absolute")
root.mkdir(mode=0o700, parents=True, exist_ok=True)
key = root / "api-key"
provided = os.environ.get("TOOL_EVAL_API_KEY")
if not key.exists():
    with os.fdopen(os.open(key, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
        stream.write((provided or secrets.token_urlsafe(48)) + "\n")
key.chmod(0o600)
value = key.read_text().strip()
if not value or (provided and provided != value):
    raise SystemExit("Check the existing API key and TOOL_EVAL_API_KEY")
print("API key file:", key)
