import copy
from pathlib import Path

import pytest

from knowledge_engine.collaborative import Principal, Workspace, WorkspaceError
from knowledge_engine.durable_extraction import DurableHold
from knowledge_engine.evidence_client import EvidenceClient, EvidenceError
from knowledge_engine.regional_preparation import (
    CHECKPOINT, EVIDENCE, RegionalPreparationJournal, digest, occurrences, prepared_plan,
)
from test_regional_admission import GateWire, RagWire, ISSUER, gate, payload

ACTOR = Principal("synthetic actor", "USER")


def world(home, *, enabled=True):
    d,pin=payload()
    rw,cw=RagWire(d,pin),GateWire()
    c=EvidenceClient("https://localhost:8443","fictional-key")
    c._opener=rw
    w=Workspace(home,c,lambda *_:pytest.fail("dispatch must not run"),
                guarded_admission=True,activation_reconciliation=True,occurrence_compatibility=True,
                reviewer_issuer=ISSUER,case_gate=gate(pin,cw),regional_admission=pin,regional_preparation=enabled)
    return w,d,pin,rw,cw


def test_explicit_opt_in_default_off_no_wire(tmp_path):
    w,_,_,rw,cw=world(tmp_path/"ws",enabled=False)
    with pytest.raises(WorkspaceError) as e:w.prepare_regional(ACTOR)
    assert e.value.code==404 and not rw.calls and not cw.calls


def test_exact_prompt_groups_bound_untruncated_source_and_future_context(tmp_path):
    w,d,pin,_,_=world(tmp_path/"ws")
    plan=prepared_plan(d,pin)
    assert plan==prepared_plan(d,pin)
    assert [p["authorized_excerpt_count"] for p in plan["page_roster"]]==[1,0]
    u=plan["input_units"][0]
    assert u["physical_page"]==1 and u["actual_token_count"] is None and u["rendered_utf8_bytes"]<1249
    source=u["source_intervals"][0]; raw=d["pages"][0]["spans"][0]
    assert (source["start"],source["end"],source["utf8_start"],source["utf8_end"])==(0,10,0,12)
    assert source["region"]["id"]==raw["region"]["id"]
    for x in plan["context_bounds"].values():
        assert x["max_rendered_input_tokens"]+x["output_reserved"]+x["safety_margin"]==x["context"]
    r=w.prepare_regional(ACTOR)
    assert r["exact_tokens"] is None and r["B_state"]=="WITHHELD_NO_REVIEWED_GENUINE_A"
    assert not r["generation_authorized"] and r["provider_attempts"]==r["facts_written"]==0
    assert r["plan_sha256"]==r["checkpoint_stage_sha256"]
    directory=w.directory/r["checkpoint_id"]
    assert len(list(directory.glob("stage-*")))==3
    assert not any("payable" in p.read_text() for p in directory.glob("stage-*"))
    assert not w._state.exists()


def test_replay_idempotent_and_revoked_retry_never_reads_or_rewrites(tmp_path):
    folder=tmp_path/"ws"
    w,_,_,rw,_=world(folder)
    first=w.prepare_regional(ACTOR)
    paths=list((folder/first["checkpoint_id"]).glob("stage-*"))
    pinned={p:(p.stat().st_mtime_ns,p.read_bytes()) for p in paths}
    w2,_,_,rw2,cw2=world(folder)  # Fresh workspace + transport objects.
    assert w2.prepare_regional(ACTOR)==first and rw2.calls>0 and rw.calls>0
    assert pinned=={p:(p.stat().st_mtime_ns,p.read_bytes()) for p in paths}
    cw2.revoked=True
    before=rw2.calls
    with pytest.raises(WorkspaceError,match="withheld"):w2.prepare_regional(ACTOR)
    assert before==rw2.calls and not w2._state.exists()
    assert pinned=={p:(p.stat().st_mtime_ns,p.read_bytes()) for p in paths}


@pytest.mark.parametrize("fault",["plan","predecessor-missing","unknown-intent"])
def test_corrupt_or_incompatible_journal_never_rewrites_terminal(tmp_path,fault):
    w,_,_,_,_=world(tmp_path/"ws")
    x=w.prepare_regional(ACTOR); directory=w.directory/x["checkpoint_id"]
    end=directory/("stage-"+digest(CHECKPOINT.encode()))
    evidence=directory/("stage-"+digest(EVIDENCE.encode()))
    if fault=="plan":end.write_bytes(end.read_bytes()+b"\n")
    if fault=="predecessor-missing":evidence.unlink()
    if fault=="unknown-intent":(directory/"call-legacy-intent").write_bytes(b"incompatible")
    before=end.read_bytes()
    with pytest.raises(WorkspaceError,match="withheld"):w.prepare_regional(ACTOR)
    assert end.read_bytes()==before


def test_generation_locked_journal_cannot_obtain_provider():
    # Does not need a filesystem or model object to deny.
    with pytest.raises(DurableHold,match="mechanically unavailable"):
        RegionalPreparationJournal.extract(None,object(),object())


def test_duplicate_and_exact_full_witness_only_never_publish_fact(tmp_path):
    w,d,pin,_,_=world(tmp_path/"ws")
    name,_,_,row=next(occurrences(d))
    ok={"kind":"statement","witness":name,"claim":row["text"],"literal":row["text"],
        **{k:row[k] for k in ("start","end","utf8_start","utf8_end")}}
    result=w.inspect_regional_fixture(ACTOR,[ok,ok,ok|{"claim":"proof of an unsupported payment"},
        ok|{"witness":"0"*64},ok|{"kind":"relationship"},ok|{"start":1,"utf8_start":3,
         "claim":ok["claim"][1:],"literal":ok["literal"][1:]}])
    assert [x["status"] for x in result["decisions"]]==["anchored_fixture_only_not_a_fact",
        "duplicate_fixture_occurrence_withheld"]+["withheld_unsupported_or_incomplete"]*4
    assert result["decisions"][0]["fixture_candidate_id"]==result["decisions"][1]["fixture_candidate_id"]
    assert result["facts_written"]==0 and not w._state.exists()


def test_oversized_window_withheld_without_cutting_the_authorized_span():
    d,pin=payload()
    # Reissue an internally consistent *fictional* response+scope for a larger region.
    from knowledge_engine.evidence_client import canonical_sha256
    from knowledge_engine.regional_admission import BINDING,IDS,SCOPE,RegionalAdmissionPin
    p=d["pages"][0]
    t="₹"*1500
    span=p["spans"][0]
    span.update(end=len(t),utf8_end=len(t.encode()),text=t,literal_sha256=digest(t.encode()))
    roster={"schema":SCOPE,"binding":{k:d[k] for k in BINDING},
            **{k:d[k] for k in ("revision_id","activation_id","original_id","review_sha256")},
            "pages":[{"physical_page":x["physical_page"],"raw_text_sha256":x["raw_text_sha256"],
                      "spans":[{"start":y["start"],"end":y["end"],"region_id":y["region"]["id"]}
                               for y in x["spans"]]} for x in d["pages"]]}
    d["scope_sha256"]=canonical_sha256(roster)
    pin=RegionalAdmissionPin(**{k:d[k] for k in IDS})
    plan=prepared_plan(d,pin)
    assert plan["input_units"]==[] and len(plan["oversize_withheld"])==1 and not plan["generation_authorized"]


def test_revocation_during_journal_never_releases_recognized_plan(tmp_path):
    w,_,_,rw,cw=world(tmp_path/"ws")
    def revoke():
        if rw.calls==6:cw.revoked=True
    rw.before=revoke
    with pytest.raises(WorkspaceError,match="withheld"):w.prepare_regional(ACTOR)
    for p in w.directory.glob("regional-prepare-*"):
        assert not (p/("stage-"+digest(CHECKPOINT.encode()))).exists()
    assert not w._state.exists()


@pytest.mark.parametrize("interruption",["after_evidence_before_plan","after_plan_before_ack"])
def test_actual_process_exit_leaves_recoverable_unpublished_fixture_journal(tmp_path,interruption):
    import os
    import subprocess
    import sys
    p=tmp_path/"journal"
    code="""
import os,sys
from pathlib import Path
from knowledge_engine.regional_preparation import RegionalPreparationJournal,EVIDENCE,CHECKPOINT
with RegionalPreparationJournal(Path(sys.argv[1]),{"fixture":True},lambda _phase:None) as j:
 j.stage(EVIDENCE,{"source_scope":"fictional-only"})
 if sys.argv[2]=="after_plan_before_ack":
  j.stage(CHECKPOINT,{"intent":"preparation-only"})
 os._exit(37)
"""
    run=subprocess.run([sys.executable,"-B","-c",code,str(p),interruption],check=False,timeout=6,
                       capture_output=True,env={**os.environ,
                       "PYTHONPATH":str(Path(__file__).resolve().parents[1]/"src")})
    assert run.returncode==37 and not run.stdout and not run.stderr
    final=p/("stage-"+digest(CHECKPOINT.encode()))
    previously=final.read_bytes() if final.exists() else None
    assert (previously is not None)==(interruption=="after_plan_before_ack")
    with RegionalPreparationJournal(p,{"fixture":True},lambda _phase:None) as j:
        j.stage(EVIDENCE,{"source_scope":"fictional-only"})
        j.stage(CHECKPOINT,{"intent":"preparation-only"})
        assert len(j.require_stage(CHECKPOINT))==64
    if previously is not None:assert final.read_bytes()==previously
    assert len(list(p.glob("stage-*")))==3 and not list(p.glob("call-*"))
