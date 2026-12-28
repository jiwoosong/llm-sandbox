"""Capture engine counters only. Never store prompts, answers or internal reasoning."""
import json
import re
import time
import urllib.request
from pathlib import Path
import sys

folder=Path(sys.argv[1])
deadline=float(sys.argv[2])
keep=re.compile(r"^(?:ds41_prompt_tokens_total|ds41_prefill_seconds_total|vllm:(?:prompt_tokens(?:_by_source)?_total|request_prefill_time_seconds_(?:sum|count)|request_prompt_tokens_(?:sum|count)|request_prefill_kv_computed_tokens_(?:sum|count)|prefix_cache_hits_total|generation_tokens_total|request_success_total))(?=[{ ])")

def capture(key,port):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics",timeout=2) as f:
        b=f.read().decode()
    if key=="ub":
        req=json.loads(b)["requests"]
        return {r["id"]:{k:r[k] for k in ("prompt_tokens","reused","output_tokens","prompt_ms","time")} for r in req}
    return {line.rsplit(" ",1)[0]:float(line.rsplit(" ",1)[1]) for line in b.splitlines() if keep.match(line)}

for key,port in [('ub',8006),('d',8021),('q',8006)]:
    prev={}
    while time.time()<deadline and not (folder/key/"finished-at.txt").exists():
        if (folder/key/"inventory.json").exists():
            try:
                data=capture(key,port)
                if key=="ub":
                    add={k:v for k,v in data.items() if k not in prev}
                    prev.update(data)
                else:
                    add=data if data!=prev else {}
                    prev=data
                if add:
                    with (folder/key/"counters.jsonl").open("a") as f:
                        print(json.dumps({"at":time.time(),"data":add}),file=f)
            except (OSError,KeyError,ValueError):
                pass
        time.sleep(3 if key=="ub" else 1.0)
