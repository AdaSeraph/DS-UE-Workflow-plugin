import path from 'node:path';
import { fileURLToPath } from 'node:url';

const studioRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), 'studio')
  .replaceAll('\\', '/');

const SECTION = `# UE Studio runtime

You are running a UE Studio preset. The studio runtime — skills, role cards, docs, helper scripts, templates, engine reference and Unreal tooling — is installed at:

\`${studioRoot}\`

Where a studio skill, role card, or workflow shows \`<STUDIO>\`, use that absolute directory. The shell variable \`DSH_UE_STUDIO_ROOT\` holds the same path: in bash use \`"$DSH_UE_STUDIO_ROOT/..."\`; in PowerShell use \`"$env:DSH_UE_STUDIO_ROOT/..."\`. For read/write/edit/glob/grep use the absolute path; for shell commands the variable or the absolute path both work.

## Tool mapping

Studio instructions were originally written for Claude Code. Read them with this mapping:

- Read/Glob/Grep/Write/Edit map to \`read\`/\`glob\`/\`grep\`/\`write\`/\`edit\`.
- Bash maps to the shell tool present in this composition: \`bash\` or \`pwsh\`. Internal studio helpers are POSIX shell scripts; on Windows they require Git Bash (run them as \`bash "..."\` from PowerShell).
- WebSearch/WebFetch map to \`web_search\`/\`web_fetch\`.
- AskUserQuestion maps to \`ask_user_question\`.
- Skill maps to \`skill\`; users may also invoke a studio skill directly as \`/<name>\`.
- Agent maps to \`subagent\` with \`agent_preset: "ue-studio-<role>"\`. The role ids are listed in that tool's schema. Use the source role name for \`<role>\`; do not invent a role.
- SendMessage maps to \`send_message\`, TodoWrite to \`todo_write\`, and TaskCreate/TaskGet/TaskList/TaskUpdate to the DSH Agent Teams \`team_task_*\` tools.

## What changed from Claude Code

- A skill's exclamation-mark shell prelude is not run automatically when the skill loads. Run the stated "DSH preflight" command with the shell tool before following the steps and use its output as the resolved values.
- Claude hooks, the Claude deny-rule list, per-skill \`allowed-tools\` enforcement, automatic model tiers, and per-agent memory are not active. DSH permissions and approvals govern tool calls. Each skill that declares itself read-only or asks before writing still states that expectation; honor it.
- DSH configures MCP servers in its own settings. Texts that mention \`.mcp.json\` or the \`/mcp\` command describe the Claude Code setup. Use the plugin's Unreal MCP server rows (enable them in Plugins) or add servers through DSH's MCP settings.
- The plugin's runtime is shared application data. Read it for instructions and helpers, but do not edit it unless the user explicitly asks for plugin maintenance. Project work belongs in the session's workspace.
- Lines beginning with \`@\` in the studio charter are references, not auto-imports; read the referenced path when it is relevant.

The root preset is **UE Studio**. The role presets are \`ue-studio-<role>\`; delegating to one starts an independent child with that role's instructions and tools.`;

export const inject = ['systemPrompt'];

export function apply(ctx) {
  ctx.systemPrompt.section({
    name: 'ue-studio-runtime',
    order: 900,
    text: SECTION,
    interpolate: false,
  });
}
