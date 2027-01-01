# Setup Requirements

UE Studio runs inside DeepSeek Harness (DSH `^0.3.0-rc.2`) and ships 169 skills
and 52 role presets. Standalone CLI guardrail scripts live under
`"$DSH_UE_STUDIO_ROOT/hooks/"` and helpers live under `"$DSH_UE_STUDIO_ROOT/scripts/"`.

## Required

| Tool | Purpose | Install |
| ---- | ---- | ---- |
| **Git** | Version control, branch management | [git-scm.com](https://git-scm.com/) |
| **DeepSeek Harness (DSH)** | AI agent host (`^0.3.0-rc.2`) | Install `@adaseraph/dsh-ue-studio` into your DSH profile |
| **Python 3** | Reads `project.yaml` and runs studio tools/tests | [python.org](https://www.python.org/) (with `pyyaml` for `build.py` / `test_bundle.py`) |
| **Bash** | Runs standalone guardrail & helper scripts | Built into macOS/Linux; [Git for Windows](https://git-scm.com/downloads/win) on Windows |
| **Node.js 20+** | Runs `tools/mcp/lib/` and `tools/blueprint-reader/` | [nodejs.org](https://nodejs.org/) |

## Recommended

| Tool | Used By | Purpose | Install |
| ---- | ---- | ---- | ---- |
| **jq** | Optional CLI hooks | JSON parsing in standalone guardrail scripts (falls back to `grep`/Python) | `winget install jqlang.jq` / `brew install jq` / `apt install jq` |

## Verifying Your Setup

```bash
git --version
bash --version
node --version
python3 --version
jq --version   # optional
```

## Permissions & Host Configuration

DSH replaces host-specific configuration files from the upstream template:

- **Permissions / approvals:** Configure tool permissions in DSH itself. The upstream
  host settings file and statusline script are not shipped in v2.0.0.
- **Personal overrides:** Copy `"$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md"`
  to `AGENTS.local.md` at your game project root (gitignored).
- **MCP servers:** Enable `ue-studio-mcp-unreal`, `ue-studio-mcp-animloco`, or
  `ue-studio-mcp-als-bridge` in DSH Plugins, or generate local-path stdio config via:
  `bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project <path>`
