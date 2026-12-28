"""Create blinded assessment packets and export measured rows separately from human/AI judgements."""
import argparse
import csv
import hashlib
import json
import re
import statistics
from pathlib import Path
from run import RECIPES, dataset, jobs, read, save, fingerprint

WEIGHTS={"G":[20,15,30,25,10],"C":[15,20,30,15,15,5],"T":[15,20,30,15,15,5]}

def export(out,name,rows):
    (out/(name+".jsonl")).write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
    with (out/(name+".csv")).open("w",encoding="utf-8-sig",newline="") as f:
        fields=list(dict.fromkeys(k for row in rows for k in row)) or ["id"]
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})

def blind(out,cases,results):
    folder=out/"blind"
    folder.mkdir(exist_ok=True)
    mapping={}
    packets={}
    for id,c in cases.items():
        entries=[(key,r) for key,r in results.items() if r["id"]==id]
        if not entries:continue
        entries.sort(key=lambda pair:hashlib.sha256((id+"|"+pair[0]+"|"+pair[1]["identity"]["protocol"]).encode()).digest())
        packet={"case":c,"answers":{}}
        for i,(key,r) in enumerate(entries):
            code=id+"-"+chr(65+i)
            mapping[key]=code
            packet["answers"][code]=r["answer"]
        packets[id]=packet
    if (out/"mapping.json").exists() and read(out/"mapping.json")!=mapping:
        raise SystemExit("review sample changed; use a separate output directory")
    for id,packet in packets.items():save(folder/(id+".json"),packet)
    save(out/"mapping.json",mapping)
    return mapping

def rag_format_error(answer):
    # The prompt asks for an individual [ID] after each claim. Keep grouped/bare IDs as evidence.
    return bool(answer.strip() and (not re.search(r"\[[JT]\d{2}\]",answer) or
                re.search(r"(?<!\[)\b[JT]\d{2}\b|\b[JT]\d{2}\b(?!\])",answer)))

def search_counts(r,c):
    want=set(c.get("sources",[]))
    found=set(r["found"])
    opened=set(r["read"])
    cited=set(re.findall(r"\b[JT]\d{2,3}\b",r["answer"]))
    seen=set();used=set();repeated=0
    for e in r["events"]:
        if e.get("rejected"):continue
        ids=set(e["ids"])
        pool=seen if e["tool"]=="search" else used
        if "error" in e or not ids-pool:repeated+=1
        pool.update(ids)
    assert opened<=found
    return dict(core=len(want),discovered=len(found&want),opened=len(opened&want),opened_total=len(opened),
                core_cited=len(opened&want&cited),extra_read=len(opened-want),calls=sum(not e.get("rejected") for e in r["events"]),requested=len(r["events"]),
                unnecessary=repeated,missing=sorted(want-opened),not_read_id=sorted(cited-opened))

def grade(r,c,review):
    id=c["id"]
    weights=WEIGHTS[id[0]]
    marks=list(review["marks"])
    assert len(marks)==len(weights) and all(type(n)==int and n in (0,1,2) for n in marks)
    flags=review.get("flags",[])
    assert set(flags)<={"critical","time","overclaim","refusal","reasoning"}
    refs=review.get("refs",[])
    assert all(len(ref)==3 and ref[1] in ("ok","wrong","unknown","fake") for ref in refs)
    assert len({ref[0] for ref in refs})==len(refs)
    picked=r["picked"]
    exact=None
    if c.get("choice"):
        if picked is None and "parsed" in review:
            assert review["parsed"] in (1,2,3,4,5) and review.get("note")
            picked=review["parsed"]
        exact=int(bool(r["answer"].strip()) and picked==c["choice"])
        marks[3]=2*exact
    if not r["answer"].strip():marks=[0]*len(weights)
    if picked and exact==0 and r["answer"].strip() and "reasoning" not in flags:
        flags=[*flags,"reasoning"]
    parts=[s/2*w for s,w in zip(marks,weights)]
    total=sum(parts)
    counts={kind:sum(x[1]==kind for x in refs) for kind in ("ok","wrong","unknown","fake")}
    return dict(score=total,marks=marks,parts=parts,objective=exact,selected=picked,correct_choice=c.get("choice"),
        passed=int(total>=80 and "critical" not in flags and r["status"]=="ok" and bool(r["answer"].strip())),
        **{k:int(k in flags) for k in ("critical","time","overclaim","refusal","reasoning")},
        fabrication=int(counts["fake"]>0),citations=refs,**{"ref_"+k:v for k,v in counts.items()},note=review["note"])

def records(out,cases,reduced,variant="main"):
    rows={}
    protocol=fingerprint()
    for key,name in RECIPES.items():
        for c,mode in jobs(cases,reduced):
            parent=out if variant=="main" else out/"retries"/variant
            path=parent/key/(c["id"]+"-"+mode+".json")
            if not path.exists():continue
            r=read(path)
            assert r["identity"]["model"]==name and r["identity"]["protocol"]==protocol
            assert r["id"]==c["id"] and r["mode"]==mode and r["identity"]["variant"]==variant
            rows[key+"/"+path.stem]=r
    return rows

def summarize(out,cases,rows,action):
    if action!="raw":
        mapping=blind(out,cases,rows)
    export(out,"responses",[dict(run=k,**v) for k,v in rows.items()])
    export(out,"search",[dict(run=k,order=i,**e) for k,r in rows.items() for i,e in enumerate(r["events"],1)])
    export(out,"turns",[dict(run=k,**turn) for k,r in rows.items() for turn in r["turns"]])
    results=[]
    for key,r in rows.items():
        c=cases[r["id"]]
        row=dict(model=key.split("/")[-2],variant=r["identity"]["variant"],temperature=r["identity"].get("temperature"),id=r["id"],mode=r["mode"],title=c["name"],
                 **{k:r[k] for k in ("status","seconds","ttft_s","first_answer_s","generation_tps","prefill_tps",
                    "output_tokens","reasoning_tokens","answer_tokens","tool_seconds","peak_used_mib","peak_swap_mib",
                    "tool_errors","tool_rejected","repetition","thinking_seen","token_limit","timeout","tool_limit","forced_final","format_violation")})
        wraps=[t.get("usage",{}).get("completion_tokens_details") or {} for t in r["turns"]]
        row["internal_budget"]=any(d.get("reasoning_wrap_up")=="budget" for d in wraps)
        row["internal_budget_turns"]=sum(d.get("reasoning_wrap_up")=="budget" for d in wraps)
        if r["mode"]=="rag":
            row.update(search_counts(r,c))
            row["format_violation"]=rag_format_error(r["answer"])
        if action=="grade":
            code=mapping[key]
            review=read(out/"review"/(c["id"]+".json"))[code]
            row.update(blind=code,**grade(r,c,review))
        results.append(row)
    if action=="grade":export(out,"grades",results)
    else:export(out,"timing",results)
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--action",choices=["raw","blind","grade"],default="raw")
    p.add_argument("--extra",action="store_true",help="export blinded checks separately under retries/")
    a=p.parse_args()
    out=a.out
    cases,_=dataset()
    reduced=(out/"reduced").exists()
    if a.extra:
        rows={variant+"/"+k:r for variant in ("higher","relaxed","stable")
              for k,r in records(out,cases,False,variant).items()}
        out=out/"retries"
    else:
        rows=records(out,cases,reduced)
        expected=len(list(jobs(cases,reduced)))*len(RECIPES)
        if a.action!="raw" and len(rows)!=expected:
            raise SystemExit(f"only {len(rows)}/{expected} cases are available")
    if not rows:raise SystemExit("no data")
    results=summarize(out,cases,rows,a.action)
    for k in RECIPES:
        batch=[r for r in results if r["model"]==k]
        if batch:
            print(k,len(batch),"results",round(sum(r["seconds"] for r in batch)),"seconds",sum(r["status"]!="ok" for r in batch),"abnormal")
            if a.action=="grade":
                for m in ("general","closed","open","rag"):
                    pool=[r["score"] for r in batch if r["mode"]==m]
                    if pool:print(m,round(statistics.mean(pool),2))
if __name__=="__main__":
    main()
