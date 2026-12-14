# Public procurement: manual source capture and import

Ordinary browser navigation succeeded without sign-in or solving a challenge:
open the [official home](https://tntenders.gov.in/#/), choose a visible title in
Latest Tenders, then expand all on Tender Details. Example seen in this run:
2026_HWAY_738077_1. The record-specific view uses a client-side
`#/TenderInfoDetails` route; visible sections include basic details, tender fee,
EMD, work item, critical dates, tenders' NIT and work item documents, and inviting
authority. This is one browser-verified record, **not an extracted or scored
byte snapshot**. The same route does not identify a record on its own. A
"save page as" operation on this view may only save the SPA shell, or a
serialized DOM, neither of which is the underlying record response.

## Candidate ingestion

1. Through normal portal navigation open the actual public detail record. Do
   not enter credentials, solve a challenge with automation, or bypass a
   session or permission boundary. If direct details show expired session,
   reject that document. Don't repeat expired direct routes.
2. For a legacy public detail page whose **Document** response is itself
   `text/html` and contains the complete tender details, use the browser's
   network inspection to save the exact individual response body as delivered
   after HTTP content decoding, with no formatting/re-encoding or copying of
   rendered HTML. If the browser only offers text copy or rendered page save,
   label it accordingly and withhold it. Do not share a HAR, cookies,
   request authorization headers, account pages, or download tokens. For the
   current SPA, independently inspect the single public record-bearing
   response, if available. If it is JSON, preserve it privately as a candidate
   for a separately reviewed JSON adapter; never pass it off as HTML. Do not
   call private endpoints or replay sensitive session headers.
3. Record locally alongside the bytes: full exact final source URL,
   byte-preserving capture method, HTTP status, media type including charset,
   capture time with timezone, and the tender ID read from the browser. Keep the
   full URL private if it contains a session or download token. The script reads
   that manifest and prints a redacted digest receipt. A SHA-256 proves file
   identity across replay, not authenticity by itself.
4. Run:
   `python tender_import.py tender.html operator-manifest.json`
   with a manifest such as:
   
   ```json
   {
     "final_url": "https://tntenders.gov.in/nicgep/app?page=FrontEndViewTender",
     "expected_id": "2099_DEMO_700001_1",
     "captured_at": "2026-12-14T07:25:25+05:30",
     "http_status": 200,
     "content_type": "text/html; charset=UTF-8",
     "capture_method": "raw_response_body"
   }
   ```
   
   This is only a fictional manifest example. The candidate must still be
   independently bound to exact table and record scope before the previous
   offline extractor is applied. This preflight has three method-level unit
   tests, including invalid/mismatched scenarios. It does not fetch anything
   or claim that the applicant's metadata is true.
5. Build up to 20 independently obtained records across authorities, using
   different departments/issuers (for example highways, municipal works,
   education/welfare, and a licensing authority), and split by
   tender/revision family without mixing amendments across splits. Freeze
   field, complete-record, qualifier and locator scoring before viewing
   holdout gold. Explicit document-list and corrigendum references are a
   distinct test: never use a corrigendum title as a point-in-time amended EMD,
   or a notice as evidence of a bid, award, signed contract or payment.
