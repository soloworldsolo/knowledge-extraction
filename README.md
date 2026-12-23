# SoloWorld Knowledge Extraction

Evidence-grounded knowledge discovery for the SoloWorld Investigations application. Knowledge Extraction consumes revision-bound source evidence, produces provisional candidates and relationships, and preserves provenance for authorized human review. It does not treat extraction output as an accepted fact.

## Repository guide

- [Knowledge Engine package](soloworld-knowledge-engine/README.md): interfaces, operating modes and development checks.
- [Central deployment configuration](soloworld-knowledge-engine/docs/local-deployment-config.md): environment contract, protected secret references and readiness restrictions.
- [Sanitized environment template](soloworld-knowledge-engine/.env.example): configuration names only; not a runnable production profile.
- [Source configuration audit](soloworld-knowledge-engine/docs/DEPLOYMENT_CONFIGURATION_AUDIT.md): retained limits, identity boundaries and source review evidence.

## Integration and acceptance

The Investigations application is the human-facing authorization boundary. RAGPipeline supplies scoped immutable source evidence; Knowledge Extraction must independently verify the authorized source, publication, revision and evidence eligibility. Neither successful sign-in nor a valid source digest grants extraction permission.

The protected native indexing path, Qdrant persistence and application-level accepted knowledge are separate responsibilities. This package does not directly open PostgreSQL, Qdrant or Neo4j connections. Private-case authorization and genuine end-to-end workload acceptance are tracked in [Investigations #64](https://github.com/soloworldsolo/investigations/issues/64) and [#76](https://github.com/soloworldsolo/investigations/issues/76); benchmark work in [Knowledge Extraction #7](https://github.com/soloworldsolo/knowledge-extraction/issues/7). Source tests alone do not establish deployment, inference, extraction accuracy or permission to run workloads.
