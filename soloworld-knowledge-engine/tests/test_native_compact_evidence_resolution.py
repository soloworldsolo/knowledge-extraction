"""Private compact Workspace qualification; no provider or listener."""
import json
import pytest

from knowledge_engine import collaborative_http, evidence_resolution_compact
from knowledge_engine.collaborative import Principal, USER, WorkspaceError, _save, canonical_sha256
from knowledge_engine.experimental_authority import resolution_configuration
from test_native_evidence_resolution import fields, workspace_inputs

FLAG = "KE_EXPERIMENTAL_COMPACT_EVIDENCE_RESOLUTION"
PRINCIPAL = Principal("fixture-user",USER)


def test_compact_disabled_and_invalid_config_before_startup(monkeypatch):
    assert resolution_configuration({},False) is None
    for flag in ("true","1"):
        monkeypatch.setenv(FLAG,flag)
        monkeypatch.setenv("KE_EXPERIMENTAL_EVIDENCE_RESOLUTION","0")
        with pytest.raises(ValueError):
            resolution_configuration({FLAG:flag},False)
        with pytest.raises(SystemExit,match="Invalid|invalid"):
            collaborative_http.main()


def test_compact_preserves_stock_and_recovers_exact_review_metadata(workspace_inputs):
    ev,scope,env,startup=workspace_inputs
    env[FLAG]="1"
    ws=startup(True)
    assert ws.poll_once()=="incomplete"
    before=ws._state.read_bytes()
    item,=json.loads(before)["revisions"].values()
    stored=item["occurrence_final"]["private"]["evidence_resolution"]
    assert item["evidence_resolution_expected"]==stored["schema"]==2
    assert len(item["candidates"])==39 and "metadata" not in stored and len(evidence_resolution_compact.spaced(stored))<=262144
    logical=ws._private_evidence_resolution(PRINCIPAL,*fields(scope))
    assert logical["schema"]==1 and logical["outcome"]=="resolved"
    assert canonical_sha256(logical)==stored["logical_envelope_sha256"]
    assert logical==startup(True)._private_evidence_resolution(PRINCIPAL,*fields(scope))
    assert ws._state.read_bytes()==before
    ev.revoked=True
    with pytest.raises(WorkspaceError):
        ws._private_evidence_resolution(PRINCIPAL,*fields(scope))
    ev.revoked=False
    env[FLAG]="0"
    off=startup(True)
    with pytest.raises(WorkspaceError):
        off._private_evidence_resolution(PRINCIPAL,*fields(scope))
    got=off.workspace_candidates(PRINCIPAL,*fields(scope),disposition="provisional",kind=None,
                                  query=None,limit=1,offset=0,generation=None)
    assert got["candidates"] and off._state.read_bytes()==before


def test_compact_enabled_reads_old_v1_without_write(workspace_inputs):
    _,scope,env,startup=workspace_inputs
    old=startup(True)
    assert old.poll_once()=="incomplete"
    before=old._state.read_bytes()
    expected=old._private_evidence_resolution(PRINCIPAL,*fields(scope))
    env[FLAG]="1"
    upgraded=startup(True)
    assert upgraded._private_evidence_resolution(PRINCIPAL,*fields(scope))==expected
    assert upgraded._state.read_bytes()==before


def test_compact_pending_downgrade_holds_then_reopens(workspace_inputs,monkeypatch):
    _,_,env,startup=workspace_inputs
    env[FLAG]="1"
    ws=startup(True)
    monkeypatch.setattr(ws,"_ack_occurrence_final",lambda *_:"withheld")
    assert ws.poll_once()=="withheld"
    before=ws._state.read_bytes()
    env[FLAG]="0"
    downgraded=startup(True)
    assert downgraded.poll_once()=="withheld" and downgraded._state.read_bytes()==before
    env[FLAG]="1"
    assert startup(True).poll_once()=="incomplete"


@pytest.mark.parametrize("edit",["bad-pin","bool-schema","bad-package"])
def test_compact_private_reads_withhold_rehashed_malformed_wrapper(workspace_inputs,edit):
    _,scope,env,startup=workspace_inputs
    env[FLAG]="1"
    ws=startup(True)
    assert ws.poll_once()=="incomplete"
    with ws._transaction() as state:
        final=next(iter(state["revisions"].values()))["occurrence_final"]
        stored=final["private"]["evidence_resolution"]
        if edit=="bad-pin":
            stored["native_projection_sha256"]="0"*64
        elif edit=="bool-schema":
            stored["schema"]=True
        else:
            stored["package"]=[]
        final["evidence_resolution_sha256"]=canonical_sha256(stored)
        _save(ws._state,state)
    with pytest.raises(WorkspaceError) as held:
        ws._private_evidence_resolution(PRINCIPAL,*fields(scope))
    assert held.value.code==409


def test_compact_wrapper_overflow_preserves_native_stock(workspace_inputs,monkeypatch):
    _,scope,env,startup=workspace_inputs
    env[FLAG]="1"
    ws=startup(True)
    # Stand-in size only, not a claim of a successfully packed stream. The wrapper's
    # own cap must reject it even if an encoder returned these bytes.
    monkeypatch.setattr(evidence_resolution_compact,"pack",lambda *_a,**_k:
                        b'{"diagnostic":"' + b"x"*262000 + b'"}')
    assert ws.poll_once()=="incomplete"
    state=json.loads(ws._state.read_bytes())
    item,=state["revisions"].values()
    final=item["occurrence_final"]["private"]
    assert len(item["candidates"])==39 and len(final["quarantined_occurrence_ids"])==29
    assert final["evidence_resolution"]["outcome"]=="withheld" and "package" not in final["evidence_resolution"]
    with pytest.raises(WorkspaceError):
        ws._private_evidence_resolution(PRINCIPAL,*fields(scope))


def test_compact_revocation_between_native_decode_and_release(workspace_inputs,monkeypatch):
    ev,scope,env,startup=workspace_inputs
    env[FLAG]="1"
    ws=startup(True)
    assert ws.poll_once()=="incomplete"
    decode=ws._decode_compact_resolution
    decoded=[]
    def revoke(*args):
        data=decode(*args)
        decoded.append(data["outcome"])
        ev.revoked=True
        return data
    monkeypatch.setattr(ws,"_decode_compact_resolution",revoke)
    before=ws._state.read_bytes()
    with pytest.raises(WorkspaceError):
        ws._private_evidence_resolution(PRINCIPAL,*fields(scope))
    assert decoded==["resolved"] and ws._state.read_bytes()==before
