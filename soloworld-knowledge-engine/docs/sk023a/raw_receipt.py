"""Bounded, private capture; raw retention does not grant scoring eligibility."""
import base64, hashlib, json, os, tempfile, time
LIMIT=32768
def capture(fh, path):
    body=fh.read(LIMIT+1)
    bounded=body[:LIMIT]
    if path is not None:
        receipt={'status':fh.status,'body_bytes_retained':len(bounded),
                 'body_complete_within_limit':len(body)<=LIMIT,
                 'body_sha256':hashlib.sha256(bounded).hexdigest(),
                 'body_base64':base64.b64encode(bounded).decode(),
                 'received_at_monotonic':time.monotonic()}
        fd,tmp=tempfile.mkstemp(prefix='.response-',dir=path.parent)
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as out:
                json.dump(receipt,out);out.flush();os.fsync(out.fileno())
            os.link(tmp,path)  # publish the complete receipt; never overwrite
        finally:
            os.unlink(tmp)
    if len(body)>LIMIT: raise ValueError('response exceeds size limit')
    return body
