# Explicit local Knowledge Extraction configuration

Companion to [Investigations #64](https://github.com/soloworldsolo/investigations/issues/64). Load scoped values from a local gitignored profile with mode 0600. The supplied `.env.example` contains no secrets and is not a runnable deployment profile. Keep existing protected credentials out of committed files, command-line arguments, browser and logs.

The standalone `run` and `smoke` commands now take the same `KE_LOCAL_MODEL` and `KE_LOCAL_MODEL_URL` settings as the collaborative launcher. Explicit `--model` and `--model-url` still override environment values. The model tag must be deliberately selected (for example the already installed Gemma tag); no fallback or download is triggered. Invalid or missing inference configuration fails before evidence access. Model-free commands do not require these settings.

The collaborative HTTP host is intentionally fixed to loopback for safety. Its port, workspace, evidence URL and OIDC values already come from the local profile. The collaborative model endpoint remains explicitly loopback-only under existing guard rules. Production data, network exposure, TLS, role custody and feature defaults do not change. Existing approved storage and workspace paths should be reused.
