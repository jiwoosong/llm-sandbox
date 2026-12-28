"""Apply Blazux's reasoning-effort aliases to a build-local template copy."""
from pathlib import Path
import sys


def apply(text):
    old = "{%- set resolved_reasoning_effort = reasoning_effort|default('xhigh') %}"
    new = "{%- set resolved_reasoning_effort = {'high': 'xhigh', 'max': 'xhigh', 'minimal': 'low'}.get(reasoning_effort|default('xhigh'), reasoning_effort|default('xhigh')) %}"
    if text.count(old) != 1:
        raise ValueError("pinned template has an unexpected reasoning-effort line")
    return text.replace(old, new)


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.write_text(apply(path.read_text()))
