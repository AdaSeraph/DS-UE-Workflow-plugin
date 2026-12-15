---
name: studio-doctor
description: "Check the DSH UE Studio installation: the runtime path, the 162 skill files, the 49 role cards, required tools, and the project's config/Unreal state. Use when a studio skill or helper is not found, after installing, or when diagnosing this DSH port."
user-invocable: true
metadata:
  source-format: claude-code-skill
  source-path: .claude/skills/studio-doctor/SKILL.md
  dsh-adaptation: true
---

# /studio-doctor — DSH UE Studio health check

This is the DSH-port check. The original Claude Code studio-doctor walked the
`.claude/` tree, hooks and registry wiring. Those structures are not present in
this bundle. Do not run the old `studio-doctor/doctor.sh`; it checks a Claude
Code layout.

Run these read-only checks with the shell tool and report observations, not a
guessed verdict. Use `DSH_UE_STUDIO_ROOT` (or the `<STUDIO>` path given by this
preset's runtime context).

## Runtime

```bash
printf 'root=%s\n' "${DSH_UE_STUDIO_ROOT:-<unset>}"
for d in skills agents docs scripts hooks engine-reference tools templates; do
  test -d "$DSH_UE_STUDIO_ROOT/$d" && echo "ok dir $d" || echo "MISSING dir $d"
done
printf 'skills=%s\n' "$(find "$DSH_UE_STUDIO_ROOT/skills" -mindepth 2 -maxdepth 2 -name SKILL.md 2>/dev/null | wc -l)"
printf 'role-cards=%s\n' "$(ls "$DSH_UE_STUDIO_ROOT/agents"/*.md 2>/dev/null | wc -l)"
printf 'bash=%s\n' "$(command -v bash || echo missing)"
printf 'python=%s\n' "$(command -v python || command -v python3 || echo missing)"
printf 'node=%s\n' "$(command -v node || echo missing)"
printf 'git=%s\n' "$(command -v git || echo missing)"
```

Expected: 162 skill files and 49 role cards. A missing directory means the plugin
installation is incomplete; do not run workflows that need it.

## Project

If the workspace has `project.yaml`, run the project state helper from the
project root:

```bash
bash "$DSH_UE_STUDIO_ROOT/scripts/project-state.sh"
```

Report the engine, code root, stage and document counts it prints. Separately:
- no `.uproject` → the Unreal project has not been created yet;
- no `project.yaml` → run `/start` first; `/start` can create it from the
  bundled starter after approval;
- an engine pin or `VERSION.md` reading is the project's declared state, not the
  installed editor.

Do not modify files to "repair" a check. Ask the user before any write.

## Limits of this check

- It verifies the installed runtime and the workspace; it cannot validate the
  DSH host's UI. Use the plugin's test suite (`python tests/test_bundle.py` in a
  source checkout) for structural checks of the bundle.
- The DSH port does not run Claude Code hooks, per-skill tool allowlists,
  automatic model-tier selection or project agent memory. Do not report those
  as failures; note them as differences from the Claude Code studio if relevant.
- Claude-specific maintenance commands under the old tree (registry wiring,
  hooks, `.claude/` structure) are intentionally not part of this check.
