# /dev-story — Phase 4.5: Implementation Plan & Single Approval

> Part of `/dev-story`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## Phase 4.5: Implementation Plan & Single Approval

**Code stories get exactly one approval — on the plan, not per file.**
Skip this phase only for Type: Config/Data stories; their approval remains the
direct "may I change these values" confirmation.

1. **Check for an existing plan**: `production/epics/[epic-slug]/[story-id].plan.md`
   with `Status: Approved` and a matching Manifest Version → reuse it, go to Phase 5.
2. **Spawn `lead-programmer`** via `Agent` to author the plan. Brief with paths:
   story, TR-ID, governing ADR, control manifest, the selected knowledge skills, and `project.yaml` (`engine.*`, `commands.*`). The
   plan format lives in the agent definition (Class & File Plan, Module
   Dependencies, Data Flow & Contracts, **Engine API Verification List**, Test
   Plan, Out of Scope Guard, Risks). PENDING API verifications that gate the
   design are cleared now — against engine source, via `unreal-specialist` —
   not discovered at build time.
2.5. **Skill coverage check (plan §5)**: the lead first matches the story's domains
   against the Domain→Skill Loading Table in `<STUDIO>/docs/code-pipeline.md`.
   **For any domain the table does not cover**, run `/skill-hunt <domain description>`
   in resolve mode — **查询与对比，不落盘**. Record the outcome as one line per gap
   in plan §5:

   ```
   外部候选：<owner/repo/skill>（confidence 0.xx，安装量 N，来源 <org>）
             — 状态：已覆盖 / 建议吸收 / 未吸收
   ```

   The point: a skill-library gap now arrives **with candidates attached**, at plan
   time, instead of being discovered mid-implementation. Absorption is decided in
   the same approval exchange as the plan — **no extra approval round**.
   If `/skill-hunt` reports `COVERED`, that is also worth one line: it proves the
   gap was checked, not skipped.

3. **Present for approval** via `ask_user_question`. The plan is a **major**
   decision under `<STUDIO>/docs/automation-modes.md`: `collaborative` and
   `guided` ask; `autonomous` records it in the run journal with
   `"verdict":"auto"` and proceeds — and says so in the Phase 7 summary.
   - Prompt: compact plan summary — files (new/modified), Build.cs changes,
     GAS surface, API verification status, test plan, plus every open question
     from the plan's Risks section (batched into the same exchange). Include the
     §5 external-skill line(s) if any gap was found — the user approves plan and
     absorption together.
   - Options: `[A] Approve plan — implement autonomously (Recommended)`,
     `[B] Adjust — I'll give feedback`, `[C] Stop here`
4. On approval: set the plan `Status: Approved [date]`; add
   `Plan: [plan-path] (approved [date])` to the story header. From here through
   Phase 5.5, per-file write permission is NOT requested — the plan is the
   contract. Out-of-plan files, plan amendments, and any design-doc (GDD/ADR/UX)
   edit still stop for the user.

   **Record the approval in the run journal** — this is what lets a resumed session
   skip re-asking (`<STUDIO>/docs/run-journal.md` §1):

   ```bash
   mkdir -p production/runs && printf '%s\n' \
    "{\"ts\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"run\":\"<STORY-ID>\",\"phase\":\"PLAN\",\"event\":\"approval\",\"verdict\":\"approved\",\"artifact\":\"<plan-path>\"}" \
    >> "production/runs/<STORY-ID>.run.jsonl"
   ```
