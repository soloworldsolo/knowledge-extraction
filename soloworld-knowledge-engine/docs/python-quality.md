# Opt-in Python code quality

Use the existing **development test interpreter**, not the application Python
environment or a new disposable environment. The Mac ARM64/CPython 3.14 wheel
pins are from the official [Ruff 0.17.8 release](https://pypi.org/project/ruff/0.17.8/)
and [coverage.py 7.18.1 release](https://pypi.org/project/coverage/7.18.1/).
Neither is a production dependency. No CI job, default test gate, model,
provider, database or vector-store registration is added. Other platforms
require their own verified release hashes; do not bypass hash checking.

With the existing reviewed test interpreter selected as `PY`, acquire these
tools only when the developer elects to run the local audit:

```sh
# Use an existing, separately chosen developer tooling directory outside the checkout.
# TOOL_DIR is an absolute new/empty site directory, not the runtime site-packages.
"$PY" -m pip install --require-hashes --no-deps --only-binary=:all: --target "$TOOL_DIR" -r requirements-quality-macos-arm64.txt
export PYTHONPATH="$TOOL_DIR"
"$PY" -m ruff --version
"$PY" -m coverage --version
```

Use a new, durable report directory outside the checkout, with no private
inputs. From the package root:

```sh
REPORT="$HOME/Developer/quality-reports/$(basename "$PWD")-$(git rev-parse --short HEAD)-$(date +%Y%m%dT%H%M%S)"
mkdir -p "$(dirname "$REPORT")"
mkdir "$REPORT"
"$PY" -m ruff check --isolated --no-cache --select F401 --output-format json src tests > "$REPORT/ruff-f401.json"
```

Ruff exit 1 means findings, not a broken runtime. Keep the result for review;
exit 2 means tool/configuration failure and provides no scan credit. No
`--fix`, broad ignores or automatic removals. Unused imports are candidates,
not evidence that a module or function is unreachable. In particular,
reexports, dynamic lookup, plugin/route registration, type annotation and
import side effects need explicit review.

Branch coverage is opt-in, measured on named local model-free tests only.
Use the established test profile with its isolated synthetic fixtures; do not
run provider, live DB or integration tests merely to raise coverage. Retain
exact source commit, selected tests, pass/skip/fail counts and both statement and
branch coverage; report unexecuted lanes separately. Do not call coverage of
this selected lane full application coverage. Never use 0% coverage alone
to delete code. See [branch coverage documentation](https://coverage.readthedocs.io/en/7.18.1/branch.html).

## Knowledge Extraction local qualification

From the `soloworld-knowledge-engine` package root, run the same named
synthetic unittest lanes as the installed `swi-ops test ke` profile.
Set the source path to this checkout, not an unrelated installed package.
Stop and retain the failed report if a test fails.

```sh
(
  set -e
  export COVERAGE_FILE="$REPORT/.coverage"
  export PYTHONPATH="$TOOL_DIR:$PWD/src"
  for name in \
    test_evidence_origin_validation.py test_collaborative_read_only.py \
    test_legacy_review_witness.py test_local_provider_configuration.py \
    test_collaborative_configuration.py test_private_case_timeout_binding.py \
    test_private_canonical_evidence.py test_ollama_transport.py test_tls_trust.py \
    test_introspection_wire.py test_cli_output_custody.py test_report_attribution.py \
    test_canonical_benchmark_adapter.py test_benchmark_occurrence_capture.py; do
    "$PY" -B -m coverage run --branch --parallel-mode --source=knowledge_engine \
      -m unittest discover -s tests -p "$name" -v
  done
  "$PY" -m coverage combine --keep "$REPORT"
  "$PY" -m coverage json -o "$REPORT/coverage.json"
  "$PY" -m coverage report
)
```

The KE extraction benchmark and actual protected provider dispatch are
different test lanes and remain outside this coverage profile.

## Initial source-only audit

At main `daefeff4520f11b36f068a29cc93453f583ac934`, Python 3.14 AST
inspection of all 40 tracked `src/**/*.py` modules found one top-level
imported name without a local syntactic load:
`knowledge_engine/collaborative_http.py: COLLABORATIVE_DISCOVERY_TIMEOUT_SECONDS`.
The actual constant remains used in `collaborative.py` and defined and
validated by `discovery_configuration.py`; only the HTTP-module import
is a candidate for review, not deletion of the timeout or its bounds.
No tracked qualified use was found, but external compatibility remains
unverified. This is not a Ruff result or runtime reachability proof, and
no product code was removed. The measured opt-in result is recorded below.


## Measured local baseline (2027-01-01)

The opt-in CPython 3.14.6 / ARM64 run used the pinned tools, isolated
from product dependencies and runtime configuration. Ruff returned exit 1
with 14 F401 findings (1 source, 13 tests). The 14 named synthetic
unittest groups ran 139 tests: 138 passed, one optional machine-auth
dependency test skipped, no failures. Coverage.py reported 40 files,
3,228/6,235 statements (51.77%), 770/2,118 branches (36.36%),
combined 47.86%. These results are for the existing specified local
lane only; actual model behavior and protected integration are excluded.

Aggregate report SHA-256:
- Ruff JSON: `54f8c4382159d207e2df2f785d1d41075ea1d755cda46ee647988eb85151e761`
- Coverage JSON: `e778aa807ddca1b46627dcdffd61d32a80f1f6aef7ca333569d62a2a9f7e13f9`
- Selected-lane log: `9dc2ea1e1a104edb9c8e9cfed67478639643546bd63e5bb1a84b0182a71baf3f`

The actual Ruff finding is the single imported timeout constant in the
HTTP module. Its movement with the versioned timeout source in #46 preserves
historical compatibility. No tracked use was found via the old HTTP path,
but external import compatibility is not proven. Retain the constant and
the existing actual timeout/default checks rather than automatically fixing
this advisory result.
