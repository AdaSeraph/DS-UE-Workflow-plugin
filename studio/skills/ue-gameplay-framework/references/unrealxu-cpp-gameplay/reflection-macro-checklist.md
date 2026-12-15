> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-cpp-gameplay/references/reflection-macro-checklist.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Reflection Macro Checklist

## Class/Struct
- `UCLASS()` / `USTRUCT(BlueprintType)` / `UENUM(BlueprintType)` as needed.
- `GENERATED_BODY()` present and correctly scoped.

## Properties
- Choose `EditDefaultsOnly` vs `EditAnywhere` deliberately.
- Add `BlueprintReadOnly` or `BlueprintReadWrite` intentionally.
- Add metadata (`ClampMin`, `AllowPrivateAccess`, etc.) only when justified.

## Functions
- Use `BlueprintCallable` for actions.
- Use `BlueprintPure` for read-only queries.
- Use explicit `Category` naming.

## Networking
- Mark RPC with `Server/Client/NetMulticast` and reliability intentionally.
- Add validation/authority checks in implementation path.
