# Hooks Reference (Standalone DSH CLI Guardrails)

In v2.0.0, pure Claude host files (`settings.json` and `statusline.sh`) were **removed**.
All guardrail scripts under `studio/hooks/` are retained as **standalone DSH-compatible CLI
scripts** that resolve runtime assets via `"$DSH_UE_STUDIO_ROOT"` and project files via
`--project-root` / `$PWD` / `project.yaml` / `AGENTS.md`.

DSH permission settings govern interactive tool approval. Invoke guardrail scripts directly
from workflows, CI, or pre-commit checks when you need automated validation.

## Available Guardrail Scripts (`"$DSH_UE_STUDIO_ROOT/hooks/"`)

| Script | Purpose |
| ------ | ------- |
| `validate-commit.sh` | Check staged commits (conventional message, data JSON, forbidden files) |
| `validate-push.sh` | Guard push targets and pre-push safety checks |
| `validate-read.sh` | Enforce doc read-size guard (`read-guard.sh`) |
| `validate-write.sh` | Guard protected files, config keys, prototype headers (`write-guard.sh`) |
| `validate-registry.sh` | Validate studio registry updates |
| `validate-assets.sh` | Check JSON data files and naming under `assets/` / `Content/` |
| `validate-agent-artifact.sh` | Verify expected subagent output files exist on disk |
| `validate-skill-change.sh` | Advise running `/skill-test` after skill edits |
| `validate-animloco-mcp.sh` | Validate AnimLoco UBT/editor commands (supports `--command "<cmd>"` and isolated ports `8011..8029`) |
| `session-start.sh` | Print sprint context, milestone, git status, active checkpoint |
| `detect-gaps.sh` | Report fresh project / missing docs / AnimLoco readiness |
| `session-stop.sh` | Archive `active.md` on content change and tally session spawns |
| `pre-compact.sh` | Append compaction timestamp to `production/session-logs/compaction-log.txt` |
| `log-agent.sh` / `log-agent-stop.sh` | Audit log start/stop records |
| `log-instructions.sh` | Instruction audit helper |
| `notify.sh` | Optional Windows toast notification |
| `update-check.sh` | Optional release check helper |
| `yaml-helper.sh` | Project config resolver (`resolve_config --keys ...`) |

## Related References

- Input schema notes: `<STUDIO>/docs/hooks-reference/hook-input-schemas.md`
- Runtime permissions & local overrides: `<STUDIO>/docs/settings-local-template.md`
