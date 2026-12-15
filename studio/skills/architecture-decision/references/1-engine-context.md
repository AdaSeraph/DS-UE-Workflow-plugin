# /architecture-decision — Step 1: Load Engine Context

> Part of `/architecture-decision`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## 1. Load Engine Context (ALWAYS FIRST)

Before doing anything else, establish the engine environment:

1. Read `<STUDIO>/engine-reference/[engine]/VERSION.md` to get:
   - Engine name and version
   - LLM knowledge cutoff date
   - Post-cutoff version risk levels (LOW / MEDIUM / HIGH)

2. Identify the **domain** of this architecture decision from the title or
   user description. Common domains: Physics, Rendering, UI, Audio, Navigation,
   Animation, Networking, Core, Input, Scripting.

3. Read the corresponding module reference if it exists:
   `<STUDIO>/engine-reference/[engine]/modules/[domain].md`

4. Read `<STUDIO>/engine-reference/[engine]/breaking-changes.md` — flag any
   changes in the relevant domain that post-date the LLM's training cutoff.

5. Read `<STUDIO>/engine-reference/[engine]/deprecated-apis.md` — flag any APIs
   in the relevant domain that should not be used.

6. **Display a knowledge gap warning** before proceeding if the domain carries
   MEDIUM or HIGH risk:

   ```
   ⚠️  ENGINE KNOWLEDGE GAP WARNING
   Engine: [name + version]
   Domain: [domain]
   Risk Level: HIGH — This version is post-LLM-cutoff.

   Key changes verified from engine-reference docs:
   - [Change 1 relevant to this domain]
   - [Change 2]

   This ADR will be cross-referenced against the engine reference library.
   Proceed with verified information only — do NOT rely solely on training data.
   ```

   If no engine has been configured yet, prompt: "No engine is configured.
   Run `/setup-engine` first, or tell me which engine you are using."

7. **Source verification gate (HIGH-risk options)** — when the machine has the
   engine source on disk (resolved per `/learn-engine-api doctor`; pinned in the
   gitignored `<STUDIO>/engine-reference/unreal/engine-path.local`).
   Any option whose viability depends on post-cutoff or experimental engine APIs
   must have its API surface **verified against the engine headers** before the
   ADR can move to `Accepted`:
   - Verify via `unreal-specialist` (Source Verification Protocol) or
     `/learn-engine-api learn <engine-path> <plugin-or-class>`
   - Record in the ADR's Engine Compatibility table: APIs verified, header
     paths, verification date
   - Web docs and release notes are context, not evidence — headers are evidence.
   An ADR whose HIGH-risk option was not source-verified stays `Proposed`, which
   blocks dependent stories by design. **No engine source on this machine** is
   not a pass: record `NOT ASSESSED — no engine source` in the Engine
   Compatibility table and leave the ADR `Proposed`.

8. **UE candidate rule** — every option must name its concrete UE mechanism:
   engine built-in subsystem vs. engine plugin vs. third-party vs. custom code.
   "Build our own X" may only appear alongside the engine-native X (GAS, Mover,
   StateTree, Mass, CommonUI, PoseSearch, SmartObjects...), with the delta
   justified. Check `<UPROJECT>` — a plugin already enabled is a
   cheaper bet than a new dependency.

---
