"""Offline checks for the Korean research benchmark."""
import importlib.util
import json
from pathlib import Path

import pytest

BASE = Path(__file__).resolve().parents[1] / "bench/research"

def module(name):
    spec = importlib.util.spec_from_file_location(name, BASE / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

run = module("run")
score = module("score")
corpus = json.loads((BASE / "corpus.json").read_text())


def test_fixed_corpus():
    assert len(corpus["docs"]) == 18
    cases = corpus["cases"] + json.loads((BASE / "live.json").read_text())
    assert len({c["id"] for c in cases}) == 10
    for c in cases:
        assert len(c["rubric"]) == 3
        if c["id"].startswith("F"):
            assert len(set(c["sources"])) == 2
            assert set(c["sources"]) <= corpus["docs"].keys()
            assert not any(ref in c["question"] for ref in c["sources"])


def test_only_open_returned_sources(tmp_path):
    seen, opened = {}, {}
    args = None, corpus["docs"], tmp_path, seen, opened
    found, _ = run.invoke("search", {"query": "NASA Mars Facts"}, *args)
    assert found[0]["id"] == "D04" and "text" not in found[0]
    with pytest.raises(ValueError):
        run.invoke("read", {"ids": ["D11", "D04"]}, *args)
    assert not opened
    data, _ = run.invoke("read", {"ids": ["D04"]}, *args)
    assert "text" in data["D04"] and "keywords" not in data["D04"]


@pytest.mark.parametrize("op,args",[("search",{"query":"http://127.0.0.1/"}),("search",{"query":"x"*141}),
                                    ("exec",{}),("read",{"ids":[]}),("read",{"ids":["D13"]})])
def test_tool_boundaries(op,args,tmp_path):
    with pytest.raises(ValueError):
        run.invoke(op,args,"OpenAlex",{},tmp_path,{},{})


def test_separate_search_read_and_citation():
    row=dict(answer="자료 [D04][D13] 및 [D09, D88]", found=["D04","D13","D09"],
             opened={"D04":{},"D09":{}},events=[],turns=[],seconds=1)
    result=score.measures(row,dict(sources=["D04","D13"]))
    assert [result[k] for k in ["found","read","cited","unread"]] == [2,1,1,2]


def test_cache_key_includes_source(monkeypatch,tmp_path):
    calls=[]
    def fake(source,query):
        calls.append((source,query))
        return {"K1":{"title":query}}
    monkeypatch.setattr(run,"online",fake)
    first,hit=run.search("OpenAlex","test",{},tmp_path)
    assert not hit
    assert run.search("OpenAlex","test",{},tmp_path) == (first,True)
    assert not run.search("한국어 위키백과","test",{},tmp_path)[1]
    assert len(calls)==2
