# mcpforge

[![CI](https://github.com/jian-hong/mcpforge/actions/workflows/ci.yml/badge.svg)](https://github.com/jian-hong/mcpforge/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)

A toolkit to scaffold, test, and ship Model Context Protocol (MCP) servers in Python.

![mcpforge demo: scaffold a server and inspect a tool over JSON-RPC](assets/demo.gif)

**Maintainer:** Jian Hong (Gerald) Oo

## Why

Building MCP servers in Python is easy to start and hard to harden: tool schemas drift, JSON-RPC regressions slip in, and most teams only catch breakage after wiring a desktop client. `mcpforge` gives you a repeatable scaffold, offline unit-test harness, local JSON-RPC inspector, and golden transcript fixtures so you can ship stdio servers with confidence before touching Claude Desktop or Cursor.

## 60-second quickstart

Copy-paste this block exactly (also exercised by CI via `scripts/smoke_readme_quickstart.sh`):

```bash
git clone https://github.com/jian-hong/mcpforge.git
cd mcpforge
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
mcpforge new quick-srv -o /tmp
mcpforge check /tmp/quick-srv/src/quick_srv/server.py
mcpforge inspect /tmp/quick-srv/src/quick_srv/server.py \
  --call ping \
  --args '{"message":"ok"}' \
  --no-trace
```

## Features

- **`mcpforge new`**: Cookiecutter-style MCP server projects with tools, resources, prompts, tests, `.vscode/launch.json`, and `.cursor/mcp.json` stubs.
- **`mcpforge inspect`**: List or call tools/resources/prompts and print directional JSON-RPC 2.0 frames (`-->` / `<--`), including stdio child processes via `--stdio`.
- **`ForgeTestHarness`**: Call tools and validate Pydantic argument schemas without a full MCP client.
- **Golden transcripts**: Save and assert JSON-RPC wire snapshots with `--golden-save` / `--golden-assert` (offline regression tests).
- **Reference servers**: Read-only filesystem, SQLite query (toy DB + authorizer), and HTTP fetch (SSRF guards) under `mcpforge.examples`.
- **Pinned SDK**: `mcp==2.3.0` for reproducible local and CI behavior.

## Architecture

```mermaid
flowchart LR
  subgraph Dev["Developer workflow"]
    CLI["mcpforge CLI"]
    Harness["ForgeTestHarness"]
    Golden["Golden transcripts"]
  end
  subgraph Server["Your MCP server"]
    Tools["@mcp.tool handlers"]
    Resources["@mcp.resource handlers"]
    Prompts["@mcp.prompt templates"]
    MCPServer["MCPServer (mcp 2.3)"]
    Tools --> MCPServer
    Resources --> MCPServer
    Prompts --> MCPServer
  end
  subgraph Transport["Transports"]
    Stdio["stdio subprocess"]
    Memory["in-memory JSON-RPC"]
  end
  CLI -->|"scaffold / check"| Server
  CLI -->|"inspect"| Memory
  CLI -->|"inspect --stdio"| Stdio
  Stdio --> MCPServer
  Memory --> MCPServer
  Harness -->|"direct calls"| MCPServer
  Golden -->|"compare frames"| CLI
```

## Benchmarks and project metrics

Measured offline on **2026-12-10** with:

```bash
python benchmarks/run_microbench.py \
  --runner-note "ubuntu-latest GitHub Actions runner" \
  --output benchmarks/results/microbench.json
python benchmarks/render_chart.py
```

| Metric | Value | Source field |
| --- | ---: | --- |
| Scaffold project (median) | **0.388 ms** | `metrics.scaffold_median_ms` |
| Harness tool call (median) | **0.339 ms** | `metrics.harness_tool_call_median_ms` |
| Inspector round-trip (median) | **2.406 ms** | `metrics.inspect_roundtrip_median_ms` |
| Pytest test count | **67** | `metrics.pytest_test_count` |
| Line coverage (`src/mcpforge`, examples omitted) | **87.46%** | `metrics.coverage_percent` |

Raw JSON: [`benchmarks/results/microbench.json`](benchmarks/results/microbench.json)  
Chart rendered from that file: [`docs/images/microbench_latency.png`](docs/images/microbench_latency.png)

![Offline microbenchmark medians](docs/images/microbench_latency.png)

## Comparison (honest)

| Approach | Scaffold | Offline tool tests | JSON-RPC wire trace | Golden transcript regression | Security-heavy examples |
| --- | --- | --- | --- | --- | --- |
| **mcpforge** | yes (`mcpforge new`) | yes (`ForgeTestHarness`) | yes (`mcpforge inspect`) | yes (`--golden-*`) | yes (RO filesystem / SQLite / HTTP) |
| **Official `mcp` Python SDK only** | no (manual layout) | partial (in-process calls) | via external clients | no | bring your own |
| **`mcp` CLI / desktop clients** | no | no | yes (client-side) | no | N/A |
| **Ad-hoc pytest + subprocess** | custom | yes (if you build it) | manual | manual | custom |

`mcpforge` is not a hosted registry or deployment platform. It focuses on local developer ergonomics, fast feedback, and safe reference patterns.

## Roadmap

Planned work is tracked as open GitHub Issues (label: `enhancement`). See [`ROADMAP.md`](ROADMAP.md) for the full backlog, including items tagged **`good first issue`** and **`help wanted`**.

## Contributing

Read [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md), and [`SECURITY.md`](SECURITY.md).

**Good first issue call to action:** pick any open issue labeled [`good first issue`](https://github.com/jian-hong/mcpforge/labels/good%20first%20issue) or [`help wanted`](https://github.com/jian-hong/mcpforge/labels/help%20wanted), comment that you are taking it, and open a focused PR with tests.

Local quality gate (matches CI):

```bash
ruff check src tests scripts benchmarks
ruff format --check src tests scripts benchmarks
mypy src/mcpforge
pytest -v
bash scripts/smoke_readme_quickstart.sh
python -m build
```

## Client registration

See [`docs/client-registration.md`](docs/client-registration.md) for Cursor and Claude Desktop stdio configuration.

## License

MIT. See [`LICENSE`](LICENSE).

## Changelog

See [`CHANGELOG.md`](CHANGELOG.md).