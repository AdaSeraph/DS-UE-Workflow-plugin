> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/ue5-architecture/references/build-cs-patterns.md` @ `c21bb87` (MIT, © 2026 UnrealXu). Record: `<STUDIO>/engine-reference/unreal/ue-ecosystem-merge.md`. **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass `validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. Run `<STUDIO>/tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the pinned engine before relying on an anchor. Not in the code-pipeline Loading Table. Precedence and sibling mapping: `overview.md` in this folder.

# Build.cs Patterns (UE5.6-UE5.8)

## Runtime Module Pattern
```csharp
PublicDependencyModuleNames.AddRange(new string[] {
  "Core", "CoreUObject", "Engine"
});
PrivateDependencyModuleNames.AddRange(new string[] {
  "Slate", "SlateCore", "UMG"
});
```

## Editor Module Pattern
```csharp
PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine" });
PrivateDependencyModuleNames.AddRange(new string[] {
  "UnrealEd", "AssetTools", "Slate", "SlateCore"
});
```

## Dependency Decision Rules
- Put a module in `PublicDependencyModuleNames` only when public headers include its types.
- Prefer private dependencies for implementation-only usage.
- Remove unused dependencies after refactor to reduce compile and link overhead.
