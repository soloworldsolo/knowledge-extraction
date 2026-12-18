"""Native Workspace seams; read-only frozen inputs, synthetic source authority."""
import json
import unicodedata
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from knowledge_engine.collaborative import Workspace, WorkspaceError, Principal, USER, _save, canonical_sha256
from knowledge_engine.experimental_authority import resolution_configuration, PERMIT
from knowledge_engine import evidence_resolution
from test_occurrence_compatibility import Evidence, RAW_SHA, PAGE_SHA, sha

@pytest.fixture
def workspace_inputs(tmp_path):
    old=Path("/private/tmp/ARCH016B1013-StockCompat.DKP0HX")
    if not old.is_dir():
        pytest.skip("Benchmark replay fixture absent")
    raw=(old/"ledger/occurrences.json").read_bytes()
    pages=(old/"pages.jsonl").read_bytes()
    assert sha(raw)==RAW_SHA and sha(pages)==PAGE_SHA
    b=json.loads(raw)
    keys=("document_id","revision_id","source_sha256","snapshot_sha256")
    scope={k:b["binding"][k] for k in keys}
    ev=Evidence(scope,[json.loads(x) for x in pages.splitlines()])
    b["binding"].update(guarded_original_id=ev.original,guarded_activation_lineage=ev.token)
    for sub in ("workspace","checkpoints"):
        (tmp_path/sub).mkdir(mode=0o700)
    permit=tmp_path/".ke-experimental-disposable"
    permit.write_bytes(PERMIT)
    permit.chmod(0o600)
    env={"KE_EXPERIMENTAL_DURABLE_EXTRACTION":"1","KE_EXPERIMENTAL_DURABLE_ROOT":str(tmp_path),
         "KE_WORKSPACE":str(tmp_path/"workspace"),"KE_EXPERIMENTAL_EVIDENCE_RESOLUTION":"1"}
    def discover(*args):
        return {"status":"incomplete","candidates":[r["engine"] for r in b["rows"]],"occurrence_bundle":b}
    def startup(enabled):
        env["KE_EXPERIMENTAL_EVIDENCE_RESOLUTION"]="1" if enabled else "0"
        return Workspace(tmp_path/"workspace",ev,discover,activation_reconciliation=True,guarded_admission=True,
                         reviewer_issuer="https://fixture.invalid",occurrence_compatibility=True,
                         evidence_resolution=resolution_configuration(env,True))
    return ev,scope,env,startup

def fields(scope):
    return (scope["document_id"],scope["revision_id"])

def test_private_metadata_authority_restart_and_default_off(workspace_inputs):
    ev,scope,env,startup=workspace_inputs
    ws=startup(True)
    assert ws.poll_once()=="incomplete"
    with ws._transaction() as state:
        item=next(iter(state["revisions"].values()))
        assert len(item["candidates"])==39 and item["evidence_resolution_expected"]==1
    before=ws._state.read_bytes()
    principal=Principal("fixture-user",USER)
    with pytest.raises(WorkspaceError) as blocked:
        ws._private_evidence_resolution(Principal("fixture-user","UNKNOWN"),*fields(scope))
    assert blocked.value.code==403
    assert ws._private_evidence_resolution(principal,*fields(scope))["outcome"]=="resolved"
    ev.revoked=True
    with pytest.raises(WorkspaceError):
        ws._private_evidence_resolution(principal,*fields(scope))
    ev.revoked=False
    off=startup(False)
    assert off._private_evidence_resolution(principal,*fields(scope)) is None
    rows=off.workspace_candidates(principal,*fields(scope),disposition="provisional",kind=None,query=None,limit=1,offset=0,generation=None)
    assert rows["candidates"] and off._state.read_bytes()==before
    on=startup(True)
    with on._transaction() as state:
        final=next(iter(state["revisions"].values()))["occurrence_final"]
        del final["private"]["evidence_resolution"]
        del final["evidence_resolution_sha256"]
        _save(on._state,state)
    with pytest.raises(WorkspaceError):
        on._private_evidence_resolution(principal,*fields(scope))

def test_locator_policy_matches_exact_runtime_and_tier_order():
    policy=Workspace._evidence_locator_policy()
    assert type(policy["version"]) is int and policy["version"]==1
    assert policy["primary"]=="B" and policy["auditor"]=="C-unconditional"
    assert policy["tiers"]==[tier[0] for tier in evidence_resolution._TIERS]
    assert policy["unicode_version"]==unicodedata.unidata_version
    assert Workspace._evidence_locator_policy_matches(policy)
    for changed in ({**policy,"version":True}, {**policy,"version":2},
                    {**policy,"unicode_version":"0.0.0"}, {**policy,"auditor":"C-selective"},
                    {**policy,"tiers":list(reversed(policy["tiers"]))}, None):
        assert not Workspace._evidence_locator_policy_matches(changed)


@pytest.mark.parametrize(("name","value"),[
    ("version",True),("version",2),("unicode_version","0.0.0"),
    ("primary","C"),("auditor","C-selective"),("tiers",["whitespace","exact"]),
])
def test_private_read_withholds_rehashed_wrong_locator_pin(workspace_inputs,name,value):
    _,scope,_,startup=workspace_inputs
    ws=startup(True)
    assert ws.poll_once()=="incomplete"
    principal=Principal("fixture-user",USER)
    assert ws._private_evidence_resolution(principal,*fields(scope))["outcome"]=="resolved"
    with ws._transaction() as state:
        final=next(iter(state["revisions"].values()))["occurrence_final"]
        envelope=final["private"]["evidence_resolution"]
        envelope["locator_policy"][name]=value
        final["evidence_resolution_sha256"]=canonical_sha256(envelope)
        _save(ws._state,state)
    with pytest.raises(WorkspaceError) as held:
        ws._private_evidence_resolution(principal,*fields(scope))
    assert held.value.code==409


def test_pending_enabled_record_does_not_downgrade(workspace_inputs,monkeypatch):
    _,_,_,startup=workspace_inputs
    ws=startup(True)
    monkeypatch.setattr(ws,"_commit_occurrence_final",lambda *_:"withheld")
    assert ws.poll_once()=="withheld"
    before=ws._state.read_bytes()
    off=startup(False)
    assert off.poll_once()=="withheld" and off._state.read_bytes()==before
    assert startup(True).poll_once()=="incomplete"

def test_oversize_optional_result_does_not_remove_native_candidates(workspace_inputs,monkeypatch):
    _,scope,_,startup=workspace_inputs
    ws=startup(True)
    monkeypatch.setattr(evidence_resolution,"resolve",lambda *_a,**_k:{"research_only":True,"too_large":"x"*300000})
    assert ws.poll_once()=="incomplete"
    with ws._transaction() as state:
        item=next(iter(state["revisions"].values()))
        private=item["occurrence_final"]["private"]
        assert len(item["candidates"])==39 and len(private["quarantined_occurrence_ids"])==29
        assert private["evidence_resolution"]["outcome"]=="withheld"
        assert "metadata" not in private["evidence_resolution"]
    with pytest.raises(WorkspaceError):
        ws._private_evidence_resolution(Principal("fixture-user",USER),*fields(scope))

def test_startup_strict_flag_and_disposable_gates(workspace_inputs):
    _,_,env,_=workspace_inputs
    env["KE_EXPERIMENTAL_EVIDENCE_RESOLUTION"]="false"
    with pytest.raises(ValueError):
        resolution_configuration(env,True)
    env["KE_EXPERIMENTAL_EVIDENCE_RESOLUTION"]="1"
    with pytest.raises(ValueError):
        resolution_configuration(env,False)
    env["KE_EXPERIMENTAL_DURABLE_EXTRACTION"]="0"
    with pytest.raises(ValueError):
        resolution_configuration(env,True)

def test_policy_exact_owner_private_location(workspace_inputs):
    _,_,env,_=workspace_inputs
    policy_bytes=b'{"scope":{},"regions":[]}'
    env["KE_EXPERIMENTAL_EVIDENCE_RESOLUTION_POLICY_SHA256"]=sha(policy_bytes)
    path=Path(env["KE_WORKSPACE"])/".ke-evidence-resolution-policy.json"
    path.write_bytes(policy_bytes)
    path.chmod(0o600)
    config=resolution_configuration(env,True)
    assert config.policy()=={"scope":{},"regions":[]}
    renamed=path.with_name(".policy-copy")
    path.rename(renamed)
    path.symlink_to(renamed)
    with pytest.raises((ValueError,OSError)):
        config.policy()
    path.unlink()
    renamed.rename(path)
    path.write_bytes(policy_bytes+b" ")
    with pytest.raises(ValueError):
        config.policy()



def test_no_novel_config_needed_for_flag_off():
    assert resolution_configuration({},False) is None
    assert resolution_configuration({"KE_EXPERIMENTAL_EVIDENCE_RESOLUTION":"0"},True) is None


@pytest.mark.parametrize("env,guarded", [
    ({"KE_EXPERIMENTAL_EVIDENCE_RESOLUTION":"yes"},False),
    ({"KE_EXPERIMENTAL_EVIDENCE_RESOLUTION":"1"},False),
    ({"KE_EXPERIMENTAL_EVIDENCE_RESOLUTION":"1"},True),
    ({"KE_EXPERIMENTAL_EVIDENCE_RESOLUTION":"1","KE_EXPERIMENTAL_DURABLE_EXTRACTION":"0"},True),
])
def test_config_denies_without_legacy_private_fixture(env,guarded):
    with pytest.raises(ValueError):
        resolution_configuration(env,guarded)


def test_actual_entrypoint_rejects_invalid_flag_before_any_service(monkeypatch):
    from knowledge_engine import collaborative_http
    monkeypatch.setenv("KE_EXPERIMENTAL_EVIDENCE_RESOLUTION","false")
    monkeypatch.delenv("KE_EXPERIMENTAL_DURABLE_EXTRACTION",raising=False)
    def never(*_,**__):
        pytest.fail("Listener was reached")
    monkeypatch.setattr(collaborative_http,"create_server",never)
    with pytest.raises(SystemExit,match="Incomplete or invalid private Knowledge Extraction configuration"):
        collaborative_http.main()
