---
name: studio-doctor
description: "Check the DSH UE Studio installation: runtime path, manifest-declared skill/role-card/hook/script counts, required tools, MCP config helper, and the project's config/Unreal state. Use when a studio skill or helper is not found, after installing, or when diagnosing this DSH port."
user-invocable: true
metadata:
  model: haiku
  portability: studio
  risk: safe
  source-format: claude-code-skill
  source-path: .claude/skills/studio-doctor/SKILL.md
  dsh-adaptation: true
---

# /studio-doctor — DSH UE Studio health check

Owner role: `tools-programmer`. This is the DeepSeek Harness (DSH) health check for the installed UE Studio bundle.
Expected counts come dynamically from `"$DSH_UE_STUDIO_ROOT/manifest.json"` — never
hardcoded numbers. Standalone CLI guardrail scripts live under `"$DSH_UE_STUDIO_ROOT/hooks/"`
and project instructions live in `AGENTS.md` / `AGENTS.local.md` (with the studio charter
in `"$DSH_UE_STUDIO_ROOT/STUDIO.md"`).

Run these read-only checks with the shell tool and report observations, not a
guessed verdict. Use `DSH_UE_STUDIO_ROOT` (or the `<STUDIO>` path given by this
preset's runtime context).

## Runtime

```bash
printf 'root=%s\n' "${DSH_UE_STUDIO_ROOT:-<unset>}"
for d in skills agents docs scripts hooks engine-reference tools templates studio-tests; do
  test -d "$DSH_UE_STUDIO_ROOT/$d" && echo "ok dir $d" || echo "MISSING dir $d"
done
python3 - <<'PYEOF'
import json, os
from pathlib import Path

root = Path(os.environ["DSH_UE_STUDIO_ROOT"])
manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
counts = manifest.get("counts", {})
actual_skills = sum(1 for p in (root / "skills").glob("*/SKILL.md"))
actual_agents = sum(1 for p in (root / "agents").glob("*.md"))
actual_hooks = sum(1 for p in (root / "hooks").glob("*.sh"))
actual_scripts = sum(1 for p in (root / "scripts").iterdir() if p.is_file())
print(f"sourceCommit={manifest.get('sourceCommit', '<missing>')}")
print(f"skills={actual_skills} (manifest counts.skills={counts.get('skills')})")
print(f"role-cards={actual_agents} (manifest counts.agents={counts.get('agents')}, delegating={counts.get('delegatingAgents')})")
print(f"hooks={actual_hooks} (manifest counts.hooks={counts.get('hooks')})")
print(f"scripts={actual_scripts} (manifest counts.scripts={counts.get('scripts')})")
print(f"mcpServers={manifest.get('mcpServers', [])}")
PYEOF
printf 'bash=%s\n' "$(command -v bash || echo missing)"
printf 'python=%s\n' "$(command -v python3 || command -v python || echo missing)"
printf 'node=%s\n' "$(command -v node || echo missing)"
printf 'git=%s\n' "$(command -v git || echo missing)"
```

Compare every actual count against `manifest.json` (`counts.skills`, `counts.agents`,
`counts.delegatingAgents`, `counts.hooks`, `counts.scripts`). A missing directory or
count mismatch means the plugin installation is incomplete; do not run workflows that
depend on it.

## Project

If the workspace has `project.yaml`, run the project state helper from the
project root:

```bash
bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

Report the engine, code root, stage, and document counts it prints. Separately:
- no `.uproject` → the Unreal project has not been created yet;
- no `project.yaml` → run `/start` first; `/start` can create it from the
  bundled starter after approval;
- no `AGENTS.md` → create project instructions referencing the workspace rules;
- an engine pin or `VERSION.md` reading is the project's declared state, not the
  installed editor.

## MCP & Standalone CLI Guardrails

To inspect Unreal MCP installer state or emit DSH server configuration (for stdio
channels such as `ue-mcp`, `anim-dump`, `unreal-mcp-proxy`, or custom HTTP ports):

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" status
bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml
```

To run standalone guardrails in a workspace (or via git hooks / CI), call scripts
under `"$DSH_UE_STUDIO_ROOT/hooks/"` directly, e.g.:

```bash
bash "$DSH_UE_STUDIO_ROOT/hooks/detect-gaps.sh" --project-root "$PWD"
bash "$DSH_UE_STUDIO_ROOT/hooks/validate-animloco-mcp.sh" --command "<cmd>"
```

Do not modify files to "repair" a check. Ask the user before any write.

## Limits of this check

- It verifies the installed runtime and workspace; it cannot validate the DSH
  host UI. Use `python3 tests/test_bundle.py` in a source checkout for structural
  bundle verification.
- Pure upstream host configuration and status-line scripts are not shipped in v2.0.0.
  Tool permissions, approvals, and MCP server enablement are managed in DSH settings;
  `hooks/` holds standalone CLI guardrails rather than auto-registered host hooks.
- Per-skill `metadata.allowed-tools`, model-tier recommendations, `maxTurns`, and
  workspace note guidance are documented as DSH Runtime Constraints rather than
  enforced natively by the host preset schema.
