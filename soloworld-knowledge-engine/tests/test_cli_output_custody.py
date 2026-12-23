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
