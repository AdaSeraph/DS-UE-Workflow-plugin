# /setup-engine — Section 2: Guided Setup (Project Shape and Language)

> Part of `/setup-engine`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## 2. Guided Setup (Project Shape and Language)

### Check for existing game concept
Read the design artifact for the resolved tier (see **Tier awareness** above), by
section: find the headings you need with the Grep tool (pattern `^#`, content
mode) and Read those ranges with offset and limit:
- **`standard` / `full`**: read `design/gdd/game-concept.md` if it exists —
  extract genre, scope, platform targets, art style, team size.
- **`minimal`**: read `design/game-brief.md` if it exists — extract genre,
  scope, platform, and art direction from its fields. Its absence is **expected**
  at `minimal` (the brief is authored *after* engine setup in the minimal path), so
  do not treat a missing brief as a gap — proceed straight to the questions below.
- If no concept **or** brief exists, inform the user:
  > "No game concept found. You can run `/brainstorm` first, or answer a few
  > questions now so the Unreal defaults fit your game."

  (At `minimal` this is optional, not a prerequisite — configure now and write
  the brief next.)

### Ask only what the concept did not already answer

**Question 1 — Target platform** (via `ask_user_question`):
- Prompt: "What platforms are you targeting for this game?"
- Options: `PC (Steam / Epic)` / `Console` / `Mobile (iOS / Android)` / `Web / Browser` / `Multiple platforms`
- **Honest fit check, not a recommendation of another engine.** Unreal is strong
  on PC and console; it is a poor fit for web (no maintained HTML5 export) and a
  heavy one for low-end mobile. If the user picks Web or Mobile, say so plainly,
  note the cost (build size, device floor, iteration speed), and ask them to
  confirm before continuing. Never silently proceed on a poor-fit target.

**Question 2 — Language balance** (via `ask_user_question`):
- Prompt: "How will gameplay code be split between C++ and Blueprint?"
- Options:
  - `C++ primary, Blueprint for content (Recommended)` — systems in C++, designers extend via Blueprint
  - `Blueprint primary` — logic mostly in Blueprint graphs, C++ only for hot paths
  - `C++ only` — Blueprint used only for asset configuration
- Record the answer. It sets `engine.language` (Section 5.5.1), the code
  specialist, and the File Extension Routing (Section 5).

**Question 3 — Project shape** (only if not stated in the concept): 2D or 3D,
single-player or online. Online answers route `ue-replication-specialist` and
`/ue-common-user-online` into the specialists block.

**Unreal honest tradeoffs** (state the ones that apply to the user's answers):
- Strengths: best-in-class 3D visuals (Lumen, Nanite, Chaos), mature large-world
  support (World Partition), Gameplay Ability System, strong console pipeline,
  Blueprint lowers the C++ barrier.
- Limitations: steepest learning curve, heavy editor and long compile times,
  overkill for small 2D games, poor web support, 5% royalty past $1M gross
  revenue per title.

---
