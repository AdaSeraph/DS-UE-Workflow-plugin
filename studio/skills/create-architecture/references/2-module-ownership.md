# /create-architecture — Phase 2: Module Ownership Map

> Part of `/create-architecture`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## Phase 2: Module Ownership Map

For each module defined in Phase 1, define ownership:

- **Owns**: what data and state this module is solely responsible for
- **Exposes**: what other modules may read or call
- **Consumes**: what it reads from other modules
- **Engine APIs used**: which specific engine classes/nodes/signals this module
  calls directly (with version and risk level noted)

Format as a table per layer, then as an ASCII dependency diagram.

**Engine awareness check**: For every engine API listed, verify against the
relevant module reference doc. If an API is post-cutoff, flag it:

```
⚠️  [UClassName::Method()] — Unreal 5.8 (post-cutoff, HIGH risk)
    Verified against: "$DSH_UE_STUDIO_ROOT/engine-reference/unreal/modules/"[domain].md
    (or the real header via /learn-engine-api — source beats the cache)
    Behaviour confirmed: [yes / NEEDS VERIFICATION]
```

Get user approval on the ownership map, then record it in
`production/session-state/active.md`; it is written at Phase 7.

---
