"""Local protocol checks, without model servers or network traffic."""
from pathlib import Path
import importlib.util
import json
import sys

import pytest

HERE = Path(__file__).resolve().parents[1] / "bench/ko-law"
def _module(name):
    spec=importlib.util.spec_from_file_location("ko_law_"+name, HERE/(name+".py"))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

run=_module("run")


@pytest.fixture
def evaluator(monkeypatch):
    monkeypatch.setitem(sys.modules,"run",run)
    return _module("evaluate")


def test_questions():
    cases,docs=run.dataset()
    assert sorted(cases)==[f"{k}{i+1}" for k,n in [('C',4),('G',8),('T',4)] for i in range(n)]
    assert len([s for s in cases.values() if s.get("choice")])==6
    full=list(run.jobs(cases,False))
    short=list(run.jobs(cases,True))
    assert full[:24]==short and len(full)==32
    for c,mode in full:
        prompt=run.content(c,mode,docs)
        assert c["prompt"] in prompt
        assert all(x not in prompt for x in c['rubric'])
        if mode!="general":
            assert c["date"] in prompt
            assert all((docs[k]["text"] in prompt)==(mode=="open") for k in c["sources"])
    assert set(docs)-{s for c in cases.values() for s in c.get("sources",[])}


def test_response_format():
    assert run.choice("**정답: ③**\n해설") == 3
    assert run.choice("정답: (4)\n1)도 검토하였다.") == 4
    assert run.choice("선택지 2)와 5)") is None
    assert run.repetition("조건을 가정하여 요건을 별도로 대조해 보아야 합니다. "*6)
    assert not run.repetition("근거가 부족하다.")


def test_scoring(evaluator):
    c={"id":"G3","choice":2}
    row={"picked":2,"answer":"정답: 2","status":"ok"}
    assert evaluator.grade(row,c,dict(marks=[2,2,2,0,2],note=""))['score']==100
    row['picked']=3
    assert evaluator.grade(row,c,dict(marks=[2]*5,note=""))['score']==75
    row['answer']=""
    assert evaluator.grade(row,c,dict(marks=[2]*5,note=""))['score']==0
    row['answer']="검토"
    g=evaluator.grade(row,{"id":"C1"},dict(marks=[2]*6,flags=['critical'],refs=[['법 제1조','unknown','검토 필요']],note=""))
    assert g['passed']==0 and g['ref_unknown']==1 and g['fabrication']==0


def test_stream_and_tool_call_chunks(monkeypatch):
    class Mock(list):
        def __enter__(self):return self
        def __exit__(self,*exc):pass

    def serve(req,timeout):
        body=json.loads(req.data)
        assert body['chat_template_kwargs']=={'enable_thinking':True,'reasoning_effort':'medium'}
        assert body["stream"] and body["max_tokens"]==8192
        def data(x):return b'data: '+json.dumps(x).encode()
        delta=[{"reasoning_content":"sampling"},
               {"tool_calls":[{"index":0,"id":"t0","function":{"name":"read","arguments":'{"ids":'}}]},
               {"tool_calls":[{"index":0,"function":{"arguments":'["P91"]}'}}]}]
        return Mock([data({"choices":[{"delta":v}]}) for v in delta]+
                    [data({"choices":[{"delta":{},"finish_reason":"tool_calls"}]}),
                     data({"choices":[],"usage":{"completion_tokens":11}}),b'data: [DONE]'])
    monkeypatch.setattr(run.urllib.request,"urlopen",serve)
    turn={"turn":1}
    msg=run.reply("http://127.0.0.1:8006/v1","q",[],True,8192,turn,[])
    assert json.loads(msg["tool_calls"][0]["function"]["arguments"])=={"ids":["P91"]}
    assert turn["thinking_delta"] and turn["reasoning_tokens"] is None
    assert turn["ttft_s"] is not None and turn["first_text_s"] is None
    assert "sampling" not in str(turn)


def test_search_metrics(evaluator):
    row={"found":["J01","T27","J02"],"read":["J01","T27"],"answer":"[J01][J02]",
         "events":[{"tool":"search","ids":["J01","T27","J02"]},{"tool":"read","ids":["J01","T27"]},
                   {"tool":"search","ids":["J01","J02"]},{"tool":"read","ids":[],"error":"bad"}]}
    s=evaluator.search_counts(row,{"sources":["J01","J02"]})
    assert (s["core"],s["discovered"],s["opened"],s["core_cited"],s["extra_read"],s["unnecessary"])==(2,2,1,1,1,2)
    assert s["not_read_id"]==["J02"]


def test_partial_and_limits(monkeypatch):
    recorded=[]
    def interrupt(base,key,msgs,tools,limit,turn,samples):
        recorded.append(limit)
        turn.update(_partial=["**정답: ③**","\\n부분 답변"],thinking_delta=True,ttft_s=0.02,first_text_s=0.8)
        raise TimeoutError("time limit")
    monkeypatch.setattr(run,"reply",interrupt)
    case={"id":"G3","choice":3,"prompt":"고르시오."}
    row=run.trial(case,"general",{},"d","local",10)
    assert row["format_violation"] and row["picked"]==3 and row["thinking_seen"]
    assert recorded==[12288] and row["timeout"] and not row["token_limit"]
    assert row["answer"].endswith("부분 답변") and "_partial" not in row["turns"][0]
    assert row["first_answer_s"]>=0.8 and row["ttft_s"]==0.02
    with pytest.raises(SystemExit):run.check_result(row,True)
    assert run.choice('{"answer": "3"}')==3
    assert run.OPTIONS["ub"]==run.OPTIONS["d"]=={}

def test_tool_exhaustion_and_answer(monkeypatch,evaluator):
    monkeypatch.setattr(run,"CALL_BUDGET",1)
    def fake(base,key,msgs,tools,limit,turn,samples):
        turn.update(ttft_s=0.1,first_text_s=None if tools else 1.2,finish="tool_calls" if tools else "stop",
                    usage={"completion_tokens":123},reasoning_tokens=55,thinking_delta=True)
        assert limit==8192
        if not tools:
            return {"content":"확인했다. [P91]"}
        call={"id":"a","function":{"name":"search","arguments":'{"query":"수리"}'}}
        return {"content":"","tool_calls":[call,dict(call,id="b")]}
    monkeypatch.setattr(run,"reply",fake)
    r=run.trial(run.PILOT_R,"rag",run.PILOT_DOCS,"ub","local",10)
    assert r["tool_limit"] and r["forced_final"] and r["status"]=="ok"
    assert not r["token_limit"] and not r["format_violation"] and r["tool_rejected"]==1
    assert r["reasoning_tokens"]==110 and r["tool_errors"]==0
    s=evaluator.search_counts(r,{"sources":["P91","P35"]})
    assert s["requested"]==2 and s["calls"]==1


def test_content_separate_from_format(evaluator):
    q={"id":"G7","choice":5}
    row={"answer":"**오번**","picked":None,"status":"ok","format_violation":True}
    review={"parsed":5,"marks":[2]*5,"flags":[],"note":"5번을 명확하게 선택"}
    result=evaluator.grade(row,q,review)
    assert result["objective"] and result["score"]==100 and not result["reasoning"]
    row["status"]="length"
    row["answer"]=""
    row["picked"]=None
    result=evaluator.grade(row,q,{"marks":[0]*5,"flags":[],"note":"잘림"})
    assert result["objective"]==0 and not result["reasoning"] and not result["passed"]


def test_blind_grade_summary(tmp_path,monkeypatch,evaluator):
    monkeypatch.setitem(sys.modules,"evaluate",evaluator)
    summary=_module("summary")
    cases,docs=run.dataset()
    (tmp_path/"review").mkdir()
    rows={}
    for key in run.RECIPES:
        for c,mode in run.jobs(cases,True):
            tag=c["id"]
            rows[key+"/"+tag+"-"+mode]=dict(
                id=tag,mode=mode,identity=dict(variant="main",protocol="test"),answer="본문",
                picked=c.get("choice"),events=[],turns=[],found=[],read=[],status="ok",
                seconds=10,ttft_s=0.2,first_answer_s=3,generation_tps=25,prefill_tps=None,
                output_tokens=250,reasoning_tokens=None,answer_tokens=None,tool_seconds=0,
                peak_used_mib=2048,peak_swap_mib=1024,tool_errors=0,tool_rejected=0,
                repetition=False,thinking_seen=True,token_limit=False,timeout=False,tool_limit=False,
                forced_final=False,format_violation=False)
    evaluator.summarize(tmp_path,cases,rows,"blind")
    for p in (tmp_path/"blind").glob("*.json"):
        data=run.read(p)
        expected=len(data["case"]["rubric"])
        assert "model" not in data and all(ans=="본문" for ans in data["answers"].values())
        run.save(tmp_path/"review"/p.name,{k:dict(marks=[2]*expected,note="검산") for k in data["answers"]})
    evaluator.summarize(tmp_path,cases,rows,"grade")
    result=summary.calculate(tmp_path)
    assert all(m["score"]==100 and m["n"]==24 and m["mc_ok"]==4 and m["tps"]==25 and
               m["reasoning_tokens"] is None and m["s_per_pass"]==10 and m["partial"]==6
               for m in result.values())


def test_native_prefill_rejects_unmatched_turns(monkeypatch,evaluator):
    monkeypatch.setitem(sys.modules,"evaluate",evaluator)
    monkeypatch.setitem(sys.modules,"summary",_module("summary"))
    native=_module("native")
    t={"turn":1,"offset_s":0.2,"usage":{"prompt_tokens":500,"completion_tokens":120}}
    rows=[{"run":"ub/G1-general","started":"1970-01-01T00:00:01+00:00","turns":[t]}]
    v={"time":1.25,"prompt_tokens":500,"reused":100,"output_tokens":120,"prompt_ms":200}
    r,a=native.basalt(rows,[{"data":{"req":v}}])
    assert r["prefill_tps"]==2000 and a[0]["cached"]==100
    v["time"]=9
    assert native.basalt(rows,[{"data":{"req":v}}])==(None,[])


def test_rag_format_and_meaning(evaluator):
    assert not evaluator.rag_format_error("쟁점[J15][J56] 및 결론 [J47]")
    assert evaluator.rag_format_error("쟁점 [J15, J56] 및 결론 [J47]")
    assert evaluator.rag_format_error("쟁점 J56 및 결론 [J47]")
    assert not evaluator.rag_format_error("")
