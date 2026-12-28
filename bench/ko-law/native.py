"""Audit native prompt-processing counters. Require an exact match for each included model."""
import argparse
import datetime
import json
from pathlib import Path
from evaluate import export
from run import save
from summary import load_rows

def basalt(dataset,observed):
    req={k:v for s in observed for k,v in s["data"].items()}
    audit=[]
    for r in dataset:
        start=datetime.datetime.fromisoformat(r["started"]).timestamp()
        for t in r["turns"]:
            u=t.get("usage",{})
            hit=[k for k,v in req.items() if v["prompt_tokens"]==u.get("prompt_tokens")
                 and v["output_tokens"]==u.get("completion_tokens") and abs(v["time"]-start-t["offset_s"])<2]
            if len(hit)!=1:return None,[]
            v=req.pop(hit[0])
            audit.append(dict(run=r["run"],turn=t["turn"],request=hit[0],tokens=v["prompt_tokens"]-v["reused"],
                              seconds=v["prompt_ms"]/1000,cached=v["reused"]))
    n=sum(t["tokens"] for t in audit)
    sec=sum(t["seconds"] for t in audit)
    return dict(count=len(audit),tokens=n,seconds=sec,prefill_tps=n/sec),audit

def cumulative(key,rows,observed,folder):
    # Pick complete pilot and main counters; do not subtract timing inferred from TTFT.
    pilot=[json.loads(p.read_text()) for p in (folder/key).glob("P*-*.json")]
    def usage(records,name):
        return sum(t["usage"][name] for r in records for t in r["turns"])
    def find(records):
        n=usage(records,"prompt_tokens")
        count=sum(len(r["turns"]) for r in records)
        for o in observed:
            d=o["data"]
            if key=="d":
                calc=d.get('ds41_prompt_tokens_total{kind="computed"}')
                cached=d.get('ds41_prompt_tokens_total{kind="cached"}')
                if calc is None or cached is None:continue
                if calc+cached==n:return calc,d["ds41_prefill_seconds_total"],o["at"]
            else:
                def val(a):return next((v for k,v in d.items() if k.split("{")[0]=="vllm:"+a),None)
                if val("request_prefill_time_seconds_count")!=count:continue
                calc=val("request_prefill_kv_computed_tokens_sum")
                if calc is None:
                    calc=next((v for k,v in d.items() if k.startswith("vllm:prompt_tokens_by_source_total") and 'source="local_compute"' in k),None)
                seconds=val("request_prefill_time_seconds_sum")
                if calc is not None and seconds and val("request_prompt_tokens_sum")==n:return calc,seconds,o["at"]
        return None
    before=find(pilot)
    after=find(pilot+rows)
    if before is None or after is None or after[1]<=before[1]:return None
    n=after[0]-before[0]
    sec=after[1]-before[1]
    return dict(count=sum(len(r["turns"]) for r in rows),tokens=n,seconds=sec,
                prefill_tps=n/sec,before=before,after=after)

def main(out):
    raw=load_rows(out/"responses.jsonl")
    result={}
    for k in ("ub","d","q"):
        obs=out/k/"counters.jsonl"
        rows=[r for r in raw if r["run"].startswith(k+"/")]
        if not rows or not obs.exists():continue
        records=load_rows(obs)
        if k=="ub":
            value,audit=basalt(rows,records)
            if audit:export(out,"prefill-basalt",audit)
        else:
            value=cumulative(k,rows,records,out)
        if value:result[k]=value
    save(out/"prefill.json",result)
    print(result)
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    main(p.parse_args().out)
