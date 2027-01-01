# AGENTS.local.md Template

Copy this file to the project root as `AGENTS.local.md` for personal overrides.
This file is gitignored and will not be committed.

```markdown
# Personal Preferences

## Model Preferences
- Prefer higher-reasoning models for complex architecture and design reviews
- Use fast models for quick lookups and simple edits

## Workflow Preferences
- Always run tests after code changes
- Compact context proactively on long sessions
- Record durable workspace notes in `production/` or this file

## Local Environment
- Python command: python3 (or py / python on Windows)
- Shell: bash (Git Bash on Windows)
- Unreal Engine path: /path/to/UE_5.8

## Communication Style
- Keep responses concise
- Show file paths in all code references
- Explain architectural decisions briefly

## Personal Shortcuts
- When I say "review", run /code-review on the last changed files
- When I say "status", show git status + sprint progress
```

## Setup

1. Copy this template to your project root:
   ```bash
   cp "$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md" AGENTS.local.md
   ```
2. Edit to match your preferences
3. Verify `AGENTS.local.md` is in `.gitignore` (DSH loads `AGENTS.md` and `AGENTS.local.md` from the project root)
