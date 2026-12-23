# KE #7: offline grounded-extraction benchmark
The evaluator never invokes KE, a model, a database, or a network service.
Keep the frozen reference, PDF, text, private revision map and model result out of Git.
Use SHA-256 from independently retained receipts, not sums of unverified inputs.

Run python3 tools/score_grounded_extraction.py with the paired options
--reference/--reference-sha256, --pdf/--pdf-sha256, --page-text/--page-text-sha256.
Supply the exact form-feed-separated layout representation. Without --result, the tool
verifies reference page hashes and all quoted witnesses and reports NOT_RUN, no quality score.

For each independently authorized run supply --revisions/--revisions-sha256 and
--result/--result-sha256. The revision JSON maps each 1-based physical page string to
{id,text_sha256}. The result keys are document_sha256, arm (semantic-only,
deterministic-only, or combined), measurements (wall_seconds and peak_rss_bytes),
claims and abstentions (frozen claim IDs only). Each claim carries claim, attribution,
page, revision_id and evidence with start_utf8, end_utf8 and quote_sha256. An adapter
must preserve original claim wording and trusted revision/attribution; do not pass
rewritten gold strings as model output. The measured values must come from the
authorized runtime's receipt. This tool does not attest receipt provenance.

Matching is one-to-one with exact attribution, exact physical page, source bytes,
revision and at least one exact reference witness. Scores separately show strict
and whitespace-equivalent literal wording, plus missing, unmatched, competing
duplicates, invalid evidence and explicit abstentions. Unmatched wording is not
independent proof of hallucination; no semantic equivalence is inferred. The
current reference does not provide structured relation/category labels. Retrieval
questions are inventoried, not run or scored here. A gold diagnostic offset is
not an application revision identifier or eligibility decision. Canonical
admission, independent semantic adjudication and genuine resource measurement
remain separate controls. No prediction is counted as successful when no model ran.
