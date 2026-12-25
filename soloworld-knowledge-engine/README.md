# SoloWorld Knowledge Engine

The Python package implements evidence-grounded provisional knowledge discovery, exact page/offset attribution, collaborative review and experimental durable extraction. It consumes authenticated RAGPipeline evidence rather than reading PDFs, SQL, Qdrant or Neo4j directly. It is not a fact acceptance or graph publication authority.

## Operating modes

| Mode | Interface | Requirements and limits |
|---|---|---|
| Read-only readiness | `knowledge_engine.collaborative_http.main_read_only()` | Explicit `KE_COLLABORATIVE_PORT`; fixed loopback bind, exact GET `/health` only. No model, workspace, poller, OIDC, evidence or private-case credentials needed. This is transport liveness, not workload readiness. |
| CLI evidence | `knowledge-engine documents`, `ingest`, `search`, `discover` | Approved legacy evidence origin and scoped API key. Ingest and discovery do not invoke inference; search is an explicit authorized operation, not an implicit fallback. |
| CLI model extraction | `knowledge-engine smoke`, `run` | Explicit approved model and origin, bounded timeout, exact source revision and private output. No implicit provider/model fallback or model download. |
| Collaborative | `knowledge-engine-collaborative` | Explicit authorized workspace, model, OIDC and evidence profiles; existing feature and experimental gates. Active health is process-only, not authorization/model readiness. |
| Protected private case | Existing guarded experimental path | Withheld until independently verified current case/job authority, canonical eligible source producer, admission and protected runtime are integrated and approved. A shared API key or indexing/query permit is not a replacement. |

The approved project-level launcher owns environment loading and startup. Do not use CLI examples to bypass the application’s current activation restrictions.

## Configuration

Use the protected per-environment deployment profile prepared by the Investigations launcher, not source edits or a copied actual environment. The named prod/local/dev profile selector is launcher-only; see the [explicit profile service contract](docs/local-deployment-config.md#explicit-selected-deployment-profiles-prod-local-dev). Profile names never authorize workloads. Keep test and actual endpoints, trust stores, model/artifact pins, workspace and credentials separate. See [deployment configuration](docs/local-deployment-config.md), the [source audit](docs/DEPLOYMENT_CONFIGURATION_AUDIT.md) and [.env.example](.env.example).

An approved model is selected explicitly using `KE_LOCAL_MODEL` and `KE_LOCAL_MODEL_URL`. Standalone `--model`/`--model-url` override those values only for an expressly authorized invocation. All active HTTPS clients verify certificate and hostname; explicit CA references must agree. OIDC introspection must use the exact configured HTTPS issuer, endpoint and resource/audience, with a distinct human client. Protected private-case CA bytes remain independently pinned. The launcher must exclude ambient provider credentials and TLS key logging. Readiness mode does not need unrelated credentials or CAs.

Never expose passwords, client secrets, access tokens, private keys, source pages or results in Git, command arguments, logs or screenshots. Source manifests and candidate reports can contain private evidence. For standalone CLI output, supply a canonical absolute `--output` path whose
existing ancestors are real directories, not symlinks. Use a new leaf or an
empty owner-private mode-0700 directory and keep files protected. Relative or
aliased paths are no longer accepted. The protected application launcher’s
workspace and existing pipeline custody contract remain unchanged.

## Evidence and results

The legacy evidence client requires an explicitly authorized document and immutable revision. It checks page order and UTF-8 text hashes. Explicit search results are bounded to the initial manifest's physical-page roster and returned only after re-observing the same manifest. Changed or unavailable final manifests and malformed/nonfinite JSON withhold results; the search POST is never retried. This legacy revision fence is not canonical PostgreSQL case authority or a new execution grant. Offsets identify exact page text, not PDF byte offsets or unrelated older versions. Optional geometry is only the PDF page MediaBox and rotation. Empty and partial pages are preserved; they are not evidence that a fact is absent. No parser, revision, model or store is substituted when authorization or integrity fails.

Candidate results are provisional. Literal evidence anchoring is necessary but does not establish admissibility or factual correctness. Display consolidation preserves exact evidence class, attributable actor and document/revision scope, even if quotations have equivalent wording. Equivalent candidates within the same source scope retain the established cross-page coalescence and ordered supporting candidate references. This is display-only: raw occurrence identity, eligibility and benchmark denominators remain unchanged. Markdown and HTML reports identify proposed evidence class and attribution alongside the page quotation; missing attribution is explicitly not specified. The labels are not independent fact verification, and dynamic text is rendered literally rather than interpreted as markup. The JSON candidates retain exact source quotation and offsets. Run reports distinguish attempted, succeeded, empty, failed and no-eligible-anchor pages per pass. Incomplete CLI runs exit 2; unavailable/invalid evidence fails closed. The manifest retains source snapshot and locally committed page JSONL digests. Benchmark scoring must retain raw occurrences, duplicates and withheld rows rather than report only successful candidates.

## Development (source only)

Python 3.11+ is declared in `pyproject.toml`; LangExtract 1.7.2 is pinned. Use the existing approved offline dependency closure and interpreter; dependency installation, downloads and provider operation are not implied by these source checks.

From this package directory, using the existing approved interpreter:

```bash
PYTHONPATH=src python -m unittest discover -s tests -p 'test_collaborative_configuration.py' -v
PYTHONPATH=src python -m unittest discover -s tests -p 'test_introspection_wire.py' -v
PYTHONPATH=src python -m unittest discover -s tests -p 'test_tls_trust.py' -v
```

These are synthetic configuration/authorization controls, not actual Keycloak or model acceptance. The existing GitHub Actions workflow discovers the source-focused tests. Real application acceptance requires the explicitly authorized integrated profile and current source/artifact review. No production deployment, live model execution, graph generation or protected indexing activation is authorized by this documentation.
