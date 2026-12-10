# Roadmap

`mcpforge` v0.1 focuses on Python project scaffolding, zero-client unit testing, local JSON-RPC wire inspection, and safe reference servers. Planned follow-up milestones are tracked as GitHub Issues labeled `enhancement`:

## Scaffolding and Developer Experience

- [ ] **TypeScript scaffold twin** - generate matching `@modelcontextprotocol/sdk` TypeScript projects via `mcpforge new --lang typescript`.
- [ ] **VS Code / Cursor debug launch configs** - emit `.vscode/launch.json` and `.cursor/mcp.json` stubs for one-click stdio debugging.
- [ ] **Publish helper to PyPI (twine workflow)** - add `mcpforge publish-check` and Trusted Publishing GitHub Actions templates.

## Protocol Capabilities and Generators

- [ ] **OpenAPI -> MCP tools generator** - convert OpenAPI 3.x operations into typed MCP tool handlers and Pydantic schemas.
- [ ] **Streaming tool results** - helpers and harness assertions for progress notifications and chunked tool outputs.
- [ ] **Resource templates with URI patterns** - typed URI parameter parsers and conformance validation.
- [ ] **Prompt pack loader** - load versioned Markdown/YAML prompt packs from disk.

## Security, Reliability, and Production Readiness

- [ ] **Auth middleware sketch (token gate)** - bearer-token gate middleware for HTTP/SSE transports.
- [ ] **Rate limiting and audit log helpers** - per-tool token-bucket rate limits and structured JSONL audit logs.
- [ ] **Fuzz JSON-RPC inputs** - property-based fuzzing for malformed frames, invalid UTF-8, and boundary schemas.
- [ ] **Telemetry hooks** - lightweight OpenTelemetry span and metric hooks around tool execution.
- [ ] **"Golden transcript" regression tests** - record and replay JSON-RPC sessions in `pytest`.

## Ecosystem and Deployment

- [ ] **Docker image for an example server** - rootless multi-stage container build for example servers.
- [ ] **Compatibility matrix across MCP clients** - automated/documented verification across Claude Desktop, Cursor, VS Code, and Zed.
- [ ] **Cookbook: wrap sqlprobe / routevault as MCP tools** - step-by-step guide wrapping existing CLI and Python tools safely.
