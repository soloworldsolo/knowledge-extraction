"""Independent synthetic anchor A/B, without loading models or private inputs."""
import hashlib,json,time,statistics,tracemalloc
from knowledge_engine.pipeline import exact_match
from knowledge_engine.anchor_recovery import recover_anchor

def candidate(page, model, *, updates=None):
    return dict({
        "document_id":page["document_id"],"revision_id":page["revision_id"],
        "page_number":page["physical_page"],"text_sha256":page["text_sha256"],
        "page_extraction_status":page["extraction_status"],"pass":"A",
        "anchor_status":"unresolved_text","validation_status":"quarantined",
        "char_start":None,"char_end":None,"exact_quote":model,"extracted_statement":model,
        "candidate_id":"cand-0123456789abcdef",
    },**(updates or {}))

LABELS=[
 ("english_exact", "Archive: Blue receipt no. C/17 exists.", "Blue receipt no. C/17 exists.", "Blue receipt no. C/17 exists.", {}),
 ("tamil_exact", "குறிப்பு: காவிரி அறிக்கை இன்று கிடைத்தது.", "காவிரி அறிக்கை இன்று கிடைத்தது.", "காவிரி அறிக்கை இன்று கிடைத்தது.", {}),
 ("single_wrap", "Opening. Ledger\nBalance: USD 9.00. Closing.", "Ledger Balance: USD 9.00.", "Ledger\nBalance: USD 9.00.", {}),
 ("space_clusters", "Report received: District\u00a0\u00a0Office approved the entry.", "District Office approved the entry.", "District\u00a0\u00a0Office approved the entry.", {}),
 ("mixed_script", "தொடக்கம். மொத்தம்\tEUR 0.010 approved. முடிவு.", "மொத்தம் EUR 0.010 approved.", "மொத்தம்\tEUR 0.010 approved.", {}),
 ("wrapped_tamil", "குறிப்பு. முதல்\nபக்கம் கிடைத்தது. முடிவு.", "முதல் பக்கம் கிடைத்தது.", "முதல்\nபக்கம் கிடைத்தது.", {}),
 ("crlf_wrap", "Preface. Hearing\r\nscheduled for Monday. End.", "Hearing scheduled for Monday.", "Hearing\r\nscheduled for Monday.", {}),
 ("duplicate_fold", "Schedule\naccepted today. Schedule\taccepted today.", "Schedule accepted today.", None, {}),
 ("duplicate_exact", "Entry A9. Entry A9.", "Entry A9.", None, {}),
 ("different_char", "Receipt\nNo. A-8", "Receipt No. A-9", None, {}),
 ("different_punctuation", "Tender\nA–7 published", "Tender A-7 published", None, {}),
 ("different_capitalization", "tender\nN-3 posted", "Tender N-3 posted", None, {}),
 ("paragraph_gap", "Signed record\n \nNext review", "Signed record Next review", None, {}),
 ("crlf_paragraph_gap", "Signed record\r\n \r\nNext review", "Signed record Next review", None, {}),
 ("record_break", "Record A: Ledger verified\nRecord B: Later entry", "Ledger verified Record B: Later entry", None, {}),
 ("off_quote_subject", "Edda filed a paper. Council\nconfirmed the schedule.", "Council confirmed the schedule.", None, {"subject":"Edda"}),
 ("inside_word", "Reference: PreBudget\nfinalizedBill was void.", "Budget finalized", None, {}),
 ("inside_number", "Reference: amount\n420 due.", "amount 42", None, {}),
 ("wrong_page", "Case\nclosed.", "Case closed.", None, {"page_number":2}),
 ("wrong_revision", "Case\nclosed.", "Case closed.", None, {"revision_id":"c"*64}),
 ("wrong_document", "Case\nclosed.", "Case closed.", None, {"document_id":"d"*64}),
 ("wrong_digest", "Case\nclosed.", "Case closed.", None, {"text_sha256":"0"*64}),
 ("wrong_pass", "Case\nclosed.", "Case closed.", None, {"pass":"B"}),
 ("wrong_page_status", "Case\nclosed.", "Case closed.", None, {"page_extraction_status":"extracted_unverified"}),
 ("stale_offset", "Case\nclosed.", "Case closed.", None, {"char_start":0,"char_end":12}),
]

def cases():
    rows=[]
    for name,text,model,witness,overrides in LABELS:
        page=dict(document_id="a"*64,revision_id="b"*64,physical_page=1,page_number=1,text=text,
                  extraction_status="partial",text_sha256=hashlib.sha256(text.encode()).hexdigest())
        rows.append((name,page,candidate(page,model,updates=overrides),witness))
    return rows

def run(rows, flag):
    return [(exact_match(p["text"],c["exact_quote"]),recover_anchor(p,c) if flag else None)
            for name,p,c,witness in rows]

def summary(rows,result):
    metrics=dict(expected=sum(x[3] is not None for x in rows),predicted=0,correct=0,exact=0,
                 recovered=0,wrong_offsets=0,wrong_bindings=0,withheld=0)
    mismatches=[]
    for (name,page,c,witness),(exact,new) in zip(rows,result,strict=True):
        if new:
            anchor=(new["canonical_quote_start"],new["canonical_quote_end"])
            ground=page["text"][anchor[0]:anchor[1]]
            metrics["recovered"]+=1
            if not all(new[k]==page[k] for k in ("document_id","revision_id","physical_page","text_sha256")):
                metrics["wrong_bindings"]+=1
            if (new["canonical_quote"]!=ground or new["model_quote"]!=c["exact_quote"] or
                    not (0 <= anchor[0] < anchor[1] <= len(page["text"]))):
                metrics["wrong_offsets"]+=1
        elif exact:
            anchor=exact; metrics["exact"]+=1
        else:
            anchor=None
        if anchor:
            metrics["predicted"]+=1
            expected=(page["text"].index(witness),page["text"].index(witness)+len(witness)) if witness else None
            if anchor==expected:
                metrics["correct"]+=1
            else:
                mismatches.append(name)
        elif witness is None:
            metrics["withheld"]+=1
        else:
            mismatches.append(name)
    precision=metrics["correct"]/metrics["predicted"]
    recall=metrics["correct"]/metrics["expected"]
    metrics.update(precision=precision,recall=recall,mismatches=mismatches)
    return metrics

if __name__=="__main__":
    rows=cases()
    res={}
    for label,enabled in (("exact_only",False),("recovery",True)):
        for _ in range(20):run(rows,enabled)
        times=[]
        for _ in range(7):
            start=time.perf_counter_ns()
            for _ in range(500): run(rows,enabled)
            times.append((time.perf_counter_ns()-start)/500/1e6)
        tracemalloc.start()
        outs=run(rows,enabled)
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        res[label]=dict(summary(rows,outs),median_panel_ms=round(statistics.median(times),4),
                        panel_peak_traced_python_bytes=peak)
    print(json.dumps(res,indent=2))
