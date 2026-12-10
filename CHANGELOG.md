# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-10

### Added

- `mcpforge new` project scaffolder with tools, resources, prompts, tests, VS Code launch config, and Cursor MCP stub.
- `mcpforge inspect` local JSON-RPC inspector (in-memory and stdio transports).
- `mcpforge check` schema validation for tools, resources, and prompts.
- `mcpforge demo-db` toy SQLite dataset generator.
- `ForgeTestHarness` for offline MCP server unit tests.
- Golden JSON-RPC transcript save/assert flags on `mcpforge inspect` (`--golden-save` / `--golden-assert`).
- VS Code and Cursor client stubs in generated projects.
- Committed offline microbenchmarks and matplotlib latency chart for README metrics.
- Example servers: read-only filesystem, SQLite query, HTTP fetch with SSRF guards.
- Offline microbenchmarks (`benchmarks/run_microbench.py`) and committed results snapshot.
- GitHub Actions CI: Ruff lint/format, Mypy, Pyright, pytest coverage gate (>= 80%), package build, README quickstart smoke test.

### Notes

- Pins `mcp==2.3.0` (MCPServer API in MCP Python SDK 2.x).