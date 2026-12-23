"""Executable focused synthetic controls; exact public-source fixture optional."""
import copy
import json
import os
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory

from knowledge_engine.collaborative import Workspace
from knowledge_engine.occurrence_compatibility import project

from exact_replay_fixture import load_exact_replay_bytes, sha


class Evidence:
    def __init__(self, scope, pages):
        self.scope = scope
        self.pages = pages
        self.revoked = False
        self.token = sha(b"disposable activation")
        self.original = sha(b"disposable original")

    def documents(self):
        return {"documents":[dict(self.scope,available=True)]}

    def read(self, document, revision, **kwargs):
        assert document == self.scope["document_id"] and revision == self.scope["revision_id"]
        return dict(self.scope,page_count=len(self.pages)), self.pages

    def reconcile(self, document, revision, snapshot, claims, **kwargs):
        assert snapshot == self.scope["snapshot_sha256"]
        for p in claims:
            assert p["page_sha256"] == self.pages[p["physical_page"]-1]["text_sha256"]
        for span in kwargs.get("spans", []):
            p = self.pages[span["physical_page"]-1]
            assert sha(p["text"][span["char_start"]:span["char_end"]].encode()) == span["quote_sha256"]
        positive = "spans" in kwargs
        if positive:
            assert kwargs["original_id"] == self.original and kwargs["expected_activation_lineage"] == self.token
        withhold = not positive or self.revoked
        return dict(revision_current=True, activation_lineage=self.token, original_id=self.original,
            activation_continuity="verified", withhold=withhold, pages=[dict(physical_page=q["physical_page"],
                digest_matches=True, extraction_eligible=True, withhold=withhold,reasons=[]) for q in claims])


@unittest.skipUnless(os.environ.get("KE_OCCURRENCE_FROZEN") and os.environ.get("KE_OCCURRENCE_PAGES"),
                     "owner-private exact fixture paths required")
class ExactFixture(unittest.TestCase):
    def setUp(self):
        self.root = TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        raw, page_bytes = load_exact_replay_bytes(
            os.environ["KE_OCCURRENCE_FROZEN"], os.environ["KE_OCCURRENCE_PAGES"])
        self.bundle = json.loads(raw)
        self.pages = list(map(json.loads,page_bytes.splitlines()))
        self.scope = {k:self.bundle["binding"][k] for k in ("document_id","revision_id","source_sha256","snapshot_sha256")}
        self.ev = Evidence(self.scope,self.pages)
        self.bundle["binding"].update(guarded_original_id=self.ev.original,guarded_activation_lineage=self.ev.token)
        self.rows = [r["engine"] for r in self.bundle["rows"]]
        self.calls=[]
    def discover(self,*args):
        self.calls.append("discover")
        return {"status":"incomplete","candidates":self.rows,"occurrence_bundle":self.bundle}
    def workspace(self, enabled):
        return Workspace(self.root.name,self.ev,self.discover,activation_reconciliation=True,
            guarded_admission=True,reviewer_issuer="https://fixture.invalid",occurrence_compatibility=enabled)
    def state(self):
        body = json.loads((Path(self.root.name)/"workspace.json").read_bytes())
        return body,next(iter(body["revisions"].values()))
    def test_persist(self):
        w=self.workspace(True)
        self.assertEqual(w.poll_once(),"incomplete")
        body,item=self.state()
        self.assertEqual(len(item["candidates"]),39)
        self.assertTrue(all(x["status"]=="provisional" for x in item["candidates"].values()))
        self.assertEqual(body["audit"],[])
        b=item["occurrence_final"]
        self.assertEqual(b["stage"],"WORKSPACE_COMMITTED")
        self.assertEqual(len(b["private"]["bundle"]["rows"]),68)
        self.assertEqual(len(b["private"]["quarantined_occurrence_ids"]),29)
        self.assertEqual(len(b["private"]["bundle"]["raw_provider_groups"]),7)
    def test_stock_disabled(self):
        self.assertEqual(self.workspace(False).poll_once(),"failed")
        self.assertEqual(self.state()[1]["candidates"],{})
    def test_revocation_and_recovery(self):
        w=self.workspace(True)
        original=w._commit_occurrence_final
        def interrupt(*a):
            self.ev.revoked=True
            return original(*a)
        w._commit_occurrence_final=interrupt
        self.assertEqual(w.poll_once(),"withheld")
        self.assertEqual(self.state()[1]["occurrence_final"]["stage"],"FINAL_PREPARED")
        self.assertEqual(self.state()[1]["candidates"],{})
        self.ev.revoked=False
        self.assertEqual(self.workspace(True).poll_once(),"incomplete")
        self.assertEqual(self.calls,["discover"])
        self.assertEqual(len(self.state()[1]["candidates"]),39)
    def test_changed_offset(self):
        cloned=copy.deepcopy(self.bundle)
        row=next(x for x in cloned["rows"] if x["eligible"])
        row["utf8"][0]+=1
        with self.assertRaises(ValueError):
            project(cloned,self.rows,cloned["binding"],self.pages)

    def test_ack_late_denial_preserves_commit(self):
        w=self.workspace(True)
        original=w._ack_occurrence_final
        def interrupt(*a):
            self.ev.revoked=True
            return original(*a)
        w._ack_occurrence_final=interrupt
        self.assertEqual(w.poll_once(),"withheld")
        _,item=self.state()
        self.assertEqual(item["status"],"incomplete")
        self.assertEqual(len(item["candidates"]),39)
        self.assertIs(item["occurrence_final"]["ack_pending"],True)
        self.ev.revoked=False
        self.assertEqual(self.workspace(True).poll_once(),"incomplete")
        self.assertIs(self.state()[1]["occurrence_final"]["ack_pending"],False)
        self.assertEqual(self.calls,["discover"])

    def test_recomputed_self_hash_cannot_publish_altered_projection(self):
        from knowledge_engine.collaborative import canonical_sha256
        w=self.workspace(True);w._commit_occurrence_final=lambda *args:"withheld"
        self.assertEqual(w.poll_once(),"withheld")
        with w._transaction() as state:
            from knowledge_engine.collaborative import _save
            item=next(iter(state["revisions"].values()))
            b=item["occurrence_final"]
            next(iter(b["data"]["candidates"].values()))["evidence"]["attribution"]="tampered"
            b["sha256"]=canonical_sha256(b["data"])
            _save(w._state,state)
        self.assertEqual(self.workspace(True).poll_once(),"withheld")
        self.assertEqual(self.state()[1]["candidates"],{})
        self.assertEqual(self.calls,["discover"])

    def test_new_marked_run_reopens_without_replaying_blindly(self):
        entered=[]
        def isolated_checkpoint_discover(row,path):
            entered.append((row.get("_occurrence_resume"),path))
            if len(entered)==1:
                raise ValueError("simulated interruption at durable provider boundary")
            self.assertIs(row["_occurrence_resume"],True)
            self.assertEqual(path,entered[0][1])
            return self.discover(row,path)
        isolated_checkpoint_discover._experimental_checkpoint=True
        def own_workspace():
            return Workspace(self.root.name,self.ev,isolated_checkpoint_discover,
                activation_reconciliation=True,guarded_admission=True,
                reviewer_issuer="https://fixture.invalid",occurrence_compatibility=True)
        self.assertEqual(own_workspace().poll_once(),"withheld")
        self.assertEqual(self.state()[1]["occurrence_running"],1)
        self.ev.revoked=True
        self.assertEqual(own_workspace().poll_once(),"withheld")
        self.assertEqual(len(entered),1)
        self.ev.revoked=False
        self.assertEqual(own_workspace().poll_once(),"incomplete")
        self.assertEqual(len(entered),2)

    def test_raw_association_tampering_denied(self):
        cloned = copy.deepcopy(self.bundle)
        cloned["rows"][0]["value_sha256"] = cloned["rows"][1]["value_sha256"]
        with self.assertRaises(ValueError):
            project(cloned,self.rows,cloned["binding"],self.pages)

    def test_explicit_wrapped_durable_hold_never_publishes(self):
        from knowledge_engine.durable_extraction import DurableHold
        def invoke(*args):
            try:
                raise DurableHold("in-flight provider")
            except DurableHold as exc:
                raise RuntimeError("provider wrapper") from exc
        invoke._experimental_checkpoint=True
        w=Workspace(self.root.name,self.ev,invoke,activation_reconciliation=True,
            guarded_admission=True,reviewer_issuer="https://fixture.invalid",occurrence_compatibility=True)
        self.assertEqual(w.poll_once(),"withheld")
        path=Path(self.root.name)/"workspace.json"
        before=path.read_bytes()
        self.assertEqual(w.poll_once(),"withheld")
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.state()[1]["candidates"],{})

    def test_non_durable_exception_is_not_suppressed(self):
        def invoke(*args):
            raise RuntimeError("unrelated provider failure")
        invoke._experimental_checkpoint=True
        w=Workspace(self.root.name,self.ev,invoke,activation_reconciliation=True,
            guarded_admission=True,reviewer_issuer="https://fixture.invalid",occurrence_compatibility=True)
        with self.assertRaisesRegex(RuntimeError,"unrelated"):
            w.poll_once()

    def test_flag_off_hides_committed_experimental_candidate(self):
        from knowledge_engine.collaborative import Principal, WorkspaceError
        self.assertEqual(self.workspace(True).poll_once(),"incomplete")
        path=Path(self.root.name)/"workspace.json"
        before=path.read_bytes()
        off=self.workspace(False)
        with self.assertRaises(WorkspaceError) as err:
            off.workspace_candidates(Principal("member","USER"),self.scope["document_id"],
                self.scope["revision_id"],disposition="provisional",kind=None,query=None,
                offset=0,limit=12,generation=None)
        self.assertEqual(err.exception.code,404)
        self.assertEqual(path.read_bytes(),before)


class BoundSyntheticControls(unittest.TestCase):
    """Compare the real private occurrence projection with display consolidation."""
    def setUp(self):
        self.binding = {k: sha(k.encode()) for k in (
            "document_id", "revision_id", "source_sha256", "snapshot_sha256",
            "guarded_original_id", "guarded_activation_lineage",
            "parser_sha256", "model_manifest_sha256")}
        self.binding["model"] = "fixture-only"
        self.pages = [
            {"physical_page": n, "text": text, "text_sha256": sha(text.encode()),
             "extraction_status": "extracted_unverified"}
            for n, text in enumerate(("Ada spoke.", "– Ada spoke."), 1)
        ]

    def row(self, *, sid=1, page=1, stage="A", **changes):
        text = self.pages[page - 1]["text"]
        quote = "Ada spoke."
        start = text.index(quote)
        return dict({
            "candidate_id": f"cand-{sid:016x}", "pass": stage, "knowledge_type": "relationship",
            "document_id": self.binding["document_id"], "revision_id": self.binding["revision_id"],
            "page_number": page, "text_sha256": self.pages[page - 1]["text_sha256"],
            "page_extraction_status": "extracted_unverified",
            "anchor_status": "exact_unique_text", "validation_status": "verified",
            "char_start": start, "char_end": start + len(quote), "exact_quote": quote,
            "extracted_statement": quote, "subject": "Ada", "predicate": "spoke",
            "object": "court", "attribution": "witness", "evidence_class": "explicit_statement",
        }, **changes)

    def bundle(self, rows):
        from knowledge_engine.occurrence_compatibility import build_bundle
        groups = []
        for ordinal, row in enumerate(rows, 1):
            label = row["knowledge_type"] if row["pass"] == "A" else "speaks_at"
            obj = {label: row["exact_quote"], label + "_attributes": {
                k: row[k] for k in ("subject", "predicate", "object", "attribution", "evidence_class")}}
            raw = json.dumps({"model": self.binding["model"],
                              "response": json.dumps({"extractions": [obj]})})
            groups.append({"group": ordinal, "stage": row["pass"], "page": row["page_number"],
                           "raw": raw, "sha256": sha(raw.encode())})
        return build_bundle(self.binding, groups, rows, self.pages)

    def test_eligible_duplicate_stock_identity_withholds(self):
        rows = [self.row(), self.row()]
        bundle = self.bundle(rows)
        self.assertEqual(len({m["occurrence_id"] for m in bundle["rows"]}), 2)
        with self.assertRaisesRegex(ValueError, "Private occurrence proof withheld"):
            project(bundle, rows, self.binding, self.pages)

    def test_bound_same_id_conflicts_withhold(self):
        for name, alternative in {
            "mixed eligibility": self.row(anchor_status="unresolved_text",
                                          char_start=None, char_end=None),
            "semantic payload": self.row(attribution="tribunal"),
            "cross-page": self.row(page=2),
            "A/B": self.row(stage="B"),
        }.items():
            with self.subTest(name=name):
                rows = [self.row(), alternative]
                bundle = self.bundle(rows)
                for row in rows:
                    # Each binding is acceptable by itself; the shared stock ID causes withholding.
                    project(self.bundle([row]), [row], self.binding, self.pages)
                with self.assertRaisesRegex(ValueError, "Private occurrence proof withheld"):
                    project(bundle, rows, self.binding, self.pages)

    def test_project_retains_each_report_variant(self):
        from knowledge_engine.outputs import deduplicate
        from knowledge_engine.occurrence_compatibility import encode
        for name, alternative in {
            "attribution": self.row(sid=2, attribution="tribunal"),
            "evidence class": self.row(sid=2, evidence_class="judicial_finding"),
            "pass": self.row(sid=2, stage="B"),
            "page and offsets": self.row(sid=2, page=2),
            "visible qualifiers": self.row(sid=2, anchor_status="unresolved_text",
                                           validation_status="quarantined", char_start=None, char_end=None),
        }.items():
            with self.subTest(name=name):
                rows = [self.row(), alternative]
                before = encode(rows)
                # Display now preserves distinct evidence class/attributed actor.
                # Pass/page/qualifier variants still coalesce in this helper,
                # but private occurrence identity/denominators never depend on it.
                self.assertEqual(len(deduplicate(rows)), 2 if name in {"attribution", "evidence class"} else 1)
                bundle = self.bundle(rows)
                frame, selected = project(bundle, rows, self.binding, self.pages)
                self.assertEqual(encode(rows), before)
                self.assertEqual([m["engine"] for m in frame["bundle"]["rows"]], rows)
                ids = [m["occurrence_id"] for m in bundle["rows"]]
                self.assertEqual(len(set(ids)), 2)
                unanchored = name == "visible qualifiers"
                self.assertEqual(selected, rows[:1] if unanchored else rows)
                self.assertEqual(frame["quarantined_occurrence_ids"], ids[1:] if unanchored else [])
                if unanchored:
                    self.assertEqual(bundle["rows"][1]["codepoints"], [None, None])
                    self.assertIsNone(bundle["rows"][1]["utf8"])
                if name == "page and offsets":
                    self.assertEqual(bundle["rows"][1]["codepoints"], [2, 12])
                    self.assertEqual(bundle["rows"][1]["utf8"][:2], [4, 14])
