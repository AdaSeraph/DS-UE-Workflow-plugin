# /setup-engine — Section 5: Populate Technical Preferences

> Part of `/setup-engine`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## 5. Populate Technical Preferences

Create or update `<STUDIO>/docs/technical-preferences.md`. Read the existing file first —
on an established project most of this is already filled in and must not be clobbered.

### Naming Conventions (Unreal defaults)

**C++:**
- Classes: Prefixed PascalCase (`A` for Actor, `U` for UObject, `F` for struct)
- Variables: PascalCase (e.g., `MoveSpeed`)
- Functions: PascalCase (e.g., `TakeDamage()`)
- Booleans: `b` prefix (e.g., `bIsAlive`)
- Files: Match class without prefix (e.g., `PlayerController.h`)

**Blueprint / assets:** `BP_` Blueprints, `WBP_` widgets, `ABP_` animation
Blueprints, `M_`/`MI_` materials, `T_` textures, `SM_`/`SK_` meshes, `DA_` data
assets, `DT_` data tables, `GA_`/`GE_` abilities/effects.

### Input & Platform Section

Populate `## Input & Platform` using the answers gathered in Section 2 (or extracted
from the game concept). Derive the values using this mapping:

| Platform target | Gamepad Support | Touch Support |
|---|---|---|
| PC only | Partial (recommended) | None |
| Console | Full | None |
| PC + Console | Full | None |

Unreal targets PC and console; **do not offer mobile-first or web defaults here** — if the
project ever needs them, that is a scoping decision, not an engine-setup default.

> **Genre may not exist yet — check before deriving from it.** At `minimal` the
> design artifact is `design/game-brief.md`, and it is authored *after* this
> skill runs (Section 2 says so explicitly). There is no genre to map. The same
> is true at any tier when `/setup-engine` is run before the concept exists.
>
> When genre is unavailable, **ask** — do not infer one from the platform, and do
> not leave the field silently blank:
> - Prompt: "Primary input for a [2D/3D] [platform] game? Genre isn't established
>   yet — the brief comes next — so this can't be derived."
> - Options: the plausible inputs for that platform, plus
>   `Leave as [TO BE CONFIGURED]` — a legitimate answer here, revisited via
>   `/settings` once the brief exists.
>
> Gamepad Support and Touch Support still come from the platform table above;
> only Primary Input depends on genre.

Present the derived values and ask the user to confirm or adjust before writing.

### Remaining Sections
- **Performance Budgets**: Use `AskUserQuestion`:
  - Prompt: "Should I set default performance budgets now, or leave them for later?"
  - Options: `[A] Set defaults now (60fps, 16.6ms frame budget, engine-appropriate draw call limit)` / `[B] Leave as [TO BE CONFIGURED] — I'll set these when I know my target hardware`
  - If [A]: populate with the suggested defaults. If [B]: leave as placeholder.
- **Testing**: Suggest Unreal's **Automation Spec** (`BEGIN_DEFINE_SPEC`) on the
  Automation Test Framework, and ask before adding.
  > **Must match `commands.test` in Section 5.5.1** (`Automation RunTests`) and
  > `<STUDIO>/docs/coding-standards.md`, which names the same runner. Recommending
  > one framework and configuring another in the same run is the failure this
  > note exists to stop.
- **Forbidden Patterns**: Leave as placeholder — do NOT pre-populate.
- **Allowed Libraries**: Leave as placeholder — do NOT pre-populate dependencies the project does not currently need. Only add a library here when it is actively being integrated, not speculatively.

> **Guardrail**: Never add speculative dependencies to Allowed Libraries. For example, do NOT add the Steamworks / EOS online subsystems unless online integration is actively beginning in this session. Post-launch integrations should be added to Allowed Libraries when that work begins, not during engine setup.

### Engine Specialists Routing

Also populate the `## Engine Specialists` section in `technical-preferences.md`.
Knowledge-skill routing (which `/ue-*` skill each specialist consults) lives in
`<STUDIO>/docs/ue-skill-map.md` — reference it, do not copy it:

```markdown
## Engine Specialists
- **Primary**: unreal-specialist
- **Language/Code Specialist**: unreal-specialist (C++) — or ue-blueprint-specialist when Blueprint-primary
- **Shader Specialist**: technical-artist (owns the render pipeline — materials, SceneViewExtension passes, RDG compute, engine shading; see `$DSH_UE_STUDIO_ROOT/docs/code-pipeline.md` § Roles)
- **UI Specialist**: ue-umg-specialist (UMG widgets, CommonUI, input routing, widget styling)
- **Additional Specialists**: ue-gas-specialist (Gameplay Ability System, attributes, gameplay effects), ue-blueprint-specialist (Blueprint architecture, BP/C++ boundary), ue-replication-specialist (property replication, RPCs, client prediction, online sessions), ue-animation-specialist (AnimInstance, montages, Motion Matching / GASP, IK)
- **Knowledge Skills**: see `$DSH_UE_STUDIO_ROOT/docs/ue-skill-map.md` — each `/ue-*` skill has one owning agent
- **Routing Notes**: Invoke primary for C++ architecture and broad engine decisions. Invoke Blueprint specialist for Blueprint graph architecture and BP/C++ boundary design. Invoke GAS specialist for all ability and attribute code. Invoke replication specialist for any multiplayer or networked systems. Invoke UMG specialist for all UI implementation. Invoke animation specialist for AnimBP, montage and Motion Matching work. Invoke rendering specialist for materials, render passes and shaders. Specialists **verify and consult**; primary programmer agents **implement**, and `technical-artist` implements the render pipeline (`$DSH_UE_STUDIO_ROOT/docs/code-pipeline.md`).

### File Extension Routing

| File Extension / Type | Specialist to Spawn |
|-----------------------|---------------------|
| Game code (.cpp, .h files) | unreal-specialist |
| Module rules (.Build.cs, .Target.cs, .uplugin) | unreal-specialist |
| Shader / material files (.usf, .ush, Material assets) | technical-artist |
| UI / screen files (UMG Widget Blueprints `WBP_*`) | ue-umg-specialist |
| Animation Blueprints / montages (`ABP_*`, `AM_*`) | ue-animation-specialist |
| Gameplay abilities / effects (`GA_*`, `GE_*`, AttributeSets) | ue-gas-specialist |
| Scene / level files (.umap) | unreal-specialist |
| Blueprint graphs (.uasset BP classes) | ue-blueprint-specialist |
| General architecture review | unreal-specialist |
```

For a **Blueprint-primary** project, swap the Language/Code line to
`ue-blueprint-specialist` and route `.uasset BP classes` first; C++ files still
route to `unreal-specialist`.

### Collaborative Step
Present the filled-in preferences to the user, including the language balance
chosen in Section 2:
> "Here are the default technical preferences for Unreal Engine [version]
> ([C++ primary / Blueprint primary / C++ only]). Want to customize any of these,
> or may I save them to `<STUDIO>/docs/technical-preferences.md`?"

Wait for approval before writing the file.

---
