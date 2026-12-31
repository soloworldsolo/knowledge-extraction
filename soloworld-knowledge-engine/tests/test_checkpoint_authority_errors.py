"""Characterize unchanged checkpoint error translation without contacting RAG."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from knowledge_engine import pipeline
from knowledge_engine.collaborative import WorkspaceError
from knowledge_engine.durable_extraction import DurableHold
from knowledge_engine.experimental_authority import PERMIT, checkpoint_factory


class CheckpointAuthorityErrorsTest(unittest.TestCase):
    def test_callback_error_translation_and_guard_denial(self):
        self.assertTrue(issubclass(WorkspaceError, ValueError))
        with TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            root.chmod(0o700)
            for name in ("workspace", "checkpoints"):
                (root / name).mkdir(mode=0o700)
            permit = root / ".ke-experimental-disposable"
            permit.write_bytes(PERMIT)
            permit.chmod(0o600)
            env = {
                "KE_EXPERIMENTAL_DURABLE_EXTRACTION": "1",
                "KE_EXPERIMENTAL_DURABLE_ROOT": str(root),
                "KE_WORKSPACE": str(root / "workspace"),
                "KE_EXPERIMENTAL_MODEL_MANIFEST_SHA256": "a" * 64,
                "KE_EXPERIMENTAL_PARSER_SHA256":
                    hashlib.sha256(Path(pipeline.__file__).read_bytes()).hexdigest(),
                "KE_LOCAL_MODEL": "fixture-model",
                "KE_LOCAL_MODEL_URL": "http://127.0.0.1:9",
                "RAG_EVIDENCE_ORIGIN": "https://fixture.invalid",
                "KE_OIDC_ISSUER": "https://fixture.invalid/realms/test",
                "KE_OIDC_HUMAN_CLIENT_ID": "fixture-client",
            }
            row = {
                key: character * 64
                for key, character in zip((
                    "document_id", "revision_id", "source_sha256",
                    "snapshot_sha256", "guarded_original_id",
                    "guarded_activation_lineage",
                ), "abcdef", strict=True)
            }

            class SyntheticWorkspace:
                _guarded_admission = True
                error = None
                calls = 0

                def _require_admission(self, item, candidates, *, exact_spans):
                    self.calls += 1
                    if self.error:
                        raise self.error
                    return item["guarded_activation_lineage"]

            workspace = SyntheticWorkspace()
            checkpoint = checkpoint_factory(root / "checkpoints", env, lambda: workspace)(row, None)
            self.assertIsNone(checkpoint.reconcile("inspect"))
            for error in (WorkspaceError(409, "fixture withheld"), ValueError("fixture withheld")):
                workspace.error = error
                for phase in ("commit", "release", "recovery"):
                    with self.subTest(error=type(error).__name__, phase=phase):
                        with self.assertRaisesRegex(DurableHold, "Current checkpoint source authority withheld"):
                            checkpoint.reconcile(phase)
            workspace.error = RuntimeError("unexpected")
            with self.assertRaisesRegex(RuntimeError, "^unexpected$") as caught:
                checkpoint.reconcile("inspect")
            self.assertIs(caught.exception, workspace.error)
            self.assertEqual(workspace.calls, 8)
            workspace._guarded_admission = False
            with self.assertRaisesRegex(DurableHold, "Current checkpoint source authority withheld"):
                checkpoint.reconcile("inspect")
            self.assertEqual(workspace.calls, 8)
