# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| 0.1.x | yes |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Preferred reporting path:

1. Use [GitHub Private Vulnerability Reporting](https://github.com/jian-hong/mcpforge/security/advisories/new) for this repository, **or**
2. Email the maintainer via the contact address listed on the GitHub profile for **Jian Hong (Gerald) Oo** with:
   - A clear description of the issue
   - Steps to reproduce
   - Impact assessment
   - Affected versions/commits

We will acknowledge receipt within 7 days when possible and coordinate a fix and disclosure timeline.

## Scope

In scope:

- `mcpforge` CLI and Python package under `src/mcpforge/`
- Example servers (`filesystem`, `sqlite`, `http_fetch`) shipped in this repository
- CI workflows that build and test this repository

Out of scope:

- Third-party MCP clients (Cursor, Claude Desktop, VS Code extensions)
- Deployments you operate outside this repository
- Secrets you configure in your own environment files

## Secure Development Notes

- Example servers are designed for local development and demos, not as internet-facing production services.
- The HTTP fetch example blocks private/loopback targets by default.
- The filesystem example enforces a sandbox root and blocks path traversal.
- The SQLite example uses read-only connections plus an authorizer callback.