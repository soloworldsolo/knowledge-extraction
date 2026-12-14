"""Read-only preflight for operator-supplied *raw* public tender-detail HTML.

No requests, no authentication, no credential/cookie import. A successful
receipt is a candidate; independent source and per-section review still needed.
"""
import argparse, hashlib, json, re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit,parse_qs

TENDER_ID=re.compile(r"[0-9]{4}_[A-Z0-9]+_[0-9]+_[0-9]+\Z")
LEGACY={"FrontEndViewTender","FrontEndTenderDetails"}
LIMIT=4_000_000

class Inspect(HTMLParser):
    def __init__(self,text):
        super().__init__(convert_charrefs=True)
        self.inert=[];self.tokens=[];self.feed(text);self.close()
    def handle_starttag(self,tag,attrs):
        if tag in {"script","style","template"}:self.inert.append(tag)
    def handle_endtag(self,tag):
        if self.inert and self.inert[-1]==tag:self.inert.pop()
    def handle_data(self,data):
        if not self.inert and (word:=" ".join(data.split())):self.tokens.append(word)

def validate(data,final_url,expected_id,captured_at,*,http_status,content_type,capture_method):
    if http_status!=200 or content_type.split(";",1)[0].strip().lower()!="text/html":
        raise ValueError("not a successful HTML response")
    if capture_method!="raw_response_body":
        raise ValueError("rendered DOM, previews and screenshots are not response bytes")
    t=datetime.fromisoformat(captured_at)
    if t.tzinfo is None:raise ValueError("capture time needs a timezone")
    u=urlsplit(final_url)
    if u.scheme!="https" or u.netloc not in {"tntenders.gov.in","www.tntenders.gov.in"}:
        raise ValueError("wrong or unsupported source authority")
    q=parse_qs(u.query)
    if u.path!="/nicgep/app" or len(q.get("page",[]))!=1 or q["page"][0] not in LEGACY:
        raise ValueError("not a supported authoritative legacy detail response; SPA fragment is not a response")
    if not TENDER_ID.fullmatch(expected_id):raise ValueError("invalid expected ID")
    if not data or len(data)>LIMIT:raise ValueError("empty/size-limited")
    html=data.decode("utf-8-sig")
    if not re.search(r"</html\s*>\s*\Z",html,re.I):raise ValueError("incomplete HTML")
    tokens=Inspect(html).tokens
    visible=" ".join(tokens).casefold()
    if any(x in visible for x in ("session in the client area has expired","session expired",
                                  "access denied","invalid session","service unavailable")):
        raise ValueError("portal error, not evidence")
    ids=[tokens[i+1] for i,key in enumerate(tokens[:-1]) if key.rstrip(": ").casefold()=="tender id"]
    if ids!=[expected_id]:raise ValueError("missing, conflicting, or wrong explicit Tender ID")
    if not all(any(x.rstrip(": ").casefold() in choices for x in tokens) for choices in (
        {"tender reference number"},{"work item details","work description"},{"critical dates","published date"})):
        raise ValueError("missing detail section anchors")
    return {"status":"candidate_needs_independent_section_attestation",
            "public_origin":u.scheme+"://"+u.netloc,
            "endpoint":u.path,"tender_identity":expected_id,
            "captured_at_utc":t.astimezone(timezone.utc).isoformat(),
            "sha256":hashlib.sha256(data).hexdigest(),"byte_length":len(data),
            "capture_method":capture_method,"http_status":http_status,
            "content_type":content_type,"canonical_pdf_offsets":None,"approved":False,
            "full_final_url_requires_private_manifest":True}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("body",type=Path);p.add_argument("operator_manifest",type=Path)
    a=p.parse_args()
    with a.body.open("rb") as f:data=f.read(LIMIT+1)
    args=json.loads(a.operator_manifest.read_text(encoding="utf-8"))
    print(json.dumps(validate(data,**args),indent=2))
if __name__=="__main__":main()
