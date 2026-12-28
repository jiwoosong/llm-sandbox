"""Aggregate research runs. A blind review file keeps fact grading separate from retrieval."""
import argparse
import csv
import json
import hashlib
import re
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent

def load(path):
    return json.loads(path.read_text())

def citations(answer):
    return {s for block in re.findall(r"\[([^\]\n]{1,120})\]",answer)
            for s in re.findall(r"\b[DWK]\d+\b",block)}

def measures(row,case):
    target=set(case["sources"])
    found=set(row["found"])
    read=set(row["opened"])
    cited=citations(row["answer"])
    assert read<=found
    events=row["events"]
    return dict(needed=len(target),found=len(target&found),read=len(target&read),
                cited=len(target&read&cited),unread=len(cited-read),
                searches=sum(e["tool"]=="search" for e in events),
                calls=len(events),errors=sum("error" in e for e in events),
                network_errors=sum(bool(e.get("transport")) for e in events),
                seconds=row["seconds"],search_seconds=round(sum(e["seconds"] for e in events),3),
                output_tokens=sum(t["generated"] or 0 for t in row["turns"]))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out",type=Path)
    ap.add_argument("recipes",nargs="+")
    ap.add_argument("--live",action="store_true")
    a=ap.parse_args()
    cases=load(HERE/"corpus.json")["cases"]+(load(HERE/"live.json") if a.live else [])
    dataset=hashlib.sha256(b"".join((HERE/f).read_bytes() for f in ["run.py","corpus.json","live.json"])).hexdigest()
    blind={}
    mapping={}
    for c in cases:
        id=c["id"]
        blind[id]=dict(question=c["question"],rubric=c["rubric"],examples={})
        by_model=sorted(a.recipes,key=lambda m:hashlib.sha256((dataset+id+m).encode()).digest())
        mapping[id]={}
        for i,model in enumerate(by_model):
            r=load(a.out/model/(id+".json"))
            assert r["id"]==id and r["identity"]["bench_hash"]==dataset and r["identity"]["recipe"]==model
            letter=chr(65+i)
            mapping[id][model]=letter
            blind[id]["examples"][letter]=r["answer"]
    for name,data in [("blind",blind),("key",mapping)]:
        path=a.out/(name+".json")
        if path.exists() and load(path)!=data:
            raise SystemExit("Changed sample. Use a fresh run directory to avoid mixing reviews.")
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2))
    grades=load(a.out/"grading.json") if (a.out/"grading.json").exists() else None
    detail=[]
    rollup=[]
    for model in a.recipes:
        runs=[]
        for c in cases:
            id=c["id"]
            r=load(a.out/model/(id+".json"))
            stats=measures(r,c)
            grade=grades[id][mapping[id][model]] if grades else None
            if grade: assert re.fullmatch("[01]{3}",grade["bits"])
            item=dict(recipe=model,recipe_hash=r["identity"]["recipe_hash"],case=id,**stats,
                      score=grade["bits"].count("1") if grade else None,
                      passed=(grade["bits"]=="111" and stats["cited"]==stats["needed"] and stats["unread"]==0
                              and r["finish"]=="stop") if grade else None)
            detail.append(item)
            runs.append(item)
        assert len({r["recipe_hash"] for r in runs})==1
        for name,rows in [("all",runs),("fixed",[x for x in runs if x["case"].startswith("F")]),
                          ("live",[x for x in runs if x["case"].startswith("L")])]:
            if not rows: continue
            sums={f:sum(r[f] for r in rows) for f in ("needed","found","read","cited","unread","searches","calls","errors","network_errors","output_tokens")}
            rollup.append(dict(recipe=model,recipe_hash=rows[0]["recipe_hash"],part=name,n=len(rows),**sums,
                               facts=sum(r["score"] for r in rows) if grades else None,
                               passed=sum(r["passed"] for r in rows) if grades else None,
                               median_s=round(statistics.median(r["seconds"] for r in rows),2),
                               elapsed_s=round(sum(r["seconds"] for r in rows),2),
                               search_s=round(sum(r["search_seconds"] for r in rows),2)))
    for name,rows in [("summary",rollup),("detail",detail)]:
        with (a.out/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    for r in rollup:
        if r["part"]=="all":print(r)
    if not grades:print("Review blind.json before creating grading.json. Fact scores left blank.")

if __name__=="__main__":
    main()
