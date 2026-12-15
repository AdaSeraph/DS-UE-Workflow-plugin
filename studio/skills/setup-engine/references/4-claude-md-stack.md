# /setup-engine — Section 4: Update <STUDIO>/STUDIO.md Technology Stack

> Part of `/setup-engine`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## 4. Update <STUDIO>/STUDIO.md Technology Stack

Read `<STUDIO>/STUDIO.md` and show the user the proposed Technology Stack changes.
Ask: "May I write these engine settings to `<STUDIO>/STUDIO.md`?"

Wait for confirmation before making any edits.

Update the Technology Stack section, replacing the `[VERSION: …]` placeholder and
the Language line with the values chosen in Sections 2–3:

```markdown
- **Engine**: Unreal Engine [version]
- **Language**: C++ (primary), Blueprint (gameplay prototyping and content)
- **Build System**: Unreal Build Tool (UBT)
- **Asset Pipeline**: Unreal Content Pipeline
```

For a **Blueprint-primary** project write
`- **Language**: Blueprint (primary), C++ (performance-critical systems)`; for
**C++ only** write `- **Language**: C++`.

### Engine reference import

In the same <STUDIO>/STUDIO.md write, confirm the **Engine Version Reference** import. Find
the line marked `ENGINE-REFERENCE-IMPORT` and make sure it reads
`@<STUDIO>/engine-reference/unreal/VERSION.md`. It is idempotent — re-running
`/setup-engine` rewrites the same line. (`<STUDIO>/engine-reference/unreal/` ships
populated; Section 7 updates it when the pinned version changes.)

---
