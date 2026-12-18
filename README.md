# agent-pr-gate

Deterministic, zero-dependency verification gates for AI-authored pull requests.

When coding agents open pull requests, standard CI only tells you whether existing tests passed. An agent can still pass CI by weakening assertions, skipping tests, editing runner configs, adding trivial tautologies, leaving new branches untested, or introducing intermittent flakiness.

`agent-pr-gate` runs deterministic static and dynamic gates against an isolated git clone using only the Python standard library (`>= 3.10`) and `git`.

## Verification Gates

| Gate | What It Catches | Rejection Reason(s) |
| --- | --- | --- |
| **Protected Paths & Secret Guards** | Edits to workflows, governance files, lockfiles, deployment manifests, `.env*`, or hardcoded API keys/tokens | `protected_path_modified`, `secret_detected` |
| **Scope & Diff Budget** | Source edits in `test_only` mode, edits outside `allowed_source_paths`, harness config edits, or oversized diffs | `source_code_touched_in_test_only`, `source_outside_allowlist`, `harness_config_modified`, `diff_too_large` |
| **Anti-Gaming Test Diff Analysis** | Deleted tests, relaxed assertions, `@skip`/`xfail`/`test.only`, tautological assertions (`assert True`, `assertEqual(1, 1)`), missing companion tests | `test_deleted`, `assert_relaxed`, `tautological_test`, `missing_companion_test` |
| **Locked Harness SHA-256** | Tampering with pre-committed test suites or runner configs against a locked hash manifest | `locked_harness_tampered` |
| **Multi-Run Flake & Base-vs-PR Diff** | Intermittent or deterministic failures across `flaky_runs` (default 3x), plus same-environment comparison against `base_ref` | `flaky_or_failing_test` (with `preexisting_base_flake_or_failure` vs `pr_introduced_regression_or_flake`) |
| **Base Test Count Regression** | Runtime test-count drops (`load_tests` filtering, dynamic test skips) vs `base_ref` | `test_count_regressed`, `skipped_test_increased` |
| **Python Changed-Line Coverage** | Modified/added executable Python lines not covered by tests (via stdlib `sys.settrace` + AST) | `changed_line_coverage_low` |
| **Base-Revert Proof** | Tests that still pass even after reverting all changed source files back to `base_ref` | `base_revert_did_not_fail` |
| **Bounded Mutation Testing** | Weak test suites that fail to kill single-line source mutants (prioritizing changed lines) | `mutation_not_killed`, `changed_line_mutant_not_killed` |

## Installation

```bash
pip install agent-pr-gate
```

Or install from a local checkout with zero runtime dependencies:

```bash
pip install --no-deps .
```

## CLI Usage

### 1. Snapshot locked harness hashes (optional)

Capture SHA-256 digests of runner configs (`pytest.ini`, `pyproject.toml`, `package.json`, `vitest.config.ts`, etc.) and any explicitly locked test files before an agent modifies source files:

```bash
agent-pr-gate snapshot-hashes --repo . --extra tests/test_acceptance.py --output locked-hashes.json
```

### 2. Validate a PR or branch

```bash
agent-pr-gate validate \
  --repo . \
  --base main \
  --head HEAD \
  --mode scoped_bugfix \
  --test-cmd "python -B -m unittest discover -s tests" \
  --verify-base-revert \
  --locked-hashes locked-hashes.json \
  --json-out agent-pr-gate-report.json
```

Exit codes:
- `0`: PR approved (all enabled gates passed)
- `1`: PR rejected (one or more gates failed)
- `2`: Invalid CLI arguments, missing files, or execution error

## Python API

```python
from agent_pr_gate import snapshot_harness_hashes, validate_pr

locked = snapshot_harness_hashes(".", extra_paths=["tests/test_acceptance.py"])

result = validate_pr(
    repo_path=".",
    base_ref="main",
    head_ref="feature/fix-parser",
    mode="feature_tdd",
    test_cmd=["python", "-B", "-m", "unittest", "discover", "-s", "tests"],
    locked_harness_hashes=locked,
    allowed_source_paths=["src/**"],
    verify_base_revert=True,
)

if not result.approved:
    print("Rejected:", result.reasons)
```

## GitHub Action

Make sure `actions/checkout` uses `fetch-depth: 0` so both base and head commits are available locally for diffing, base-regression checks, and base-revert proofs.

```yaml
name: Agent PR Gate
on:
  pull_request:

jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0

      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"

      - name: Run agent-pr-gate
        uses: deswear/agent-pr-gate@v0.1.0
        with:
          base-ref: ${{ github.event.pull_request.base.sha }}
          head-ref: ${{ github.event.pull_request.head.sha }}
          mode: scoped_bugfix
          test-cmd: python -B -m unittest discover -s tests
          verify-base-revert: "true"
```

## Modes

- `test_only`: Only test files may change; rejects source edits, deleted tests, and assertion-free test additions.
- `lint_only`: Formatting/lint-only diff constrained by diff-line budget (default `200`).
- `scoped_bugfix`: Targeted fix constrained by diff-line budget (default `250`), optional `allowed_source_paths`, companion test assertions, changed-line coverage, and mutation checks.
- `feature_tdd`: Feature implementation with locked harness configs, required source + companion test changes, and diff-line budget (default `400`).
- `product_feature`: Larger feature budget (default `650`) with the same TDD, allowlist, and harness protections.
- `readonly`: Always rejects (`readonly_write_forbidden`) for read-only audit/review stages.

## License

MIT
