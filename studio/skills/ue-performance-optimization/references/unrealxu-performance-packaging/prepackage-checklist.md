> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-performance-packaging/references/prepackage-checklist.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Prepackage Checklist (UE5.6-UE5.8)

## Project Settings
- Default map and game mode are correct.
- Target platforms and RHI options are intentional.
- Required plugins are enabled and compatible.

## Content Health
- No missing or invalid asset references.
- Redirectors fixed in content folders.
- Large assets reviewed for cook/package impact.

## Build Health
- Clean Development build succeeds.
- Shipping build config validates.
- Packaging log has no unresolved errors.

## Runtime Smoke Test
- Launch packaged build.
- Verify core gameplay loop, save/load, and UI navigation.
