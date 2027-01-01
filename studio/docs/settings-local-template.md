# Local DSH Settings & Override Template

The upstream Claude `settings.local.json` file is not used in DeepSeek Harness (DSH).
Use these DSH mechanisms for personal, uncommitted overrides:

1. **Personal workflow preferences (`AGENTS.local.md`):**
   Copy `"$DSH_UE_STUDIO_ROOT/docs/AGENTS-local-template.md"` to `AGENTS.local.md`
   at the root of your game project (gitignored).
2. **MCP server enablement (`cordis.patch.yml` / DSH Settings):**
   The plugin pre-declares three disabled HTTP MCP rows:
   - `ue-studio-mcp-unreal` (`unreal-mcp`, `http://127.0.0.1:8000/mcp`)
   - `ue-studio-mcp-animloco` (`animloco`, `http://127.0.0.1:8017/mcp`)
   - `ue-studio-mcp-als-bridge` (`als-agent-bridge`, `http://127.0.0.1:8012/mcp`)

   Enable them in DSH Plugins, or generate local-path stdio entries (`ue-mcp`,
   `anim-dump`, `unreal-mcp-proxy`) with:
   ```bash
   bash "$DSH_UE_STUDIO_ROOT/tools/mcp/setup-mcp.sh" dsh-config --format yaml --project /path/to/MyGame.uproject
   ```
3. **Tool permissions & approvals:**
   Configure shell/file approval rules in DSH's own permission settings. Per-skill
   `metadata.allowed-tools` entries in `SKILL.md` are retained as documentation only.
4. **Standalone CLI guardrails:**
   Run scripts under `"$DSH_UE_STUDIO_ROOT/hooks/"` directly from git hooks, CI, or
   skill checks (see `<STUDIO>/docs/hooks-reference.md`).
