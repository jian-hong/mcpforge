# Contributing to mcpforge

Thank you for your interest in improving `mcpforge`!

## Development Setup

Clone the repository and install editable development dependencies in Python 3.11+:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[dev]"
```

## Running Quality Checks

Before opening a pull request, run both the linter and test suite locally:

```bash
ruff check src tests scripts
pytest -v
```

All tests must pass offline without external network access, paid hardware, or API keys.

## Guidelines

1. **Keep dependencies minimal**: stick to the pinned `mcp` SDK, `pydantic`, `httpx`, and the Python standard library unless there is a compelling reason otherwise.
2. **Security by default**: example servers and helpers must enforce explicit boundaries (sandboxed paths, read-only SQLite authorizers, SSRF host checks, bounded output sizes). Never commit secrets, tokens, or private data.
3. **Test new behavior**: include unit tests using `ForgeTestHarness` and, for transport/CLI changes, integration tests using `InspectorSession`.
4. **Plain ASCII punctuation in docs**: use standard hyphens (`-` or `--`) instead of em dashes in Markdown files (`tests/test_docs_hygiene.py` enforces this check in CI).
5. **Focused commits**: make clear, logical commits describing why the change exists.
