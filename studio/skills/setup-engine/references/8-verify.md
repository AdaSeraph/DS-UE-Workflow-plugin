# /setup-engine — Sections 8 and 8.5: Verify and Read Back

> Part of `/setup-engine`. `SKILL.md` names when to read this file; the settings it
> resolved and the rules under its later headings still apply here.

## 8. Verify the <STUDIO>/STUDIO.md Import

**This import was already written in Section 4 — do not edit it again and do not
ask again.** Section 4 sets it as part of the same <STUDIO>/STUDIO.md write, anchored to
the `ENGINE-REFERENCE-IMPORT` marker. This step only confirms the result.

Read `<STUDIO>/STUDIO.md` and confirm the line under the marker reads:

```markdown
@$DSH_UE_STUDIO_ROOT/engine-reference/unreal/VERSION.md
```

If it points anywhere else, Section 4 did not complete — go back and finish it
rather than patching the line here.

> **Why this is a check and not a second write.** Repeating the edit here with
> its own approval prompt would ask the user twice for one change, and the second
> ask would be for work already done. Locate the line by its marker, never by the
> `## Engine Version Reference` heading — the marker exists precisely so the line
> can still be found when the heading moves or is reworded.

---

## 8.5 Read Back What You Just Wrote

This section exists because prose did not hold. Section 3's `Installed at pin
time` row is easy to drop silently, because a missing row leaves no trace, and a
`commands.build` naming a `.uproject` that does not exist reads exactly like one
that does.

Neither is fixed by adding more instructions. They are fixed by verifying the
files after writing them:

```bash
bash $DSH_UE_STUDIO_ROOT/scripts/project-coherence.sh
```

It compares `project.yaml` against `<STUDIO>/engine-reference/unreal/VERSION.md`,
against the `.uproject` `EngineAssociation`, and against the installed engine's
`Engine/Build/Build.version`, and it checks that the files `commands.build` and
`commands.test` name exist.

**Report every `[DIFFERS]` line to the user and resolve it before finishing.**
Each one means two files this skill just wrote disagree, or describe something
that is not there.

**`[NOT CHECKED]` is not a pass.** Each such line names why a comparison could
not be made -- an absent binary, a missing `.uproject`. Say which ones
applied. A comparison that could not run has not established agreement.

The script emits observations and never a verdict, per the convention in
<STUDIO>/STUDIO.md. The judgement is yours and the user's.

---
