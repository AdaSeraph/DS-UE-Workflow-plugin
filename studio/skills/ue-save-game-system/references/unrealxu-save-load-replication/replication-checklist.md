> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-save-load-replication/references/replication-checklist.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Replication Checklist

## Core
- Mark replicated properties explicitly.
- Implement `GetLifetimeReplicatedProps`.
- Use `ReplicatedUsing` + `OnRep_...` for client-side refresh.

## RPC
- Expose client request function.
- Route to `Server, Reliable` RPC.
- Re-validate server-side before mutation.

## Common Failures
- Missing authority checks.
- RepNotify not firing due to unchanged values.
- Mutable state changed only on client.
