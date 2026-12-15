---
name: security-audit
description: Security audit — save tampering, cheat vectors, network exploits, data exposure, input validation. Before public or multiplayer release.
user-invocable: true
metadata:
  argument-hint: '[full | network | save | input | quick]'
  allowed-tools: Read, Glob, Grep, Write, Agent, Bash(bash "*/.claude/skills/security-audit/../../hooks/yaml-helper.sh" resolve_config *)
  model: sonnet
  portability: studio
  source-format: claude-code-skill
  source-path: .claude/skills/security-audit/SKILL.md
---

> **DSH invocation:** `/security-audit [full | network | save | input | quick]`

> **DSH preflight — run this before continuing.** DSH does not execute Claude Code's shell preludes when a skill loads. Run the command below with the shell tool and use its output wherever this skill refers to resolved values.
>
> ```bash
> bash "$DSH_UE_STUDIO_ROOT/hooks/yaml-helper.sh" resolve_config --keys automation,workflow
> ```

**Automation mode**: Resolve `modes.automation` (`project.local.yaml` →
`project.yaml` → default `collaborative`). Every `AskUserQuestion` call and
every file write follows `<STUDIO>/docs/automation-modes.md`
(collaborative asks always · guided major-only · autonomous logs and proceeds;
`automation_always_ask` categories always prompt).

**`workflow`** (resolved above) decides only what Phase 7 tells you about the
release gate: at `standard` and `full` it requires this report; at `minimal` it
does not. The audit itself runs the same at every tier.

# Security Audit

Security is not optional for any shipped game. Even single-player games have
save tampering vectors. Multiplayer games have cheat surfaces, data exposure
risks, and denial-of-service potential. This skill systematically audits the
codebase for the most common game security failures and produces a prioritised
remediation plan.

**Run this skill:**
- Before any public release (required for the Polish → Release gate at `workflow: standard` and `full`)
- Before enabling any online/multiplayer feature
- After implementing any system that reads from disk or network
- When a security-related bug is reported

**Output:** `production/security/security-audit-[date]-[scope].md` — the scope
in the name keeps a same-day `quick` or `save` run from overwriting the `full`
report the release gate reads.

---

## Phase 1: Parse Arguments and Scope

**Modes:**
- `full` — all categories (recommended before release)
- `network` — network/multiplayer only
- `save` — save file and serialization only
- `input` — input validation and injection only
- `quick` — high-severity checks only (fastest, for iterative use)
- No argument — run `full`

Read `project.yaml` to determine the following, falling back to `<STUDIO>/docs/technical-preferences.md` for engine/language/platforms when a key is absent or empty:
- `engine.name` and `engine.language` — **load-bearing: they select the Phase 3
  pattern set, and an engine with no sourced set for a category makes that
  category `NOT ASSESSED`.** If `engine.name` is absent or empty, say so in the
  report and treat every grep category as `NOT ASSESSED`; do not assume a
  pattern set because it is the one written out in full
- `platform.targets` (affects which attack surfaces apply)
- `platform.multiplayer` and `platform.online` — whether multiplayer/networking is
  in scope. `technical-preferences.md` has no equivalent fields, so the legacy
  fallback cannot supply them.

  > **ABSENT DOES NOT MEAN `false`.** These keys have a reader —
  > this skill — and **no writer in the setup flow**: neither
  > `/setup-engine` nor `/start` emits a `platform:` block, and only `/settings`
  > sets them, when someone runs it, so on most CCGS projects both keys are
  > absent. Defaulting them to `false` would skip **Category 2 (Network and
  > Multiplayer Security) on every project, genuinely multiplayer ones
  > included** — a security category failing open on a value nothing sets.
  >
  > When either key is absent or empty: **do not assume single-player, and do not
  > skip Category 2.** First derive it — Category 2's scope check (grep
  > `<UPROJECT>` and every `Build.cs` for `OnlineSubsystem`, `OnlineServices`,
  > `EOSSDK`, `Sockets`, `Networking`, and the code root for
  > `UFUNCTION(Server|Client|NetMulticast)`) is evidence either way; state what it
  > found. Only if it is inconclusive, ask the user whether the game has
  > multiplayer or online features. If you cannot ask, run Category 2 anyway and mark it
  > `NOT ASSESSED — multiplayer scope unconfirmed (platform.multiplayer unset —
  > set it with /settings)`, which makes `CLEAR TO SHIP` unreachable per Phase 5.
  > While the scope is unconfirmed, rate severity as for a multiplayer game — an
  > open HIGH is then DO NOT SHIP — and say in the report that the rating assumed
  > multiplayer, as `security-engineer` does.
  > Over-scanning a single-player game costs a few minutes; under-scanning a
  > multiplayer one ships the category unrun.
  >
  > Set them explicitly with `/settings platform.multiplayer=true` (they are
  > project-wide, so `--local` is refused). Recording it in `project.yaml` is the
  > fix; this rule is the guard for until someone does.

---

## Phase 2: Spawn Security Engineer

Spawn `security-engineer` via `Agent` — the audit is its job, so do not run the
categories in this session instead. If it cannot be spawned, say why, run the
scan here, and let the report's **Audited by** line say so.

**Send this fixed brief template.** Fill only the `{…}` slots, from
`project.yaml` (else technical preferences), the code root resolved per
`<STUDIO>/docs/code-root-resolution.md`, and the Phase 3 text copied as written.
Add nothing else: no view on the game's type, no expected severity, no opinion
on any finding — a sentence of your own is where a pre-rating gets in.

```text
Run a security audit of this project for /security-audit.

Scope: {full | network | save | input | quick}
Engine: {engine.name} {engine.version}, language {engine.language}
platform.multiplayer: {true | false | unset}    platform.online: {true | false | unset}    Phase 1 answer: {multiplayer | single-player | not asked}
Category 2 scope check: {what the .uproject / Build.cs / UFUNCTION(Server|Client|NetMulticast) grep found}
Code root: {the resolved code root, or "unresolved"}
Also scan: {Config/, Plugins/ and Content/ data assets that exist, or "none"}
Categories to run, with their checks and grep patterns:
{each Phase 3 category this scope runs, copied as written}
No pattern confirmed for the pinned version: {categories, or "none"} — report each NOT ASSESSED; never call it reviewed, verified safe or passed
Patterns UNVERIFIED FOR {engine.version}: {patterns, or "none"} — report them next to their category result
Knowledge skills: {the Phase 3 list} — read $DSH_UE_STUDIO_ROOT/skills/ue-anti-cheat-surface/SKILL.md first
Skipped, with reason: {e.g. "Category 2 — platform.multiplayer and platform.online are false", or "none"}
Report: production/security/security-audit-{date}-{scope}.md — return the report as text; /security-audit writes the file after asking

Severity (rate every finding yourself, against this table only):
- CRITICAL: Remote code execution, data breach, or trivially-exploitable cheat that breaks multiplayer integrity
- HIGH: Save tampering that bypasses progression, credential exposure, or server-side authority bypass
- MEDIUM: Client-side cheat enablement, information disclosure, or input validation gap with limited impact
- LOW: Defence-in-depth improvement — hardening that reduces attack surface but no direct exploit exists
Nothing in this brief sets or suggests a severity. The game's type never lowers a rating: a single-player game is rated on the same table. The one adjustment is upward — when the game is multiplayer, or its scope is unconfirmed (unset and not answered), a HIGH counts as CRITICAL; say so where it applies.
Report each finding as SEC-NNN with category, file:line, description, attack scenario, remediation and effort, grouped by severity.
```

The template carries the rating rule, so there is nothing to restate: the
table already rates save tampering that bypasses progression HIGH, the agent
rates each finding against it, and Phase 5 applies the multiplayer rule to the
recommendation.

If the code root is unresolved, do not pass a guessed one: every category that
scans code is `NOT ASSESSED — code root unresolved`, and the report says so. An
empty code root is the insufficient-implementation case in Phase 5, and each
category that scans code reads `NOT ASSESSED — no source under <root>`, not zero
findings. Neither is ever reported clean.

The security-engineer runs the audit across 7 categories (see Phase 3). Collect their full findings before proceeding.

Have the agent read `<STUDIO>/skills/ue-anti-cheat-surface/SKILL.md` first — it carries this project's
UE attack-surface model and trust-boundary rules, and is the knowledge source for Categories 2, 5, and 7.
Note its `engine: UNVERIFIED` marker: engine-API assertions taken from it must be confirmed via
`/learn-engine-api` before they become findings.

---

## Phase 3: Audit Categories

The security-engineer evaluates each of the following. Skip categories not
applicable to the project scope, and name each skipped category and why in the
Executive Summary (`Category 2 — skipped: platform.multiplayer and
platform.online are false`).

### Unreal pattern sets — read this before any Category below

A zero-hit scan renders this report clean, "the most dangerous possible failure
for a security audit". That warning was earned twice — along the **version**
axis (an API renamed between versions) and along the **engine** axis (pattern
lists written for another engine).

The grep patterns in Categories 1–7 are Unreal / C++ and were **verified against
UE 5.8.1 engine source** by the project these patterns came from. That is evidence
for 5.8.1, not for whatever this project pins. Before relying on a pattern,
confirm it for the pinned version — against `<STUDIO>/engine-reference/unreal/` or the
engine headers via `/learn-engine-api`. A pattern you could not confirm is
reported as `UNVERIFIED FOR <pinned version>` next to its category result: never
silently used, never silently dropped. A category left with **no** confirmable
pattern is **`NOT ASSESSED`** (Phase 5) — do not fill it from training data.

Search the code root, `Config/`, and `Plugins/`. If a pattern returns zero hits,
that is a **finding to explain**, not a pass: confirm the subsystem genuinely is
not used before recording "not applicable".

**Knowledge skills.** Pass these to the security-engineer and print the line
`Knowledge skills: <list>` (or `Knowledge skills: none matched`), per
`<STUDIO>/docs/ue-skill-map.md`:
`/ue-anti-cheat-surface` (Categories 2, 5, 7 — mind its `engine: UNVERIFIED`
marker), `/ue-save-game-system` (Category 1), and `/ue-common-user-online` when
the game has login or online sessions.

### Category 1: Save File and Serialization Security
- Are loaded `USaveGame` objects validated before their values are used? (no blind trust)
- Is the slot name built from player-supplied text? (`SaveGameToSlot(Obj, UserText, 0)` → path traversal via `../`)
- Is there a tamper check? UE writes save slots **unencrypted and unsigned** by default — `FGenericSaveGameSystem` dumps the raw `TArray<uint8>` to `Saved/SaveGames/<Slot>.sav`
- Are numeric fields from the save bounds-checked before being applied to attributes/currency/progression?
- Do custom `Serialize(FArchive& Ar)` overrides handle a truncated or reordered archive without UB?
- Is `Ar.IsLoading()` versioned, so an old/forged save cannot skip fields?

Grep patterns:
- `USaveGame`, `ULocalPlayerSaveGame` — every subclass is an attack surface
- `SaveGameToSlot`, `LoadGameFromSlot`, `SaveGameToMemory`, `LoadGameFromMemory`, `AsyncSaveGameToSlot`, `DoesSaveGameExist` (`UGameplayStatics`, `Kismet/GameplayStatics.h`)
- `ISaveGameSystem`, `SaveGameSystem` — custom backends bypass the `UGameplayStatics` checks
- `virtual void Serialize(FArchive`, `Ar <<`, `FMemoryReader`, `FObjectAndNameAsStringProxyArchive`
- `FFileHelper::LoadFileToArray`, `SaveStringToFile`, `IFileManager::Get()`

Cross-reference `<STUDIO>/skills/ue-save-game-system/SKILL.md` for this project's intended save architecture, and `references/anti-tamper-hardening.md` for the UE hardening patterns.

### Category 2: Network and Multiplayer Security
**Scope check first:** grep `<UPROJECT>` and `Source/**/**.Build.cs` for `OnlineSubsystem`, `OnlineServices`, `EOSSDK`, `Sockets`, `Networking`. If none are present and no `UFUNCTION(Server|Client|NetMulticast)` exists outside engine plugins, record **"Category 2 — not applicable, single-player scope"** with the evidence, and move on. `NetworkPrediction` alone does **not** mean multiplayer — Mover depends on it.

If networked:
- Does every `UFUNCTION(Server, ...)` carry `WithValidation` and a real `*_Validate` body? A `_Validate` that just `return true;` is a **HIGH** finding — it is the documented hook for rejecting malicious input (see `Character.h` `ServerMove_Validate` for the engine's own pattern)
- Is `HasAuthority()` / `GetLocalRole() == ROLE_Authority` checked before any state mutation that matters?
- Are gameplay-critical attributes replicated server→client only, never trusted client→server?
- Are `GetLifetimeReplicatedProps` entries using `COND_OwnerOnly` / `DOREPLIFETIME_CONDITION` where the data is private to one player? (leaking other players' state enables wallhacks)
- Are GAS abilities server-authoritative — is `GetOwningActorFromActorInfo()->HasAuthority()` gating effect application, and are predicted abilities correctly using prediction keys rather than trusting the client's outcome?
- Are string/array parameters on RPCs length-capped before use?
- **Intent vs outcome**: does any `Server` RPC accept an already-computed *result* (a damage number, a
  final position, a final attribute value) rather than an *intent* (target id, input, timestamp)?
  Accepting a result is a **CRITICAL** finding — the server never independently computes the value, so
  a forged one is undetectable by construction
- **Semantic validation**: `_Validate` checks format; does `_Implementation` also check *eligibility*
  (cooldown actually elapsed, target within plausible range, state machine permits it)? A missing
  second layer is the most commonly skipped one — client-timed cooldowns make rapid-fire free
- **Mover trust boundary**: with `NetworkPrediction`, the server's truth is the **input stream**, not
  reported transforms. Flag any path that writes pawn position outside that stream. Mover-based pawns
  typically call `SetReplicateMovement(false)` in their constructor because NetworkPrediction
  self-manages replication — where that is the case, a stray `SetActorLocation` has no competing
  authority to correct it. Grep the project's pawns to confirm which model is in force

Grep for: `UFUNCTION(Server`, `UFUNCTION(Client`, `UFUNCTION(NetMulticast`, `WithValidation`, `_Validate`, `HasAuthority`, `ROLE_Authority`, `GetLifetimeReplicatedProps`, `DOREPLIFETIME`, `Reliable`.

Flag every `Server` RPC marked `Reliable` that carries variable-size data — reliable buffer overflow disconnects the client and is a cheap DoS.

### Category 3: Input Validation
- Are player-supplied strings (character names, save slots, chat, console input) used in file paths or logs unsanitised?
- Are `Exec` console commands reachable in Shipping? `UFUNCTION(Exec)` is compiled out only if explicitly guarded — check for `WITH_EDITOR` / `!UE_BUILD_SHIPPING` around cheat-adjacent exec functions
- Is `UCheatManager` (or a subclass) still wired up in Shipping builds?
- Are numeric inputs from UMG text fields bounds-checked before reaching gameplay?

Grep for: `UFUNCTION(Exec`, `CheatManager`, `ConsoleCommand`, `IConsoleManager`, `FAutoConsoleVariable`, `GetText()`, `GetSelectedOption`, `FCString::Atoi`, `FCString::Atof`.

### Category 4: Data Exposure
- Are any API keys, credentials, or secrets hardcoded in `Source/`, `Config/*.ini`, or `.uasset` string fields?
- Are `Config/DefaultGame.ini` / `DefaultEngine.ini` entries with secrets committed? (`.ini` ships in the packaged build in plaintext)
- Is verbose logging compiled out of Shipping? `UE_LOG` at `Verbose`/`VeryVerbose` is stripped by default, but `Warning`/`Error` with player data is not
- Are debug-draw calls (`DrawDebug*`) gated? They are compiled out in Shipping via `ENABLE_DRAW_DEBUG`, but a custom wrapper can defeat that

Grep case-insensitively across `Source/` and `Config/` for: `api[_-]?key`, `secret`,
`password`, `token`, `private[_-]?key`, `sk_live`, `BEGIN PRIVATE KEY`,
`Authorization`; plus `UE_LOG(.*Warning`, `UE_LOG(.*Error`, `DrawDebug`,
`GEngine->AddOnScreenDebugMessage`.

### Category 5: Cheat and Anti-Tamper Vectors
- Are progression/currency/unlock flags stored in a plain `USaveGame` field where a hex editor reaches them in seconds?
- Are gameplay-critical values (health, damage, currency) computed in Blueprint where they sit in predictable heap layout, or held as raw `float` UPROPERTY? (trivial for Cheat Engine)
- For GAS: are `UAttributeSet` values clamped in `PreAttributeChange`/`PostGameplayEffectExecute`, so an out-of-range write cannot cascade?
- Are any "has paid / has DLC / has achievement" flags decided client-side?

**Honest scoping:** with no server, client-side anti-cheat is unenforceable — a determined local attacker always wins. For a single-player title the goal is **raising the cost of casual save editing and keeping cheats from corrupting state**, not preventing them. Do not file CRITICAL findings for local memory editing in a single-player game; file them for anything that (a) reaches a backend, (b) affects other players, or (c) can corrupt a save into an unloadable state.

See `references/anti-tamper-hardening.md` for what is worth doing at each scope tier.

### Category 6: Dependency and Supply Chain
- List every entry under `Plugins/` and every `"Name"` in `<UPROJECT>`'s plugin list — separate **Epic-shipped** from **third-party**
- For third-party plugins: is the source vendored and reviewed, or a binary `.dll`/`.lib` drop?
- Do any `Build.cs` files add `PublicAdditionalLibraries` / `PublicDelayLoadDLLs` pointing at unvendored binaries?
- Are `ThirdParty/` sources pinned to a known version with a recorded upstream?

Glob for: `Plugins/**/*.uplugin`, `Source/**/*.Build.cs`, `**/ThirdParty/**`. Grep `Build.cs` for `PublicAdditionalLibraries`, `PublicDelayLoadDLLs`, `RuntimeDependencies`.

Cross-reference `<STUDIO>/skills/ue-thirdparty-library/SKILL.md` for this project's vendoring rules.

### Category 7: Packaged Build and Reflection Surface

Categories 1–6 audit **source**. This one audits what the **shipped artifact** hands over —
a surface UE creates by design and that no amount of source review reveals.
Knowledge source: `<STUDIO>/skills/ue-anti-cheat-surface/SKILL.md` (read it before running this category).

**Reflection surface** — `GObjects` (`FUObjectArray`) and `GNames` (`FNamePool`) exist in every
build because the engine needs them. Tools that walk them (`Dumper-7`, `UnrealFinderTool`, `UE4SS`)
reconstruct class names, member names, types, and offsets from a Shipping binary.

- Which gameplay-critical values are `UPROPERTY`? Each is addressable **by name** in a shipped build.
  Obscure naming buys nothing — record this as a design fact, not a finding to "fix"
- How many `UFUNCTION(BlueprintCallable)` exist on gameplay classes? Every one is an entry point for a
  reflection-driven modloader (`UE4SS` calls arbitrary `UFUNCTION`s). Flag any that mutate
  currency / progression / attributes **and** are callable without server authority
- Are there plain (non-`UPROPERTY`) PODs holding sensitive values? That is the one cheap mitigation —
  but confirm none of them are `UObject*` (unreferenced `UObject*` = GC collection → crash;
  see `ue-cpp-foundations`)

**Packaged artifact surface** — the `.pak` and its encryption:

- Is packaging encryption enabled at all (`Config/DefaultCrypto.ini`, Project Settings → Packaging → Encryption)?
- **If enabled, verify nobody has treated it as a security boundary.** The AES key ships inside the
  binary — it must, or the game cannot decrypt its own content. `FModel` / `UModel` / `repak` take the
  key first, then unpack. Encryption is a **delay**, not a control
- **HIGH finding**: any economy formula, drop table, unreleased-content spoiler, or anti-cheat
  criterion whose confidentiality depends on the pak being encrypted
- Does the packaged build ship `.pdb`, editor-only content, or `Saved/`/`Intermediate/` leftovers?

Grep/glob for: `UPROPERTY` on attribute/currency/progression classes; `BlueprintCallable` combined with
`HasAuthority` absence; `Config/DefaultCrypto.ini`; `bEncryptPak`, `bEncryptIndex`, `bEncryptAssets`,
`bEncryptIniFiles` in `Config/*.ini`; `*.pdb` and `Saved/` in the staging manifest.

> **Verify before asserting (5.8).** The exact encryption config key names and the Shipping-build
> console/cheat-manager gating macros changed more than once across 5.x. Do **not** carry the key
> names above into a finding without confirming them against the engine source via `/learn-engine-api`
> and against what `Config/` actually generates. Blog-sourced key names are the classic false finding here.

---

## Phase 4: Classify Findings

For each finding, assign:

**Severity:**
| Level | Definition |
|-------|-----------|
| **CRITICAL** | Remote code execution, data breach, or trivially-exploitable cheat that breaks multiplayer integrity |
| **HIGH** | Save tampering that bypasses progression, credential exposure, or server-side authority bypass |
| **MEDIUM** | Client-side cheat enablement, information disclosure, or input validation gap with limited impact |
| **LOW** | Defence-in-depth improvement — hardening that reduces attack surface but no direct exploit exists |

**Status:** Open / Accepted Risk / Out of Scope

---

## Phase 5: Generate Report

```markdown
# Security Audit Report

**Date**: [date]
**Scope**: [full | network | save | input | quick]
**Engine**: [engine + version]
**Audited by**: [security-engineer via /security-audit | this session — security-engineer not spawned: reason]
**Files scanned**: [N source files, N config files]

---

## Executive Summary

| Severity | Count | Must Fix Before Release |
|----------|-------|------------------------|
| CRITICAL | [N] | Yes — all |
| HIGH | [N] | Yes — all |
| MEDIUM | [N] | Recommended |
| LOW | [N] | Optional |

**Release recommendation**: [NOT ASSESSED — INSUFFICIENT IMPLEMENTATION / CLEAR TO SHIP / FIX BEFORE SHIPPING / DO NOT SHIP]

Choose it by the open findings, first match wins:
- **DO NOT SHIP** — any open CRITICAL finding (in a multiplayer game, any open HIGH
  counts as CRITICAL)
- **FIX BEFORE SHIPPING** — open HIGH findings and no CRITICAL; the Polish → Release
  gate needs zero open HIGH (at `standard` and `full`)
- **NOT ASSESSED** — per the rule below, when the scan could not cover the surface.
  It ranks below both failure values — a known finding is more actionable than an
  unscanned category, and still has to be fixed — and above CLEAR TO SHIP
- **CLEAR TO SHIP** — no open CRITICAL or HIGH (MEDIUM and LOW may remain)

> **`NOT ASSESSED` is required when there was not enough implemented surface to
> audit**, or when the API names for the pinned engine version could not be
> confirmed — **in place of CLEAR TO SHIP, never of a failure value.** An open
> CRITICAL or HIGH still decides the recommendation (first match above): a run
> with an unscanned category and an open HIGH is FIX BEFORE SHIPPING, and names
> the unscanned category beside it. A zero-finding scan over two files of source is not a clean bill of
> health, and `CLEAR TO SHIP` must never be reachable by having nothing to look
> at. Name what was missing and which skill produces it.
>
> **The version axis is part of that rule, not a separate one.** If Phase 3
> left a category with no pattern confirmed for the pinned engine version,
> that category is `NOT ASSESSED` — state it by name in the
> Executive Summary, and **`CLEAR TO SHIP` is unreachable for the run**. Report
> `NOT ASSESSED — <category> has no pattern confirmed for the pinned engine version` instead.
> The release recommendation is still the first match above, so it is NOT
> ASSESSED only where the run would otherwise have been CLEAR TO SHIP. Never
> report the category as reviewed by other means: files it covers may still be
> read for another category, and a finding that read turns up is reported, but
> the category stays NOT ASSESSED — never "reviewed", "verified safe" or passed.
> A scan that could not look is not a scan that found nothing, and only the
> report can tell the reader which of the two happened.

---

## CRITICAL Findings

### SEC-001: [Title]
**Category**: [Save / Network / Input / Data / Cheat / Dependency]
**File**: `[path]` line [N]
**Description**: [What the vulnerability is]
**Attack scenario**: [How a malicious user would exploit it]
**Remediation**: [Specific code change or pattern to apply]
**Effort**: [Low / Medium / High]

[repeat per finding]

---

## HIGH Findings

[same format]

---

## MEDIUM Findings

[same format]

---

## LOW Findings

[same format]

---

## Accepted Risk

[Any findings explicitly accepted by the team with rationale]

---

## Dependency Inventory

| Plugin / Library | Version | Source | Known CVEs |
|-----------------|---------|--------|------------|
| [name] | [version] | [source] | [none / CVE-XXXX-NNNN] |

---

## Remediation Priority Order

1. [SEC-NNN] — [1-line description] — Est. effort: [Low/Medium/High]
2. ...

---

## Re-Audit Trigger

Run `/security-audit` again after remediating any CRITICAL or HIGH findings.
At `workflow: standard` and `full`, the Polish → Release gate requires this report with no open CRITICAL or HIGH items.
```

---

## Phase 6: Write Report

Present the report summary (executive summary + CRITICAL/HIGH findings only) in conversation.

Ask: "May I write the full security audit report to `production/security/security-audit-[date]-[scope].md`?"

Write only after approval.

---

## Phase 7: Gate Integration

This report is a required artifact for the **Polish → Release gate** at `workflow: standard` and `full`; the `minimal` gate drops it with everything but smoke and S1 bugs. Say which applies to this project, from the `workflow` resolved above.

After remediating findings, re-run: `/security-audit quick` to confirm CRITICAL/HIGH items are resolved before running `/gate-check release`.

Branch on the release recommendation, not on the finding counts alone:

If it is **DO NOT SHIP** (an open CRITICAL, or an open HIGH in a multiplayer game):
> "⛔ CRITICAL security findings must be resolved before any public release. Do not proceed to `/launch-checklist` until these are addressed."

If it is **FIX BEFORE SHIPPING** (open HIGH findings, no CRITICAL, single-player):
> At `workflow: standard`/`full`: "⚠️ [N] HIGH finding(s) are open. The Polish → Release gate's security audit item requires none — fix them and re-run `/security-audit quick` before `/gate-check release`."
>
> At `minimal`: "⚠️ [N] HIGH finding(s) are open — fix them and re-run `/security-audit quick` before you ship. The `minimal` release gate does not read this report; the open HIGH still makes the recommendation FIX BEFORE SHIPPING."

If it is **NOT ASSESSED**:
> "Security audit NOT ASSESSED — [each category not assessed, and why]. The report is
> written. [At `workflow: standard`/`full`:] `/gate-check release` will report its
> security item NOT ASSESSED until [the missing input] is supplied and the audit
> re-run. [At `minimal`:] The `minimal` release gate does not read this report,
> but those categories stay unscanned until [the missing input] is supplied."
>
> Name the missing input for each category: `engine.name`, the code root, the
> multiplayer scope (`/settings platform.multiplayer=…`), or — for a category the
> Phase 3 left with no pattern confirmed for the pinned version — that pattern's
> confirmation against `<STUDIO>/engine-reference/unreal/` or the engine headers
> (`/learn-engine-api`, Phase 3), naming that category.

If it is **CLEAR TO SHIP**:
> "✅ No blocking security findings. Report written to `production/security/`. Include this path when running `/gate-check release`."

---

## Collaborative Protocol

- **Never assume a pattern is safe** — flag it and let the user decide
- **Accepted risk is a valid outcome** — some LOW findings are acceptable trade-offs for a solo team; document the decision
- **Multiplayer games have a higher bar** — any HIGH finding in a multiplayer context should be treated as CRITICAL
- **This is not a penetration test** — this audit covers common patterns; a real pentest by a human security professional is recommended before any competitive or monetised multiplayer launch
