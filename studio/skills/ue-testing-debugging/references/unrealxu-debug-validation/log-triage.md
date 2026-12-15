> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-debug-validation/references/log-triage.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Log Triage Guide

## Input Sources
- `Saved/Logs/*.log`
- Unreal Output Log panel export

## Priority
1. `Error`
2. `Warning`
3. Category-specific anomalies (Blueprint, Net, Asset)

## Rule
- Capture timestamp + category + message.
- Correlate first meaningful error with user action timeline.
- Ignore repeated derivative spam after root failure is identified.
