"""Standalone CLI output validation, no network/workspace/provider activity."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from knowledge_engine import cli
from knowledge_engine.evidence_client import EvidenceError


class OutputCustodyTests(TestCase):
    def test_relative_aliases_and_control_bytes_rejected_before_all_access(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            real = root / "real"
            real.mkdir(mode=0o700)
            symlink = root / "alias"
            symlink.symlink_to(real, target_is_directory=True)
            dangling = root / "dangling"
            dangling.symlink_to(root / "nonexistent", target_is_directory=True)
            weak = root / "weak"
            weak.mkdir(mode=0o755)
            occupied = root / "occupied"
            occupied.mkdir(mode=0o700)
            (occupied / "synthetic").touch()
            regular = root / "file"
            regular.touch()
            options = ["relative", str(root / "missing-parent" / "leaf"), str(symlink),
                       str(symlink / "new"), str(dangling), str(dangling / "new"), str(weak),
                       str(occupied), str(regular), str(regular / "new"), str(real) + "/",
                       str(root) + "/./real", str(root) + "//real", str(real / ".." / "new"),
                       str(root / "secret\nfixture"), str(root / "secret\x7ffixture"),
                       " " + str(real), str(root / "trailing ")]
            expected = {"KE_LOCAL_MODEL": "fixture-only", "KE_LOCAL_MODEL_URL": "http://127.0.0.1:9"}
            for mode in ("ingest", "discover", "smoke", "run"):
                for output in options:
                    with self.subTest(mode=mode, output=output), patch.dict("os.environ", expected, clear=True), \
                            patch.object(cli, "EvidenceClient") as client, patch.object(cli, "ingest_revision") as ingest, \
                            patch.object(cli, "run_pass_a") as model, redirect_stderr(io.StringIO()) as error:
                        self.assertEqual(cli.main([mode, "--document-id", "fixture", "--revision-id", "fixture", "--output", output]), 1)
                        client.assert_not_called()
                        ingest.assert_not_called()
                        model.assert_not_called()
                        self.assertEqual(error.getvalue(), "Knowledge Engine: Use an explicit canonical absolute private output directory\n")
            self.assertEqual(list(real.iterdir()), [])
            self.assertFalse((root / "new").exists())

    def test_valid_existing_empty_or_new_absolute_leaf_preserved_without_creation(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            existing = root / "owner private"
            existing.mkdir(mode=0o700)
            new = root / "new"
            for path in (existing, new):
                with self.subTest(path=path), patch.object(cli, "EvidenceClient") as client, \
                        patch.object(cli, "ingest_revision", return_value={"synthetic": True}) as ingest, redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.main(["ingest", "--document-id", "fixture", "--revision-id", "fixture", "--output", str(path)]), 0)
                    client.assert_called_once()
                    ingest.assert_called_once_with(client.return_value, "fixture", "fixture", path)
            self.assertEqual(list(existing.iterdir()), [])
            self.assertFalse(new.exists())

    def test_final_directory_not_owner_is_rejected(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            leaf = root / "private"
            leaf.mkdir(mode=0o700)
            with patch("knowledge_engine.pipeline.os.geteuid", return_value=leaf.stat().st_uid + 1):
                with self.assertRaisesRegex(EvidenceError, "canonical absolute"):
                    cli.configured_output(str(leaf))

    def test_model_free_no_output_commands_unchanged(self):
        with patch.object(cli, "EvidenceClient") as client, patch.object(cli, "configured_output") as output, redirect_stdout(io.StringIO()):
            client.return_value.documents.return_value = {"documents": []}
            self.assertEqual(cli.main(["documents"]), 0)
            output.assert_not_called()


class DiscoveryReceiptPreflightTests(TestCase):
    """Fictional owner-private inputs only; no evidence or provider network."""
    DOC, REV, SOURCE, SNAP = "a" * 64, "b" * 64, "c" * 64, "d" * 64

    @classmethod
    def binding(cls):
        return dict(document_id=cls.DOC, revision_id=cls.REV,
                    source_sha256=cls.SOURCE, snapshot_sha256=cls.SNAP)

    @classmethod
    def args(cls, output):
        return ["discover", "--document-id", cls.DOC, "--revision-id", cls.REV, "--output", str(output)]

    @classmethod
    def packet(cls, path, *, binding=None, raw=None, mode=0o600):
        import hashlib
        import json
        from knowledge_engine.atomic_discovery import RECEIPT_VERSION
        if raw is None:
            raw = json.dumps({"version": RECEIPT_VERSION, "binding": cls.binding() if binding is None else binding,
                              "receipts": []}).encode()
        path.write_bytes(raw)
        path.chmod(mode)
        return ["--receipts", str(path), "--receipts-sha256", hashlib.sha256(raw).hexdigest()]

    def test_pair_and_local_receipt_guards_precede_evidence_client(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            out = root / "absent-output"
            valid = self.packet(root / "valid")
            bad = [valid[:2], valid[2:], ["--receipts-sha256", ""], valid[:-1] + ["malformed"],
                   valid[:-1] + ["0" * 64], ["--receipts", str(root / "missing-secret-filename"),
                                              "--receipts-sha256", "0" * 64],
                   self.packet(root / "weak", mode=0o644), self.packet(root / "bad-json", raw=b"not JSON"),
                   self.packet(root / "wrong-doc", binding={**self.binding(), "document_id": "f" * 64}),
                   self.packet(root / "wrong-rev", binding={**self.binding(), "revision_id": "f" * 64}),
                   self.packet(root / "invalid-pin", binding={**self.binding(), "source_sha256": True})]
            for options in bad:
                with self.subTest(options=options[0]), patch.object(cli, "EvidenceClient") as client, \
                        patch.object(cli, "ingest_revision") as ingest, redirect_stderr(io.StringIO()) as error:
                    self.assertEqual(cli.main(self.args(out) + options), 1)
                    client.assert_not_called()
                    ingest.assert_not_called()
                    self.assertFalse(out.exists())
                    self.assertNotIn("missing-secret-filename", error.getvalue())

    def test_fetched_manifest_mismatch_never_publishes_evidence_files(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            out = root / "empty-existing"
            out.mkdir(mode=0o700)
            valid = self.packet(root / "valid")
            for changed in ({"source_sha256": "f" * 64}, {"snapshot_sha256": "f" * 64}):
                with self.subTest(changed=changed), patch.object(cli, "EvidenceClient") as client, \
                        patch.object(cli, "load_pages") as load, redirect_stderr(io.StringIO()) as error:
                    client.return_value.read.return_value = ({**self.binding(), **changed, "page_count": 1}, [])
                    self.assertEqual(cli.main(self.args(out) + valid), 1)
                    client.return_value.read.assert_called_once_with(self.DOC, self.REV)
                    load.assert_not_called()
                    self.assertEqual(list(out.iterdir()), [])
                    self.assertIn("source binding changed", error.getvalue())

    def test_exact_pinned_receipt_and_independent_read_preserve_model_free_discovery(self):
        import hashlib
        import json
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            out = root / "new-output"
            packet = root / "valid"
            options = self.packet(packet)
            text = "Crime No. 89 of 2020."
            page = {"physical_page": 1, "text": text, "extraction_status": "extracted_unverified",
                    "text_sha256": hashlib.sha256(text.encode()).hexdigest(), "geometry": None}
            def read(doc, rev):
                self.assertEqual((doc, rev), (self.DOC, self.REV))
                # Replace the filename after admission. Only the already pinned
                # in-memory bundle may be used; discovery must not reopen it.
                packet.write_bytes(b"later unrelated bytes")
                return {**self.binding(), "page_count": 1}, [page]
            with patch.object(cli, "EvidenceClient") as client, \
                    patch.object(cli, "run_pass_a") as model_a, patch.object(cli, "run_pass_b") as model_b, \
                    redirect_stdout(io.StringIO()):
                client.return_value.read.side_effect = read
                self.assertEqual(cli.main(self.args(out) + options), 0)
                client.return_value.read.assert_called_once_with(self.DOC, self.REV)
                model_a.assert_not_called()
                model_b.assert_not_called()
            result = json.loads((out / "atomic_discovery.json").read_text())
            self.assertEqual(result["receipt_sha256"], options[-1])
            self.assertEqual(result["pages_admitted"], 1)
            self.assertEqual(result["receipt_rejections"], {})
            self.assertTrue(all(not row["approved"] and not row["eligible_for_consolidation"]
                                for row in result["discovery"]))
            self.assertFalse((out / "knowledge_candidates.json").exists())

    def test_direct_receipt_reader_and_ingest_pins_remain_strict(self):
        from unittest.mock import Mock
        from knowledge_engine.atomic_discovery import read_receipts
        from knowledge_engine.pipeline import ingest_revision
        with TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            receipt_file = root / "valid"
            options = self.packet(receipt_file)
            self.assertEqual(read_receipts(receipt_file, options[-1], self.binding()), [])
            with self.assertRaisesRegex(EvidenceError, "source binding"):
                read_receipts(receipt_file, options[-1], {**self.binding(), "snapshot_sha256": "f" * 64})
            client = Mock()
            for binding in ({**self.binding(), "document_id": "f" * 64},
                            {**self.binding(), "extra": "f" * 64},
                            {**self.binding(), "source_sha256": False}):
                with self.subTest(binding=binding), self.assertRaises(EvidenceError):
                    ingest_revision(client, self.DOC, self.REV, root / "new",
                                    expected_source_binding=binding)
            client.read.assert_not_called()
            self.assertFalse((root / "new").exists())
