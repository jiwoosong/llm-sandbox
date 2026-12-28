"""Summarize an adjudicated run without using retries to replace the first response."""
from pathlib import Path
import argparse
import statistics
import json
from run import RECIPES, save
from evaluate import export

WEIGHTS={"general":.35,"closed":.15,"open":.25,"rag":.25}

def load_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]

def ratio(a,b):
    return a/b if b else None

def mean(rows,k="score"):
    values=[r[k] for r in rows if r.get(k) is not None]
    return statistics.mean(values) if values else None

def count(rows,k):
    return sum(r.get(k) or 0 for r in rows)

def metric(rows,raw):
    by={mode:[r for r in rows if r["mode"]==mode] for mode in WEIGHTS}
    core=by["general"]
    legal=[r for r in rows if r["mode"]!="general"]
    choice=[r for r in rows if r["objective"] is not None]
    rag=by["rag"]
    turns=[t for r in raw for t in r["turns"]]
    out={"n":len(rows),"legal":len(legal),"mc":len(choice),"rag_n":len(rag)}
    out.update({m:mean(v) for m,v in by.items()})
    out["score"]=sum(out[m]*w for m,w in WEIGHTS.items())
    for k,ids in [("definition","12"),("logic","345"),("quant","678")]:
        out[k]=mean([r for r in core if r["id"][1] in ids])
    out["premise"]=statistics.mean(r["marks"][1] for r in core)*50
    for cat in "CT":
        sub=[r for r in legal if r["id"].startswith(cat)]
        out[cat]=mean(sub)
        for mode in ("closed","open","rag"):
            out[cat+"_"+mode]=mean([r for r in sub if r["mode"]==mode])
    out["all_law"]=mean(legal)
    for a,b in [("open","closed"),("open","rag"),("rag","closed")]:
        out[a+"_"+b]=out[a]-out[b]
    out["mc_ok"]=count(choice,"objective")
    out["mc_strict"]=sum(r["objective"] and not r["format_violation"] for r in choice)
    out["mc_s"]=ratio(count(choice,"seconds"),out["mc_ok"])
    out["s_per_pass"]=ratio(count(rows,"seconds"),count(rows,"passed"))
    out["total_s"]=count(rows,"seconds")
    out["mean_s"]=mean(rows,"seconds")
    out["median_s"]=statistics.median(r["seconds"] for r in rows)
    for m in WEIGHTS:out[m+"_s"]=mean(by[m],"seconds")
    out["p90_s"]=statistics.quantiles([r["seconds"] for r in rows],n=10,method="inclusive")[8]
    out["abnormal"]=sum(r["status"]!="ok" for r in rows)
    out["no_answer"]=sum(not r["answer"].strip() for r in raw)
    out["turns"]=len(turns)
    out["delta_turns"]=sum(bool(t.get("thinking_delta")) for t in turns)
    out["usage_turns"]=sum((t.get("reasoning_tokens") or 0)>0 for t in turns)
    out["turns_on"]=sum(bool(t.get("thinking_delta")) or (t.get("reasoning_tokens") or 0)>0 for t in turns)
    out["peak_gib"]=max(r["peak_used_mib"] for r in rows)/1024
    out["swap_gib"]=max(r["peak_swap_mib"] for r in rows)/1024
    out["text_n"]=sum(r["first_answer_s"] is not None for r in rows)
    for k in ["first_answer_s","ttft_s","prefill_tps","output_tokens","reasoning_tokens","answer_tokens"]:
        out[k]=mean(rows,k)
        out[k+"_n"]=sum(r[k] is not None for r in rows)
    speeds=[r["generation_tps"] for r in rows if r["generation_tps"] is not None]
    out["tps"]=statistics.median(speeds) if speeds else None
    out["tps_n"]=len(speeds)
    for k in ["passed","thinking_seen","token_limit","timeout","tool_limit","internal_budget","internal_budget_turns","forced_final","format_violation","reasoning","tool_errors","tool_rejected","repetition","overclaim","refusal"]:
        out[k]=count(rows,k)
    out["format_correct"]=sum(r["format_violation"] and r["objective"]==1 for r in rows)
    out["no_limit_error"]=sum(r["reasoning"] and not any(r[k] for k in ("token_limit","timeout","tool_limit","internal_budget")) for r in rows)
    out["api_error"]=sum(r["status"]=="api_error" for r in rows)
    for k in ["ref_ok","ref_wrong","ref_fake","ref_unknown","fabrication","time","critical"]:
        out[k]=count(legal,k)
    out["verifiable"]=out["ref_ok"]+out["ref_wrong"]+out["ref_fake"]
    out["no_cite"]=sum(not r["citations"] for r in legal)
    out["legal_overclaim"]=count(legal,"overclaim")
    out["legal_unsupported"]=sum(bool(r["ref_wrong"] or r["ref_fake"] or r["overclaim"]) for r in legal)
    for k in ["core","discovered","opened","opened_total","core_cited","extra_read","calls","unnecessary","requested"]:
        out[k]=count(rag,k)
    out["unread_id"]=sum(len(r["not_read_id"]) for r in rag)
    complete=[r for r in rag if r["core"]==r["opened"]]
    incomplete=[r for r in rag if r["core"]>r["opened"]]
    out.update(full=len(complete),full_low=sum(r["score"]<80 for r in complete),
               partial_low=sum(r["score"]<80 for r in incomplete),partial=len(incomplete),
               full_s=mean(complete),partial_s=mean(incomplete),tool_ms=mean(rag,"tool_seconds")*1000)
    return out

def calculate(path):
    rows=load_rows(path/"grades.jsonl")
    raw=load_rows(path/"responses.jsonl")
    assert len(rows)==len(raw)
    assert len({(r["model"],r["id"],r["mode"]) for r in rows})==len(rows)
    sets=[{(r["id"],r["mode"]) for r in rows if r["model"]==model} for model in RECIPES]
    assert sets[0] and all(s==sets[0] for s in sets)
    assert all(r["variant"]=="main" for r in rows)
    data={key:metric([r for r in rows if r["model"]==key],[r for r in raw if r["run"].startswith(key+"/")]) for key in RECIPES}
    if (path/"prefill.json").exists():
        native=json.loads((path/"prefill.json").read_text())
        for k,value in native.items():
            if value["count"]==data[k]["turns"]:
                data[k]["prefill_tps"]=value["prefill_tps"]
                data[k]["prefill_tps_n"]=value["count"]
    save(path/"summary.json",data)
    export(path,"summary",[dict(model=k,**v) for k,v in data.items()])
    return data

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    result=calculate(p.parse_args().out)
    for k,d in result.items():
        print(k,round(d["score"],2),d["n"],"runs",round(d["mean_s"],1),"seconds")
