"""Workspace case boundaries tested with an explicit synthetic authority."""
import json
import unittest
import os
from pathlib import Path

from knowledge_engine.collaborative import Principal, WorkspaceError
from test_occurrence_compatibility import ExactFixture, sha


class SyntheticGate:
    def __init__(self, evidence):
        self.binding = dict(evidence.scope, guarded_original_id=evidence.original,
                            guarded_activation_lineage=evidence.token,
                            case_id="synthetic-case", issuer="https://fixture.invalid",
                            subject_sha256=sha(b"owner"), enrollment_revision=1,
                            roster_generation_sha256=sha(b"generation"), recovery_generation=1,
                            actor_id="synthetic-actor", identity_epoch=1)
        self.revoked = False

    def require_principal(self, principal):
        if self.revoked or sha(principal.subject.encode()) != self.binding["subject_sha256"]:
            raise ValueError("Synthetic case unavailable")

    def require_item(self, item):
        if self.revoked or any(item.get(k) != self.binding[k] for k in (
                "document_id", "revision_id", "source_sha256", "snapshot_sha256",
                "guarded_original_id", "guarded_activation_lineage")):
            raise ValueError("Synthetic source unavailable")

    def filter_row(self, row):
        return all(row.get(k) == self.binding[k] for k in (
            "document_id", "revision_id", "source_sha256", "snapshot_sha256"))


@unittest.skipUnless(os.environ.get("KE_OCCURRENCE_FROZEN") and os.environ.get("KE_OCCURRENCE_PAGES"),
                     "owner-private exact payload fixture paths required")
class CaseFixture(unittest.TestCase):
    discover = ExactFixture.discover
    state = ExactFixture.state
    workspace = ExactFixture.workspace

    def setUp(self):
        fixture_setup(self)
        self.gate = SyntheticGate(self.ev)
        self.bundle["binding"]["private_case"] = dict(self.gate.binding)
        self.owner = Principal("owner", "USER")

    def scoped(self, gate=None):
        from knowledge_engine.collaborative import Workspace
        return Workspace(self.root.name, self.ev, self.discover,
                         activation_reconciliation=True, guarded_admission=True,
                         reviewer_issuer="https://fixture.invalid", occurrence_compatibility=True,
                         case_gate=self.gate if gate is None else gate)

    def listing(self, w, principal=None, document=None):
        return w.workspace_candidates(principal or self.owner,
                                      document or self.scope["document_id"], self.scope["revision_id"],
                                      disposition="provisional", kind=None, query=None,
                                      offset=0, limit=12, generation=None)

    def test_case_scope_never_reads_other_source(self):
        original = self.ev.documents
        other = dict(self.scope, document_id=sha(b"other synthetic case"), available=True)
        self.ev.documents = lambda: {"documents": [other, *original()["documents"]]}
        w = self.scoped()
        self.assertEqual(w.poll_once(), "incomplete")
        self.assertEqual(self.state()[1]["document_id"], self.scope["document_id"])
        self.assertEqual(len(self.listing(w)["candidates"]), 12)
        self.ev.documents = lambda: self.fail("Unscoped request reached evidence documents()")
        with self.assertRaises(WorkspaceError) as err:
            self.listing(w, document=other["document_id"])
        self.assertEqual(err.exception.code, 404)
        with self.assertRaises(WorkspaceError) as err:
            self.listing(w, principal=Principal("different-owner", "ADMINISTRATOR"))
        self.assertEqual(err.exception.code, 403)

    def test_live_revocation_after_rag_recheck_denies_delivery(self):
        w = self.scoped()
        self.assertEqual(w.poll_once(), "incomplete")
        path = Path(self.root.name) / "workspace.json"
        snapshot = path.read_bytes()
        original = self.ev.reconcile
        def revoke(*args, **kwargs):
            response = original(*args, **kwargs)
            if "spans" in kwargs:
                self.gate.revoked = True
            return response
        self.ev.reconcile = revoke
        with self.assertRaises(WorkspaceError) as err:
            self.listing(w)
        self.assertEqual(err.exception.code, 403)
        self.assertEqual(w.poll_once(), "withheld")
        self.assertEqual(path.read_bytes(), snapshot)

    def test_stale_or_missing_case_marker_cannot_reopen(self):
        self.assertEqual(self.scoped().poll_once(), "incomplete")
        with self.assertRaises(WorkspaceError):
            self.workspace(True)
        altered = SyntheticGate(self.ev)
        altered.binding["roster_generation_sha256"] = sha(b"different generation")
        with self.assertRaises(WorkspaceError):
            self.scoped(altered)
        path = Path(self.root.name) / "workspace.json"
        frame = json.loads(path.read_bytes())
        del frame["case_scope_sha256"]
        path.write_text(json.dumps(frame))
        with self.assertRaises(WorkspaceError):
            self.scoped()

    def test_same_document_changed_activation_never_reenrolls(self):
        w = self.scoped()
        self.assertEqual(w.poll_once(), "incomplete")
        reconcile = self.ev.reconcile
        def changed(*args, **kwargs):
            if kwargs.get("expected_activation_lineage") == self.gate.binding["guarded_activation_lineage"]:
                from knowledge_engine.evidence_client import EvidenceError
                raise EvidenceError("Synthetic RAG withholds stale expected activation")
            return reconcile(*args, **kwargs)
        self.ev.reconcile = changed
        self.ev.token = sha(b"synthetic replacement generation")
        self.assertEqual(w.poll_once(), "withheld")
        self.assertEqual(self.calls, ["discover"])
        with self.assertRaises(WorkspaceError):
            self.listing(w)

    def test_case_workspace_grants_no_machine_receipt_scope(self):
        w = self.scoped()
        with self.assertRaises(WorkspaceError) as err:
            w.guarded_receipt_lifecycle({})
        self.assertEqual(err.exception.code, 404)


    def test_foreign_occurrence_bundle_never_enters_native_workspace(self):
        self.bundle["binding"]["private_case"]["case_id"] = "other-case"
        self.assertEqual(self.scoped().poll_once(), "failed")
        item = self.state()[1]
        self.assertEqual(item["candidates"], {})
        self.assertNotIn("occurrence_final", item)

    def test_missing_case_bundle_scope_and_shared_fallback(self):
        del self.bundle["binding"]["private_case"]
        self.assertEqual(self.scoped().poll_once(), "failed")
        self.assertEqual(self.state()[1]["candidates"], {})

    def test_conflicting_target_roster_is_not_filtered_into_acceptance(self):
        w = self.scoped()
        self.ev.documents = lambda: {"documents": [
            dict(self.scope, available=True),
            dict(self.scope, source_sha256=sha(b"conflicting source"), available=True)]}
        self.assertEqual(w.poll_once(), "withheld")
        self.assertEqual(self.calls, [])

    def test_case_specific_runtime_candidate_id_keeps_stock_ids(self):
        from knowledge_engine.collaborative import Workspace
        from tempfile import TemporaryDirectory
        w = self.scoped()
        self.assertEqual(w.poll_once(), "incomplete")
        a = set(self.state()[1]["candidates"])
        raw_stock = [r["engine"]["candidate_id"] for r in self.bundle["rows"]]
        with TemporaryDirectory() as tmp:
            second = SyntheticGate(self.ev)
            second.binding["case_id"] = "second-synthetic-case"
            self.bundle["binding"]["private_case"] = dict(second.binding)
            other = Workspace(tmp, self.ev, self.discover, activation_reconciliation=True,
                              guarded_admission=True, reviewer_issuer="https://fixture.invalid",
                              occurrence_compatibility=True, case_gate=second)
            self.assertEqual(other.poll_once(), "incomplete")
            state = json.loads((Path(tmp)/"workspace.json").read_bytes())
            b = set(next(iter(state["revisions"].values()))["candidates"])
            self.assertEqual(len(a), 39)
            self.assertEqual(len(b), 39)
            self.assertFalse(a & b)
            self.assertEqual(raw_stock, [r["engine"]["candidate_id"] for r in self.bundle["rows"]])

    def test_actual_checkpoint_factory_binding_with_synthetic_authority(self):
        from knowledge_engine import experimental_authority as authority
        from knowledge_engine.case_authority import configuration_digest
        from knowledge_engine.durable_extraction import DurableHold
        from knowledge_engine.evidence_client import canonical_sha256
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name in ("workspace", "checkpoints"):
                (root / name).mkdir(mode=0o700)
            permit = root / ".ke-experimental-disposable"
            permit.write_bytes(authority.PERMIT)
            permit.chmod(0o600)
            env = {
                "KE_WORKSPACE": str(root / "workspace"),
                "KE_EXPERIMENTAL_DURABLE_ROOT": str(root),
                "KE_EXPERIMENTAL_DURABLE_EXTRACTION": "1",
                "KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256": sha(b"synthetic test manifest"),
                "KE_EXPERIMENTAL_PARSER_SHA256": sha(Path(authority.__file__).with_name("pipeline.py").read_bytes()),
                "KE_LOCAL_MODEL": "synthetic-transport-only", "KE_LOCAL_MODEL_URL": "https://model.invalid",
                "RAG_EVIDENCE_ORIGIN": "https://rag.invalid", "KE_OIDC_ISSUER": "https://fixture.invalid",
                "KE_OIDC_HUMAN_CLIENT_ID": "test-browser",
            }
            self.gate.binding["extraction_config_sha256"] = configuration_digest(env)
            w = self.scoped()
            factory = authority.checkpoint_factory(root / "checkpoints", env, lambda: w,
                                                   case_gate=self.gate, discovery_timeout=120)
            item = {k: self.gate.binding[k] for k in (*self.scope, "guarded_original_id",
                                                      "guarded_activation_lineage")}
            cp = factory(item, root, discovery_timeout=120)
            self.assertEqual(cp.binding_data["private_case"], self.gate.binding)
            self.assertEqual(cp.directory.name, canonical_sha256(cp.binding_data))
            with self.assertRaises(DurableHold):
                factory(dict(item, guarded_activation_lineage=sha(b"wrong")), root, discovery_timeout=120)
            with cp:
                self.assertTrue(cp.directory.is_dir())
            self.gate.revoked = True
            with self.assertRaises(DurableHold), cp:
                self.fail("Revoked checkpoint reopened")


# Importing the fixture class at module level would discover its tests a second time.
fixture_setup = ExactFixture.setUp
del ExactFixture
