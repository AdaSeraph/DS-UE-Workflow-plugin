"""Port the 2026-11 UE ecosystem upstreams into the studio's owning skills and tools.

Usage:
    python3 -I tools/ue-ecosystem/port_upstreams.py <hunt-dir> <repo-root>

<hunt-dir> holds the upstream clones, one folder per repository, named
<owner>_<repo> (the layout `/skill-hunt` uses in its scratchpad):

    quodsoler_unreal-engine-skills           @ f3742d7  (MIT)
    UnrealXu_UnrealEngine5-Skills            @ c21bb87  (MIT)
    kevinpbuckley_VibeUE                     @ 4b0486e  (MIT)
    ibrews_ue5-mcp                           @ 93c9df2  (MIT)
    blackplume233_UnrealMCPHub               @ f4dffb6  (MIT declared in pyproject.toml)

What it writes (and nothing else):

    .claude/skills/<owner>/references/quodsoler-5.8[-<domain>]/*.md
    .claude/skills/<owner>/references/unrealxu-<domain>/*  (+ .csv verbatim)
    tools/unrealxu/                       UnrealXu's Python validators, verbatim + LICENSE
    tools/unreal-plugins/VibeUE/          the VibeUE editor plugin source, verbatim except
                                          the one stripped directive (see VIBEUE_STRIP)
    tools/blueprint-reader/               ibrews' Blueprint Reader, verbatim, minus marketing
                                          images; production node_modules are vendored
                                          separately (see tools/blueprint-reader/VENDORED.md)
    .claude/skills/ue5-mcp/references/unrealhub/, .claude/skills/ue-testing-debugging/
                                          references/unrealhub-benchmark/  UnrealMCPHub's skills

Every ported Markdown file gets a Provenance + Engine UNVERIFIED + studio-precedence
banner. Re-running is idempotent: target folders are replaced, never merged.
Record: docs/engine-reference/unreal/ue-ecosystem-merge.md.
"""

import pathlib
import re
import shutil
import sys

HUNT = pathlib.Path(sys.argv[1])
REPO = pathlib.Path(sys.argv[2])
SKILLS = REPO / ".claude" / "skills"
RECORD = "docs/engine-reference/unreal/ue-ecosystem-merge.md"

PINS = {
    "quodsoler": "f3742d7",
    "unrealxu": "c21bb87",
    "vibeue": "4b0486e",
    "ibrews": "93c9df2",
}

CONTEXT_LINE = re.compile(
    r"Read `\.agents/ue-project-context\.md` if it exists \(([^)]*)\)\. Do not stop if it is missing\."
)
CONTEXT_REPLACEMENT = (
    "**Project context first.** Read the project's own context file if it has one "
    "(`CLAUDE.md` / `AGENTS.md`, plus anything it references); otherwise derive the facts on the "
    "spot: `*.uproject` → engine version + enabled plugins, `Source/*/*.Build.cs` → module names + "
    "dependencies, `Config/Default*.ini` → subsystem and plugin settings. From it, determine: \\1. "
    "A missing context file is not a blocker."
)
AGENTS_FILE = re.compile(r"`?\.agents/ue-project-context\.md`?")
AGENTS_FILE_REPLACEMENT = "the project's context file (`CLAUDE.md` / `AGENTS.md`)"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def split_frontmatter(text):
    text = text.replace("\r\n", "\n").lstrip("﻿")
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[4:end], text[end + 5:]
    return "", text


def fm_value(frontmatter, key):
    m = re.search(rf"^{key}:\s*(.*)$", frontmatter, re.M)
    if not m:
        return ""
    v = m.group(1).strip()
    if v in (">", "|", ">-", "|-"):
        lines = []
        for line in frontmatter[m.end():].split("\n")[1:]:
            if line.startswith("  ") or not line.strip():
                lines.append(line.strip())
            else:
                break
        v = " ".join(x for x in lines if x)
    return v.strip().strip('"').strip("'")


def reset(path):
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)


# ── 1. quodsoler/unreal-engine-skills 2.0.0 ────────────────────────────────────

# upstream skill -> (studio owner, reference folder)
Q_SPECIAL = {
    "ue-gameplay-cameras": ("ue-gameplay-cameras", "quodsoler-5.8"),
    "ue-gameplay-tags-messaging": ("ue-gameplay-abilities", "quodsoler-5.8-gameplay-tags-messaging"),
    "ue-mover": ("ue-gasp-mover-pipeline", "quodsoler-5.8-mover"),
    "ue-blueprint-cpp-interop": ("ue-k2node-custom-nodes", "quodsoler-5.8-blueprint-cpp-interop"),
}

LYRA = (
    "**Lyra architecture wins** (studio rule): gameplay is built on Lyra first (Experiences and "
    "PawnData `/ue-lyra-experiences`, GameFeature plugins `/ue-game-features`, tag-routed input "
    "`/ue-lyra-input`, CommonUI layers `/ue-lyra-ui`), then GAS the Lyra way "
    "(`/ue-gameplay-abilities`: ability sets, ASC on the PlayerState). Read plain-framework "
    "templates below as technique reference inside Lyra, never as an architecture choice."
)

Q_PRECEDENCE = {
    "ue-gameplay-framework": LYRA,
    "ue-gameplay-abilities": LYRA,
    "ue-game-features": LYRA,
    "ue-input-system": LYRA + " Gameplay input goes through `/ue-lyra-input`.",
    "ue-ui-umg-slate": LYRA + " Game UI goes on Lyra's CommonUI layers (`/ue-lyra-ui`), not `AddToViewport`.",
    "ue-character-movement": LYRA + " Mover depth: `/ue-gasp-mover-pipeline`.",
    "ue-gasp-mover-pipeline": LYRA + " This folder is the generic Mover text; the GASP pipeline and "
    "the source-verified 5.8 snapshot (`docs/engine-reference/unreal/plugins/mover.md`) are the "
    "parent skill's body.",
    "ue-gameplay-cameras": LYRA + " Inside Lyra the camera is Lyra's CameraMode stack "
    "(`/ue-lyra-experiences` `references/camera.md`); the classic stack and the Gameplay Camera "
    "System below are what a Lyra camera mode is built from, or the alternative an ADR picks.",
    "ue-k2node-custom-nodes": "This folder covers the whole Blueprint/C++ boundary "
    "(`BlueprintCallable`/`Pure`/`NativeEvent`, latent and async actions, meta specifiers); the "
    "parent skill's body is the UK2Node subset.",
    "ue-networking-replication": "Lyra replicates through its own components (ASC on the PlayerState, "
    "FastArray inventory); C++ patterns also live in `/ue-network-replication`.",
    "ue-serialization-savegames": "Gameplay save systems: `/ue-save-game-system`.",
    "ue-project-context": "This template's project context is `CLAUDE.md` and the files it "
    "references; only write the upstream context file for a project that has none.",
    "ue-testing-debugging": "The compile and test gate is `/ue-build`; \"done\" needs a retained "
    "screenshot in `production/qa/evidence/`.",
    "ue-module-build-system": "The compile gate is `/ue-build`.",
    "ue-editor-tools": "Agents never hand-write `.uasset` or `.umap` files.",
}

Q_SIBLINGS = {
    "ue-mover": "`/ue-gasp-mover-pipeline` (quodsoler-5.8-mover)",
    "ue-blueprint-cpp-interop": "`/ue-k2node-custom-nodes` (quodsoler-5.8-blueprint-cpp-interop)",
    "ue-gameplay-tags-messaging": "`/ue-gameplay-abilities` (quodsoler-5.8-gameplay-tags-messaging)",
}


def q_banner(name, rel, full, owner):
    prov = (
        f"> **Provenance.** Ported from `quodsoler/unreal-engine-skills` `skills/{name}/{rel}` 2.0.0 "
        f"@ `{PINS['quodsoler']}` (MIT, © 2025 quodsoler). Record: `{RECORD}`."
    )
    eng = (
        "> **Engine: UNVERIFIED here.** Upstream states these APIs were verified against the UE 5.8 "
        "headers; this template has not re-checked them. Apply only up to the project's engine pin "
        "(`docs/engine-reference/unreal/VERSION.md`, else the `.uproject`): below 5.8, treat a "
        "5.8-only API as absent. Confirm an API against the engine source before relying on it. "
        "Not in the code-pipeline Loading Table."
    )
    if not full:
        return (
            f"{prov} {eng[2:]} Precedence, path conventions and sibling mapping: `overview.md` in "
            "this folder. Large file: Grep a heading (`^#`) and read that range.\n\n"
        )
    extra = Q_PRECEDENCE.get(owner, "")
    tail = (
        "The parent `SKILL.md` grew from upstream 1.0 (March 2026); this folder is the upstream 2.0 "
        "rewrite for UE 5.8 kept whole, including its \"Deprecated — do not use\" list. Where the two "
        "disagree on an API, the engine source decides. Upstream sibling names are rewritten to the "
        "skill that holds them here. Large file: find a heading with Grep (`^#`) and read that range."
    )
    return f"{prov}\n>\n{eng}\n>\n> **In this template.** {extra} {tail}".replace("  ", " ") + "\n\n"


def q_rewrite(text):
    text = CONTEXT_LINE.sub(CONTEXT_REPLACEMENT, text)
    text = AGENTS_FILE.sub(AGENTS_FILE_REPLACEMENT, text)
    text = re.sub(r"\]\(references/([^)]+)\)", r"](\1)", text)
    text = re.sub(r"`references/([A-Za-z0-9_.-]+\.md)`", r"`\1`", text)
    for old, new in Q_SIBLINGS.items():
        text = re.sub(rf"`{old}`", new, text)
        text = re.sub(rf"(?<![\w/`-]){re.escape(old)}(?![\w-])", new, text)
    return text


def port_quodsoler():
    src = HUNT / "quodsoler_unreal-engine-skills" / "skills"
    out = []
    for d in sorted(p for p in src.iterdir() if p.is_dir()):
        name = d.name
        owner, folder = Q_SPECIAL.get(name, (name, "quodsoler-5.8"))
        if not (SKILLS / owner).is_dir() and owner != "ue-gameplay-cameras":
            raise SystemExit(f"quodsoler: no studio skill {owner} for {name}")
        dest = SKILLS / owner / "references" / folder
        reset(dest)
        fm, body = split_frontmatter((d / "SKILL.md").read_text(encoding="utf-8"))
        desc = q_rewrite(fm_value(fm, "description"))
        text = q_banner(name, "SKILL.md", True, owner)
        text += f"**Upstream triggers.** {desc}\n\n" + q_rewrite(body).lstrip("\n")
        write(dest / "overview.md", text)
        n = 1
        for ref in sorted((d / "references").glob("*.md")) if (d / "references").is_dir() else []:
            _, rbody = split_frontmatter(ref.read_text(encoding="utf-8"))
            write(dest / ref.name, q_banner(name, f"references/{ref.name}", False, owner) + q_rewrite(rbody))
            n += 1
        out.append(f"quodsoler {name} -> {owner}/references/{folder} ({n} files)")
    return out


# ── 2. UnrealXu/UnrealEngine5-Skills ───────────────────────────────────────────

X_MAP = {
    "ue5-pcg-building": ("ue-procedural-generation", "unrealxu-pcg-building"),
    "ue5-blueprint-workflow": ("ue-k2node-custom-nodes", "unrealxu-blueprint-workflow"),
    "ue5-cpp-gameplay": ("ue-gameplay-framework", "unrealxu-cpp-gameplay"),
    "ue5-save-load-replication": ("ue-save-game-system", "unrealxu-save-load-replication"),
    "ue5-world-interaction": ("ue-lyra-interaction", "unrealxu-world-interaction"),
    "ue5-ui-umg-slate": ("ue-ui-umg-slate", "unrealxu-ui-umg-slate"),
    "ue5-performance-packaging": ("ue-performance-optimization", "unrealxu-performance-packaging"),
    "ue5-debug-validation": ("ue-testing-debugging", "unrealxu-debug-validation"),
    "ue5-architecture": ("ue-module-build-system", "unrealxu-architecture"),
    "ue5-module-router": ("ue-module-build-system", "unrealxu-module-router"),
    "ue5-auto-assistant": ("ue-module-build-system", "unrealxu-auto-assistant"),
}


def x_sibling(name):
    owner, folder = X_MAP[name]
    return f"`/{owner}` ({folder})"


def x_rewrite(text, skill):
    text = text.replace(
        "`skills/ue5-architecture/references/", "`.claude/skills/ue-module-build-system/references/unrealxu-architecture/"
    )
    text = text.replace(
        "`ue5-architecture/scripts/generate_module_index_v2.py`",
        "`tools/unrealxu/ue5-architecture/scripts/generate_module_index_v2.py`",
    )
    text = re.sub(r"`scripts/([A-Za-z0-9_]+\.py)`", rf"`tools/unrealxu/{skill}/scripts/\1`", text)
    for name in X_MAP:
        text = re.sub(rf"`{name}`", x_sibling(name), text)
        text = re.sub(rf"(?<![\w/`-]){re.escape(name)}(?![\w.-])", x_sibling(name), text)
    return text


def x_banner(skill, rel, full, owner):
    prov = (
        f"> **Provenance.** Ported from `UnrealXu/UnrealEngine5-Skills` `skills/{skill}/{rel}` @ "
        f"`{PINS['unrealxu']}` (MIT, © 2026 UnrealXu). Record: `{RECORD}`."
    )
    eng = (
        "> **Engine: UNVERIFIED here.** Upstream targets UE 5.6–5.8 and states its API anchors pass "
        "`validate_engine_anchors.py` on UE 5.7.4 and 5.8.2 source; this template has not re-run it. "
        "Run `tools/unrealxu/scripts/validate_engine_anchors.py --engine-root <ENGINE>` against the "
        "pinned engine before relying on an anchor. Not in the code-pipeline Loading Table."
    )
    if not full:
        return f"{prov} {eng[2:]} Precedence and sibling mapping: `overview.md` in this folder.\n\n"
    extra = Q_PRECEDENCE.get(owner, "") or (LYRA if owner in ("ue-lyra-interaction", "ue-save-game-system") else "")
    tail = (
        "Upstream was written as a Codex skill pack: its routing targets (`ue5-*`) are rewritten to "
        "the studio skill that holds each one here, and the studio's own routing is "
        "`.claude/docs/ue-skill-map.md`. Tool names in `recommended_mcp_tools` (`blueprint_query`, "
        "`execute_script`, …) belong to the MCP server upstream used, not to this template's "
        "channels — on Epic's server, discover the toolset with `list_toolsets` (`/ue5-mcp` §0). "
        "Its `agents/openai.yaml` (Codex UI metadata) is not carried."
    )
    return f"{prov}\n>\n{eng}\n>\n> **In this template.** {extra} {tail}".replace("  ", " ") + "\n\n"


def port_unrealxu():
    src = HUNT / "UnrealXu_UnrealEngine5-Skills" / "skills"
    tools = REPO / "tools" / "unrealxu"
    reset(tools)
    shutil.copy2(src.parent / "LICENSE", tools / "LICENSE")
    (tools / "scripts").mkdir()
    for py in sorted((src / "scripts").glob("*.py")):
        shutil.copy2(py, tools / "scripts" / py.name)
    out = []
    for name, (owner, folder) in X_MAP.items():
        d = src / name
        dest = SKILLS / owner / "references" / folder
        reset(dest)
        fm, body = split_frontmatter((d / "SKILL.md").read_text(encoding="utf-8"))
        desc = x_rewrite(fm_value(fm, "description"), name)
        text = x_banner(name, "SKILL.md", True, owner)
        text += f"**Upstream triggers.** {desc}\n\n" + x_rewrite(body, name).lstrip("\n")
        write(dest / "overview.md", text)
        n = 1
        for ref in sorted((d / "references").iterdir()) if (d / "references").is_dir() else []:
            if ref.suffix == ".md":
                _, rbody = split_frontmatter(ref.read_text(encoding="utf-8"))
                write(dest / ref.name, x_banner(name, f"references/{ref.name}", False, owner) + x_rewrite(rbody, name))
            else:
                shutil.copy2(ref, dest / ref.name)
            n += 1
        if (d / "scripts").is_dir():
            (tools / name / "scripts").mkdir(parents=True)
            for py in sorted((d / "scripts").iterdir()):
                shutil.copy2(py, tools / name / "scripts" / py.name)
        out.append(f"unrealxu {name} -> {owner}/references/{folder} ({n} files)")
    return out


# ── 3. VibeUE editor plugin ────────────────────────────────────────────────────

VIBEUE_KEEP = ["VibeUE.uplugin", "LICENSE", "README.md", "Config", "Resources", "Source", "Content", "docs",
               "scripts", "BuildPlugin.bat", "MakePlugin.ps1", "BuildAndLaunchGame.ps1", "BuildAndLaunchGame.sh"]
# Not kept: test_prompts/ (prompt fixtures for upstream's own QA, several say "force delete without
# asking"), FAB-*.md (store listing copy).
VIBEUE_SKIP_DIRS = {"FabImages"}  # Fab store screenshots (marketing), 3 PNGs
# One directive is stripped from the plugin's own skills: a blockquote telling the agent to call an
# external MCP tool (`unreal-engine-skills-manager`) that this template does not install (skill-hunt
# §5a: an instruction to reach an unknown external service).
VIBEUE_STRIP = re.compile(r"^> 🧠 \*\*Brains complement:\*\*[^\n]*\n(\r?\n)?", re.M)


def port_vibeue():
    src = HUNT / "kevinpbuckley_VibeUE"
    dest = REPO / "tools" / "unreal-plugins" / "VibeUE"
    reset(dest)
    stripped = 0
    for item in VIBEUE_KEEP:
        s = src / item
        if s.is_dir():
            shutil.copytree(s, dest / item, ignore=lambda d, names: [n for n in names if n in VIBEUE_SKIP_DIRS])
        else:
            shutil.copy2(s, dest / item)
    for md in (dest / "Content" / "Skills").rglob("SKILL.md"):
        with open(md, encoding="utf-8", newline="") as f:  # keep upstream line endings
            t = f.read()
        t2 = VIBEUE_STRIP.sub("", t)
        if t2 != t:
            stripped += 1
            with open(md, "w", encoding="utf-8", newline="") as f:
                f.write(t2)
    skills = sorted(p.parent.name for p in (dest / "Content" / "Skills").rglob("SKILL.md"))
    return [f"vibeue plugin -> tools/unreal-plugins/VibeUE ({len(skills)} skills, directive stripped from {stripped})"]


# ── 4. Blueprint Reader ────────────────────────────────────────────────────────

BPR_SKIP = {"node_modules", "social-card.png", "social-card-prompt.txt", "generate-icons.py"}


def port_blueprint_reader():
    src = HUNT / "ibrews_ue5-mcp" / "skills" / "blueprint-reader"
    dest = REPO / "tools" / "blueprint-reader"
    keep_modules = dest / "node_modules"
    saved = None
    if keep_modules.is_dir():  # vendored separately; survive a re-port
        saved = REPO / "tools" / ".blueprint-reader-node_modules.tmp"
        shutil.move(str(keep_modules), str(saved))
    reset(dest)
    for item in src.iterdir():
        if item.name in BPR_SKIP:
            continue
        if item.is_dir():
            shutil.copytree(item, dest / item.name, ignore=lambda d, names: [n for n in names if n in BPR_SKIP])
        else:
            shutil.copy2(item, dest / item.name)
    if saved:
        shutil.move(str(saved), str(keep_modules))
    return ["ibrews blueprint-reader -> tools/blueprint-reader"]


# ── 5. UnrealMCPHub skills ─────────────────────────────────────────────────────

H_MAP = {
    "use-unrealhub/SKILL.md": ("ue5-mcp", "unrealhub", "use-unrealhub.md"),
    "ue-benchmark/SKILL.md": ("ue-testing-debugging", "unrealhub-benchmark", "overview.md"),
    "ue-benchmark/scenarios/vampire-survivors-v1.md": ("ue-testing-debugging", "unrealhub-benchmark", "scenario-vampire-survivors-v1.md"),
}
# Not carried: skills/unrealhub-developer (the checklist for maintaining the hub's own repository).


def h_rewrite(text):
    text = text.replace("`skills/unrealhub-developer/SKILL.md`", "upstream's `skills/unrealhub-developer/SKILL.md` (not carried here)")
    text = text.replace("`use-unrealhub` 技能", "`/ue5-mcp` 的 `references/unrealhub/use-unrealhub.md`")
    text = text.replace("scenarios/vampire-survivors-v1.md", "scenario-vampire-survivors-v1.md")
    text = text.replace("[`../SKILL.md`](../SKILL.md)", "[`overview.md`](overview.md)")  # scenario -> its framework
    return text


def port_unrealhub():
    src = HUNT / "blackplume233_UnrealMCPHub" / "skills"
    commit = "f4dffb6"
    out = []
    for rel, (owner, folder, name) in H_MAP.items():
        dest = SKILLS / owner / "references" / folder
        if name in ("use-unrealhub.md", "overview.md"):
            reset(dest)
        fm, body = split_frontmatter((src / rel).read_text(encoding="utf-8"))
        desc = fm_value(fm, "description")
        banner = (
            f"> **Provenance.** Ported from `blackplume233/UnrealMCPHub` `skills/{rel}` @ `{commit}` "
            "(MIT as declared in upstream `pyproject.toml` and this file's frontmatter, © BlackPlume; "
            f"upstream ships no LICENSE file). Record: `{RECORD}`.\n>\n"
            "> **Engine: UNVERIFIED here.** Written against UnrealMCPHub 0.3.x and its RemoteMCP editor "
            "plugin; neither is configured in this template. Tool names (`ue_run_python`, `ue_call`, "
            "`compile`, `restart_editor`, …) are the hub's; on this template's channels use Epic's "
            "toolsets (`/ue5-mcp` §0) or ue-mcp (§0b). The engine facts (compile memory limits, modal "
            "dialogs at boot, PIE world queries, NavMesh, Slate and UMG traps) apply to any channel; "
            "confirm against the pinned engine before relying on one.\n>\n"
            "> **In this template.** The compile and test gate is `/ue-build`; launching and observing "
            "is `.claude/docs/run-and-observe.md`; one editor is one mutable resource (coordination "
            "rules, Parallel Task Protocol 5). Large file: Grep a heading (`^#`) and read that range.\n\n"
        )
        if desc:
            banner += f"**Upstream triggers.** {desc}\n\n"
        write(dest / name, banner + h_rewrite(body).lstrip("\n"))
        out.append(f"unrealhub {rel} -> {owner}/references/{folder}/{name}")
    return out


if __name__ == "__main__":
    lines = port_quodsoler() + port_unrealxu() + port_vibeue() + port_blueprint_reader() + port_unrealhub()
    print("\n".join(lines))
