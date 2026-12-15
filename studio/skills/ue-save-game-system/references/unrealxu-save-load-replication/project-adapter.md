> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-save-load-replication/references/project-adapter.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Project Adapter

Use this file to map generic skill workflow to a concrete project.

## Fill-in Items
- Module names and Build.cs paths
- Core gameplay classes and component names
- Blueprint asset paths under `/Game/...`
- Save slots, map names, and game mode classes
- Known project constraints and coding conventions

## Current Default
- Keep this skill generic by default.
- Add project-specific mappings here only when needed.
