> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-architecture/references/module-layout.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Module Layout (UE5.6-UE5.8)

## Baseline
- `Source/ProjectName/` for runtime gameplay and shared systems.
- `Source/ProjectNameEditor/` for editor-only extensions.
- `Public/` exposes minimal API headers.
- `Private/` contains implementation and non-exported types.

## Suggested Layering
- Data contracts: enums/structs/data assets.
- Runtime systems: components, actors, subsystems.
- UI systems: UMG/Slate wrappers and widgets.
- Editor tooling: asset actions, customization, validation utilities.

## Rule
- Upper layer may depend on lower layer.
- Lower layer must not depend on upper layer.
- Editor modules never referenced from runtime modules.
