"""Explicit, in-memory benchmark-only raw occurrence capture.

No file writes, environment activation, source admission or model authorization.
An independent measured runner must attest completion and current job authority
before using these bytes. Ordinary Pass A/B calls never construct this sink.
"""
import json

from knowledge_engine.canonical_benchmark_adapter import _MAX_INPUT, _MAX_CANDIDATES
from knowledge_engine.private_canonical_evidence import VerifiedCanonicalProjection


class BenchmarkOccurrenceCapture:
    """Bound constructed candidate occurrences across all explicit Pass A/B pages."""
    def __init__(self, projection):
        if type(projection) is not VerifiedCanonicalProjection:
            raise ValueError("Benchmark occurrence capture withheld")
        self._projection = projection
        self._phase = "READY_A"
        self._completed = 0
        self._count = 0
        self._rows = []
        self._bytes = 2  # JSON array brackets.
        self._completeness = False

    @classmethod
    def prepare_canonical_read(cls, observation):
        """Build native page rows and one raw capture for an offline fixture.

        The V2 read descriptor explicitly denies delegated execution. Keep
        that status: this is only the benchmark preparation seam, not a
        model invocation, admission, persistent Workspace or release path.
        Future real dispatch still requires independently current delegated
        job/config/packet authority. Never synthesize a legacy revision hash.
        """
        from knowledge_engine.canonical_case_read import CanonicalReadCompatibility, EXECUTION_DENIED

        if (type(observation) is not CanonicalReadCompatibility
                or observation.execution != EXECUTION_DENIED
                or type(observation.projection) is not VerifiedCanonicalProjection):
            raise ValueError("Benchmark canonical preparation withheld")
        return cls._prepare_projection(observation.projection)

    @classmethod
    def prepare_canonical_job_packet(cls, observation):
        """Reuse the exact native preparation seam, never dispatch or persist."""
        from knowledge_engine.canonical_job_packet import CanonicalJobPacket, EXECUTION_UNQUALIFIED

        if (type(observation) is not CanonicalJobPacket
                or observation.execution != EXECUTION_UNQUALIFIED
                or type(observation.projection) is not VerifiedCanonicalProjection):
            raise ValueError("Benchmark canonical preparation withheld")
        return cls._prepare_projection(observation.projection,
                                       expected_publication=observation.binding["publication"])

    @classmethod
    def _prepare_projection(cls, source, *, expected_publication=None):
        from knowledge_engine.private_canonical_evidence import CanonicalPrivatePage, verify_projection
        if (type(source.pages) is not tuple or not 1 <= len(source.pages) <= 32
                or any(type(page) is not CanonicalPrivatePage for page in source.pages)
                or type(source.point_count) is not int or not 1 <= source.point_count <= 487):
            raise ValueError("Benchmark canonical preparation withheld")
        # Recheck internally constructed typed values as integrity only, not
        # independent publication observations or proof of current authority.
        publication = {"caseId": source.case_id, "documentId": source.document_id,
                       "indexJobId": source.index_job_id, "sourceSha256": source.source_sha256,
                       "nativePacketSha256": source.native_packet_sha256,
                       "snapshotSha256": source.snapshot_sha256, "routeGeneration": source.route_generation,
                       "pointCount": source.point_count, "pointSetSha256": source.point_set_sha256,
                       "selectionSha256": source.selection_sha256, "receiptSha256": source.receipt_sha256}
        if expected_publication is not None and publication != expected_publication:
            raise ValueError("Benchmark canonical preparation withheld")
        packet = {k: publication[k] for k in ("caseId", "documentId", "indexJobId", "sourceSha256",
                  "nativePacketSha256", "snapshotSha256")}
        packet["pages"] = [{"physicalPage": p.physical_page, "revisionId": p.revision_id,
                            "text": p.text, "textSha256": p.text_sha256} for p in source.pages]
        checked = verify_projection(packet, publication_before=publication, publication_after=publication)
        # Stock pipeline input convention: extracted_unverified describes
        # nonempty text, not fact validity or admission. Raw per-page UUID is
        # retained verbatim; no shared document-level revision key is made.
        pages = [{"document_id": checked.document_id, "revision_id": p.revision_id,
                  "physical_page": p.physical_page, "page_number": p.physical_page,
                  "text": p.text, "text_sha256": p.text_sha256,
                  "char_length": len(p.text), "extraction_status": "extracted_unverified"}
                 for p in checked.pages]
        return cls(checked), pages

    @property
    def observed_count(self):
        """Content-free diagnostic count, including duplicates before filtering."""
        return self._count

    def withhold(self):
        self._phase = "WITHHELD"
        self._rows.clear()
        self._bytes = 2

    def _need(self, ok):
        if not ok:
            self.withhold()
            raise ValueError("Benchmark occurrence capture withheld")

    def begin(self, stage, pages, *, smoke=False, completeness=False):
        self._need(stage in ("A", "B") and self._phase == "READY_" + stage
                   and smoke is False and type(completeness) is bool
                   and type(pages) is list and len(pages) == len(self._projection.pages))
        for page, expected in zip(pages, self._projection.pages, strict=True):
            self._need(type(page) is dict and page.get("document_id") == self._projection.document_id
                       and page.get("revision_id") == expected.revision_id
                       and type(page.get("page_number")) is int and page["page_number"] == expected.physical_page
                       and type(page.get("physical_page")) is int and page["physical_page"] == expected.physical_page
                       and page.get("text_sha256") == expected.text_sha256 and page.get("text") == expected.text
                       and page.get("extraction_status") == "extracted_unverified")
        if stage == "A":
            self._completeness = completeness
        self._completed = 0
        self._phase = stage

    def record(self, candidate):
        self._need(self._phase in ("A", "B") and type(candidate) is dict
                   and self._completed < len(self._projection.pages))
        self._count += 1
        page = self._projection.pages[self._completed]
        self._need(candidate.get("pass") == self._phase
                   and candidate.get("document_id") == self._projection.document_id
                   and candidate.get("revision_id") == page.revision_id
                   and candidate.get("text_sha256") == page.text_sha256
                   and type(candidate.get("page_number")) is int
                   and candidate["page_number"] == page.physical_page
                   and self._count <= _MAX_CANDIDATES)
        try:
            raw = json.dumps(candidate, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, TypeError, UnicodeError, RecursionError):
            self.withhold()
            raise ValueError("Benchmark occurrence capture withheld") from None
        # Serialize immediately: subsequent completeness/dedup mutation cannot
        # change the raw occurrence or its ordinal.
        size = self._bytes + (1 if self._rows else 0) + len(raw)
        self._need(size <= _MAX_INPUT)
        self._rows.append(raw)
        self._bytes = size

    def before_b_attempt(self):
        # The incumbent completeness option cannot attest attempted Pass B
        # completeness. No additional provider call in that benchmark mode.
        self._need(self._phase == "B" and not self._completeness)

    def page_complete(self, stage, physical_page):
        self._need(stage in ("A", "B") and self._phase == stage and type(physical_page) is int
                   and physical_page == self._completed + 1
                   and self._completed < len(self._projection.pages))
        self._completed += 1

    def finish(self, stage):
        self._need(stage in ("A", "B") and self._phase == stage
                   and self._completed == len(self._projection.pages))
        self._phase = "READY_B" if stage == "A" else "DONE"

    def artifact(self):
        """No automatic measured-run receipt, authority claim, or disk output."""
        self._need(self._phase == "DONE" and len(self._rows) == self._count)
        return b"[" + b",".join(self._rows) + b"]"
