# Contributing to mcpforge

Thank you for helping improve `mcpforge`. Maintainer: **Jian Hong (Gerald) Oo**.

## Development Setup

```bash
git clone https://github.com/jian-hong/mcpforge.git
cd mcpforge
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Quality Gates (required before opening a PR)

```bash
ruff check src tests scripts benchmarks
ruff format --check src tests scripts benchmarks
mypy src/mcpforge
pyright src/mcpforge
pytest -v
bash scripts/smoke_readme_quickstart.sh
python -m build
```

CI enforces **>= 80% coverage** on `src/mcpforge` (examples package omitted from the coverage denominator; example behavior is still tested).

## Benchmarks and README Metrics

If you change performance-sensitive code paths, refresh committed benchmarks:

```bash
python benchmarks/run_microbench.py \
  --runner-note "ubuntu-latest GitHub Actions runner" \
  --output benchmarks/results/microbench.json
python benchmarks/render_chart.py
```

Do not hand-edit README performance or coverage numbers. `tests/test_docs_hygiene.py` asserts README values match `benchmarks/results/microbench.json`.

## Guidelines

1. Keep changes focused and tested (`ForgeTestHarness`, `InspectorSession`, golden transcripts).
2. No secrets, API keys, or customer data in commits.
3. Use plain ASCII punctuation in docs (no em dashes).
4. Match existing style (`ruff`, type hints, pydantic models).
5. Update `CHANGELOG.md` for user-visible changes.

## Good First Issues

Look for [`good first issue`](https://github.com/jian-hong/mcpforge/labels/good%20first%20issue) and [`help wanted`](https://github.com/jian-hong/mcpforge/labels/help%20wanted) on the issue tracker.