# Roadmap

`mcpforge` v0.1 ships scaffolding, offline harness testing, JSON-RPC inspection, golden transcripts, and safe reference servers. Follow-up work lives in GitHub Issues.

**How to contribute:** look for [`good first issue`](https://github.com/jian-hong/mcpforge/labels/good%20first%20issue) or [`help wanted`](https://github.com/jian-hong/mcpforge/labels/help%20wanted), comment on the issue, and send a PR.

## Shipped in 0.1.0

- [x] Python project scaffolder (`mcpforge new`)
- [x] Offline harness (`ForgeTestHarness`) and schema checks (`mcpforge check`)
- [x] JSON-RPC inspector (`mcpforge inspect`)
- [x] Golden transcript regression (`--golden-save` / `--golden-assert`)
- [x] VS Code / Cursor stubs in generated projects (`.vscode/launch.json`, `.cursor/mcp.json`)
- [x] Example servers (filesystem, SQLite, HTTP fetch)

## Backlog (open `enhancement` issues)

1. TypeScript scaffold twin ([#2](https://github.com/jian-hong/mcpforge/issues/2))
2. Auth middleware sketch (token gate) ([#3](https://github.com/jian-hong/mcpforge/issues/3))
3. Rate limiting and audit log helpers ([#4](https://github.com/jian-hong/mcpforge/issues/4))
4. OpenAPI -> MCP tools generator ([#5](https://github.com/jian-hong/mcpforge/issues/5))
5. Streaming tool results ([#6](https://github.com/jian-hong/mcpforge/issues/6))
6. Resource templates with URI patterns ([#7](https://github.com/jian-hong/mcpforge/issues/7))
7. Prompt pack loader ([#8](https://github.com/jian-hong/mcpforge/issues/8))
8. Docker image for an example server ([#9](https://github.com/jian-hong/mcpforge/issues/9))
9. Compatibility matrix across MCP clients ([#10](https://github.com/jian-hong/mcpforge/issues/10))
10. Fuzz JSON-RPC inputs ([#11](https://github.com/jian-hong/mcpforge/issues/11))
11. Telemetry hooks ([#12](https://github.com/jian-hong/mcpforge/issues/12))
12. Golden transcript CLI helpers / fixture packs ([#13](https://github.com/jian-hong/mcpforge/issues/13))
13. Publish helper to PyPI (twine workflow) ([#14](https://github.com/jian-hong/mcpforge/issues/14))
14. VS Code / Cursor debug launch config templates (repo-level docs) ([#15](https://github.com/jian-hong/mcpforge/issues/15))
15. Cookbook: wrap sqlprobe / routevault as MCP tools ([#16](https://github.com/jian-hong/mcpforge/issues/16))