# Changelog

## 1.0.0 — 2026-12-15

- Initial DSH bundle port of the Unreal Edition studio from commit `39466ca`.
- 162 DSH skills, including explicit DSH preflight steps for the 68 source skills
  that had Claude Code shell preludes.
- Root **UE Studio** preset and 49 `ue-studio-<role>` role presets, with one
  shared runtime context and subagent role delegation at depth 3.
- Bundled runtime with adapted helper paths, docs, templates, engine reference,
  Unreal tooling and MCP extension sources.
- Optional disabled DSH MCP server rows for Epic's `unreal-mcp` (port 8000) and
  AnimLoco (port 8017); DSH-specific `/setup-mcp` and `/studio-doctor` skills.
- English and Chinese plugin metadata and repository README; MIT license and
  generated third-party notices.
- Structural and helper-smoke test suite.
