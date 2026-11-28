# SoloWorld Knowledge Engine Report

- Document: `rajkumar.pdf`
- SHA-256: `601defbb8b389fafde01b02a375ea2d23f55940cd0a32b9b61a61fde1148c595`
- Pages: 1 / 22
- Raw candidates: 0
- Consolidated candidates: 0
- Unique entities: 0
- Exact evidence grounding: 0.0%

## Findings

No verified candidates were discovered.

## Safeguards

- All findings remain provisional.
- Allegations are not presented as established facts.
- Exact grounding does not establish truth.
- Uncertain entity identity is not resolved automatically.

## Measured experiment status

The proof-of-concept was not marked successful. The preferred `qwen3.5:latest`
model was incompatible with the available 7.8 GiB memory environment and its
llama-server process was terminated. A `qwen3.5:0.8b` fallback remained fully
local and passed direct Ollama and minimal LangExtract tests.

Page-one LangExtract smoke attempts using the 1120-character page timed out at
300 and 600 seconds. A 600-character LangExtract buffer completed in 249.6
seconds but two chunks were omitted because Ollama returned malformed JSON.
The page-one smoke therefore produced zero candidates, 0% exact grounding,
and did not support a complete 22-page run.
