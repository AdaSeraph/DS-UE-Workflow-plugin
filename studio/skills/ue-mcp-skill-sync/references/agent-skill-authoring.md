# Authoring an Unreal Agent Skill (Epic) / 撰写编辑器内 Agent Skill

> **Provenance.** Adapted from `skills/unreal-skill/SKILL.md` in
> EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.1 (`a6aa73a`), MIT,
> Copyright (c) 2026 Epic Games, Inc. Changes from upstream are marked **[adapted]**.
> 本文改编自 Epic 官方插件的 `unreal-skill`；与上游不同处标 **[adapted]**。

An Unreal **Agent Skill** is a named, reusable bundle of instructions registered with
the MCP server and loaded by the in-editor agent through `AgentSkillToolset`
(`ListSkills` / `GetSkills`). It is a different thing from a DeepSeek Harness skill under
`<STUDIO>/skills/`: it has two fields — a description and an instruction body — and no
frontmatter, sections or attachments.

## Principles

A good Agent Skill is:

- **Novel** — things the agent doesn't already know and can't learn by calling a tool.
  If a tool call would reveal it, leave it out.
- **Collegial** — written like a briefing for a knowledgeable colleague, not
  documentation. Assume the reader knows Unreal; give what's needed to act.
- **Flexible** — conceptual explanation, step-by-step instructions, or a mix; whatever
  makes the guidance clearest.
- **Durable** — no property names, tool names or other details that change over time.
  A skill that cites a specific API name breaks silently when the name changes.
- **Agnostic** — no orchestration systems, role names, model names, or anything about
  how the agent is wired up. It must work whatever infrastructure surrounds it.
- **Parsimonious** — every token costs context. Cut anything not essential or
  evergreen; if a sentence wouldn't be missed, remove it.

**[adapted]** *Durable* pulls against measured local notes, which are full of tool
names because that is what was measured. When a local skill is synced in, keep the
rule and its consequence, and phrase tool specifics as "discover the tool" unless the
exact name is the point (a known trap such as "pass the short tool name").

## Before you write

1. **Does it already exist?** `ListSkills`, then `GetSkills` on anything relevant. If
   the capability is covered, point the user to it instead of creating another.
2. **Choose the implementation path** by where the skill lives:
   - **Python class** — part of a code plugin. Lives next to the plugin's Python
     toolsets, is version-controlled with the plugin, and registers when the plugin
     loads.
   - **UAsset** — project-specific, not belonging to a plugin. Created in the Content
     Browser with `CreateSkill` over MCP; no code.

## Structure

Every Agent Skill has two fields:

- **Description** — loaded at discovery time, before the instructions are read. One or
  two sentences that say what the skill covers and when it applies.
- **Instructions** — the payload the agent follows while the skill is active. Apply the
  principles: what tools can't teach, nothing non-essential.

The agent discovers and dispatches tools at runtime through the meta-tools
(`list_toolsets`, `describe_toolset`, `call_tool`), so write instructions that assume
it will find the tools it needs rather than naming a fixed toolset list.

## Python skills

A `UAgentSkill` subclass defined in a Python file inside a plugin — the path for a
skill that belongs to a code plugin and should be versioned with it.

### Authoring

Decorate the class with `@agent_skill` and inherit from `unreal.AgentSkill`. The two
fields map to class attributes:

- the class **docstring** becomes the description (one or two sentences);
- `instructions` is a class attribute string holding the guidance.

```python
import unreal

from toolset_registry.agent_skill import agent_skill

_INSTRUCTIONS = (
    'Do X before Y, because Z.\n'
    'Always verify the result after performing the operation.\n'
)

@agent_skill
class MySkill(unreal.AgentSkill):
    """Provides guidance on doing X in Unreal Engine.
    Apply this skill whenever the user wants to accomplish X."""

    instructions = _INSTRUCTIONS
```

### Registration

Skills register themselves on import. Unless told otherwise, put skill files in a
`skills/` subfolder of the plugin's Python package, import each one explicitly in that
subfolder's `__init__.py`, and make sure `init_unreal.py` imports the `skills` package.

### Reloading

After editing a Python skill, reload the plugin's package before verifying — the editor
won't pick up the change otherwise. Enable Remote Execution (*Edit → Project Settings →
Plugins → Python → Enable Remote Execution*), then run the engine's reload script with a
Python 3 outside the editor. **[adapted]** On Windows use the `py` launcher (`python`
can be the Microsoft Store stub):

```bash
py -X utf8 "<ENGINE>/Engine/Plugins/Experimental/ToolsetRegistry/Content/Python/toolset_registry/tests/reload_remote.py" <your_plugin>
```

## UAsset skills

A `UAgentSkill` instance saved as a Content Browser asset — for project-specific skills
that need no code. Use `AgentSkillToolset` over MCP; `ListSkills` first, then create or
update:

**Creating** — `CreateSkill` with:

- `FolderPath`: Content Browser folder, e.g. `/Game/Skills/`
- `AssetName`: PascalCase, e.g. `MyWorkflowSkill`
- `Description`: one or two sentences
- `Details`: an `FAgentSkillDetails` with `Instructions`

**Updating** — `UpdateSkill` with:

- `SkillPath`: full path, e.g. `/Game/Skills/MyWorkflowSkill.MyWorkflowSkill_C`
- `Description`: revised description
- `Details`: revised `FAgentSkillDetails`

**[adapted]** Both calls create or change a `.uasset` in the project: get the user's
approval first and name the assets. The new asset exists only in memory until it is
saved — see `SKILL.md` §3.

## Reviewing your work

Before handing off, call `GetSkills` on the skill's path and read the description and
instructions together, as the agent will see them:

- **Description** — does it clearly say when the skill applies? Would an agent reading
  only the description know whether to activate it?
- **Instructions** — do they teach something the agent couldn't learn from the tools?
  Are they brief enough to be worth their context cost?
