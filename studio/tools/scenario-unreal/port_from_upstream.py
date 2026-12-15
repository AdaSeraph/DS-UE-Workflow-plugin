"""Port scenario-labs/skills Unreal family into the studio's owning skills.

Usage: python3 -I tools/scenario-unreal/port_from_upstream.py <upstream>/skills/game-engines/unreal .

Writes .claude/skills/<owner>/references/scenario-<domain>/*.md and
tools/scenario-unreal/<upstream skill>/scripts/* (verbatim). Prints a summary.
"""

import pathlib
import re
import shutil
import sys

UPSTREAM_COMMIT = "5a7460b"
SRC = pathlib.Path(sys.argv[1])
REPO = pathlib.Path(sys.argv[2])

# upstream domain -> (studio owner skill, reference folder)
MAP = {
    "expert": ("ue-editor-tools", "scenario-expert"),
    "pipeline-automation": ("ue-editor-tools", "scenario-pipeline-automation"),
    "animation": ("ue-animation-system", "scenario-animation"),
    "cinematics": ("ue-sequencer-cinematics", "scenario-cinematics"),
    "gameplay": ("ue-gameplay-framework", "scenario-gameplay"),
    "lighting-rendering": ("ue-materials-rendering", "scenario-lighting-rendering"),
    "materials": ("ue-materials-rendering", "scenario-materials"),
    "performance": ("ue-performance-optimization", "scenario-performance"),
    "vfx": ("ue-niagara-effects", "scenario-vfx"),
    "world-building": ("ue-world-level-streaming", "scenario-world-building"),
}

PRECEDENCE = {
    "expert": (
        "Epic's MCP usage contract is `/ue5-mcp` §0 (ue-mcp's is §0b); the build and test gate "
        "is `/ue-build`; \"done\" needs a retained screenshot in `production/qa/evidence/` "
        "(`.claude/docs/run-and-observe.md`). The macOS sections apply only on a Mac; the toolkit "
        "also resolves Windows and Linux engine paths."
    ),
    "pipeline-automation": (
        "`/ue-build` is the compile and test gate, so a BuildCookRun or RunUAT recipe here is "
        "packaging, not the story gate. Import naming and folders follow "
        "`references/content-import-organize.md` and the project's naming config. Agents never "
        "hand-write `.uasset` or `.umap` files (`.claude/settings.json` denies it)."
    ),
    "animation": (
        "Motion Matching, GASP and Mover depth is in the `/ue-gasp-*` family; IK retargeting also "
        "in `references/ik-retargeting.md`. Locomotion is built on Lyra's pawn and ability stack "
        "(`/ue-lyra-experiences`, `/ue-gameplay-abilities`)."
    ),
    "cinematics": (
        "Editor-side workflow and black-render triage also live in "
        "`references/sequencer-editor-workflow.md`; gameplay-triggered sequences follow the Lyra "
        "architecture (`/ue-lyra-experiences`)."
    ),
    "gameplay": (
        "**Lyra architecture wins** (`.claude/docs/code-pipeline.md` § Lyra baseline). Gameplay is "
        "built on Lyra (Experiences and PawnData `/ue-lyra-experiences`, GameFeature plugins "
        "`/ue-game-features`, tag-routed input `/ue-lyra-input`, CommonUI layers `/ue-lyra-ui`), "
        "then GAS the Lyra way (`/ue-gameplay-abilities`: ability sets, **ASC on the PlayerState**). "
        "Read \"GAS or not\", \"ASC on the pawn\", `AddToViewport` and plain Character or Blueprint "
        "templates below as technique reference inside Lyra, never as an architecture choice."
    ),
    "lighting-rendering": (
        "MegaLights, Virtual Shadow Maps and GI strategy have their own skills (`/ue-megalights`, "
        "`/ue-virtual-shadow-maps`, `/ue-realtime-gi-landscape`); stylized looks route through "
        "`/ue-stylized-render-pipeline`."
    ),
    "materials": (
        "Substrate and graph authoring also live in `references/substrate.md` and "
        "`references/material-graph-authoring.md`; toon and cel looks route through "
        "`/ue-stylized-render-pipeline` and `/ue-toon-character-shading`."
    ),
    "performance": (
        "Frame budgets come from `project.yaml` (`performance.*`); `/perf-profile` writes the "
        "report. Diagnosis order and audit steps also live in `references/perf-diagnosis-and-audit.md`."
    ),
    "vfx": (
        "Niagara from C++ is this skill's main body; custom data interfaces are "
        "`/ue-niagara-compute-integration`; Chaos collision and physics bodies are "
        "`/ue-physics-collision`. Gameplay-triggered effects go through Gameplay Cues "
        "(`/ue-gameplay-abilities`)."
    ),
    "world-building": (
        "Landscape, PCG and RVT authoring depth is `/ue-procedural-generation`; level layout and "
        "encounter design are `level-designer` work through `/team-level`."
    ),
}


def sib(domain):
    owner, folder = MAP[domain]
    return f"`/{owner}` ({folder})"


def short_banner(domain, upstream_file):
    return (
        f"> **Provenance.** Ported from `scenario-labs/skills` "
        f"`skills/game-engines/unreal/scenario-unreal-{domain}/{upstream_file}` @ `{UPSTREAM_COMMIT}` "
        f"(MIT, © 2026 Scenario Inc.). **Engine: UNVERIFIED** (upstream targets UE 5.8 and ran "
        f"nothing inside Unreal). This template's precedence, path conventions and sibling mapping: "
        f"`overview.md` in this folder. Large file: Grep a heading (`^#`) and read that range.\n\n"
    )


def banner(domain, upstream_file):
    owner, folder = MAP[domain]
    return (
        f"> **Provenance.** Ported from `scenario-labs/skills` "
        f"`skills/game-engines/unreal/scenario-unreal-{domain}/{upstream_file}` @ `{UPSTREAM_COMMIT}` "
        f"(MIT, © 2026 Scenario Inc.; itself ported from `edemaistre/unreal-expert-skills` v0.1). "
        f"Record: `docs/engine-reference/unreal/scenario-ue-mcp-merge.md`.\n"
        f">\n"
        f"> **Engine: UNVERIFIED.** Upstream targets UE 5.8 on macOS and states that nothing here "
        f"was run inside Unreal; `[verify]` marks stay open. Check the project's engine pin "
        f"(this template: `docs/engine-reference/unreal/VERSION.md`; else the `.uproject`) and "
        f"confirm an engine API against the engine source before relying on it. Not in the "
        f"code-pipeline Loading Table.\n"
        f">\n"
        f"> **In this template** (studio routing; skip a path the project does not have). "
        f"{PRECEDENCE[domain]} Toolkit modules (`ue_*.py`) live in "
        f"`tools/scenario-unreal/`. Upstream `scenario-unreal-*` siblings are rewritten to the "
        f"skill that holds them here; `scenario-maya-*`, `scenario-blender-*`, "
        f"`scenario-zbrush-*` and `scenario-3d` are Scenario's DCC skills, not part of this "
        f"template. Paths under `<upstream-build>/` name the upstream author's build project: "
        f"provenance only. Large file: find a heading with Grep (`^#`) and read that range.\n\n"
    )


SIBLING_SENTENCE = re.compile(r"If\s+a\s+sibling\s+skill\s+named\s+here[\s\S]*?flag\s+the\s+gap\.")
UPSTREAM_BUILD = re.compile(
    r"(?<![\w/.<>-])((?:tests/(?:code|grading|baseline)/|tests/(?:scenarios|OPEN_ISSUES)\.md|notes/|sources/)[\w./*-]*)"
)


def transform(text, domain):
    owner, folder = MAP[domain]
    # Relative path from references/<folder>/ to the repo root.
    to_root = "../../../../../"

    text = SIBLING_SENTENCE.sub(
        "In this template each upstream sibling named here is a reference folder under the "
        "skill that owns its domain (see the banner above).",
        text,
    )

    # Toolkit paths first, behind placeholders that do not contain the sibling names, so the
    # sibling rename below leaves them alone.
    def lead_tool(m):
        return f"\x00TOOL:{m.group(1)}\x00"

    text = re.sub(r"<skills>/scenario-unreal-([a-z-]+)/scripts", lead_tool, text)
    text = re.sub(r"(?<![\w/])/scenario-unreal-([a-z-]+)/scripts", lead_tool, text)
    # Markdown link targets into this skill's scripts/.
    text = re.sub(
        r"\]\(scripts/([^)]*)\)",
        lambda m: f"]({to_root}\x00TOOL:{domain}\x00/{m.group(1)})",
        text,
    )
    # Bare scripts/ paths of this skill.
    text = re.sub(r"(?<![\w/.-])scripts/", lambda m: f"\x00TOOL:{domain}\x00/", text)
    # Reference links and paths inside the skill.
    text = re.sub(r"\]\(references/([^)]*)\)", r"](\1)", text)
    text = re.sub(r"(?<![\w/.-])references/([\w.-]+\.md)", rf"references/{folder}/\1", text)
    # Upstream family README links.
    text = re.sub(
        r"\]\(\.\./\.\./dcc/(\w+)/README\.md\)",
        r"](https://github.com/scenario-labs/skills/tree/main/skills/dcc/\1)",
        text,
    )
    # Upstream author's build project.
    text = UPSTREAM_BUILD.sub(r"<upstream-build>/\1", text)

    # Sibling names: wildcard, then each domain (longest first).
    text = text.replace("scenario-unreal-*", "the `scenario-*` reference folders")
    for d in sorted(MAP, key=len, reverse=True):
        text = re.sub(rf"scenario-unreal-{re.escape(d)}(?![\w-])", sib(d), text)

    text = re.sub(r"\x00TOOL:([a-z-]+)\x00", r"tools/scenario-unreal/scenario-unreal-\1/scripts", text)
    for old, new in FIXUPS:
        text = text.replace(old, new)
    return text


# Hand-triaged rewrites (skill-hunt §5c) the generic rules above cannot get right.
FIXUPS = [
    # The lead means each domain's own rubric, not a critique file of its own.
    ("the domain skill's `references/scenario-expert/critique.md`",
     "the domain's `critique.md` (in its `references/scenario-<domain>/` folder)"),
    # Upstream build-project test path written without its tests/code/ prefix.
    ("`in_engine/first_run_checks.py`", "`<upstream-build>/…/in_engine/first_run_checks.py`"),
]


def strip_frontmatter(text):
    if text.startswith("---\n"):
        end = text.index("\n---\n", 4)
        fm = text[4:end]
        body = text[end + 5:]
        desc = re.search(r"^description:\s*(.*)$", fm, re.M)
        return body.lstrip("\n"), (desc.group(1).strip() if desc else "")
    return text, ""


def main():
    written = []
    for domain, (owner, folder) in MAP.items():
        up = SRC / f"scenario-unreal-{domain}"
        dest = REPO / ".claude/skills" / owner / "references" / folder
        dest.mkdir(parents=True, exist_ok=True)

        body, desc = strip_frontmatter((up / "SKILL.md").read_text(encoding="utf-8"))
        desc = desc.strip("'\"").replace("''", "'")
        body = transform(body, domain)
        lines = body.split("\n", 1)
        head = lines[0] + "\n\n"
        rest = lines[1] if len(lines) > 1 else ""
        trigger = f"**Upstream triggers.** {transform(desc, domain)}\n\n" if desc else ""
        (dest / "overview.md").write_text(head + banner(domain, "SKILL.md") + trigger + rest.lstrip("\n"), encoding="utf-8")
        written.append(dest / "overview.md")

        for ref in sorted((up / "references").glob("*.md")):
            text = transform(ref.read_text(encoding="utf-8"), domain)
            if text.startswith("#"):
                first, _, rest = text.partition("\n")
                out = first + "\n\n" + short_banner(domain, f"references/{ref.name}") + rest.lstrip("\n")
            else:
                out = short_banner(domain, f"references/{ref.name}") + text
            (dest / ref.name).write_text(out, encoding="utf-8")
            written.append(dest / ref.name)

        tools = REPO / "tools/scenario-unreal" / f"scenario-unreal-{domain}" / "scripts"
        if tools.exists():
            shutil.rmtree(tools)
        shutil.copytree(up / "scripts", tools, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    for p in written:
        print(p.relative_to(REPO), p.stat().st_size)


if __name__ == "__main__":
    main()
