"""Local metadata receipts: no provider payloads, credentials, or automatic replay."""
from contextlib import contextmanager
import json
import os


@contextmanager
def new_journal(path):
    """Use only a caller-chosen private directory; refuse overwrite and symlinks."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f:
        def sink(receipt):
            f.write(json.dumps(receipt,separators=(",", ":"),sort_keys=True,allow_nan=False)+"\n")
            f.flush()
            os.fsync(f.fileno())
        yield sink


def local_coverage(path):
    """Classify a single-page local receipt. Not a signature or a recovery cursor."""
    try:
        with path.open(encoding="utf-8") as f:
            lines=[]
            for line in f:
                if not line.endswith("\n"):
                    return "incomplete_receipt"
                lines.append(json.loads(line))
        if not lines or lines[0]["event"]!="page_planned" or lines[-1]["event"]!="page_finished":
            return "incomplete_receipt"
        if sum(x["event"]=="page_finished" for x in lines)!=1:
            return "incomplete_receipt"
        head,last=lines[0],lines[-1]
        scopes={(x["scope_sha256"],x["run_id"]) for x in lines}
        starts=[x["request_id"] for x in lines if x["event"]=="request_started"]
        ends=[x["request_id"] for x in lines if x["event"]=="attempt_finished"]
        planned=[x["chunk_id"] for x in lines if x["event"]=="chunk_planned"]
        finished=[x["chunk_id"] for x in lines if x["event"]=="chunk_finished"]
        failed=sum(x["status"]=="incomplete" for x in lines if x["event"]=="chunk_finished")
        if (len(scopes)!=1 or starts!=ends or len(starts)!=len(set(starts))
                or planned!=finished or len(planned)!=len(set(planned))
                or len(planned)!=head["planned_chunks"] or len(planned)!=last["total_chunks"]
                or failed!=last["failed_chunks"]):
            return "incomplete_receipt"
        derived="incomplete" if failed else "empty_page" if not planned else "complete"
        return derived if last["status"]==derived else "incomplete_receipt"
    except (OSError,ValueError,TypeError,KeyError,RecursionError,AttributeError):
        return "incomplete_receipt"
