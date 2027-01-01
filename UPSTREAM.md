# Upstream and provenance

## Source snapshot

| Field | Value |
|---|---|
| Source repository | `https://github.com/AdaSeraph/Claude-Code-Game-Studios` |
| Original project | `Donchitos/Claude-Code-Game-Studios` (MIT) |
| Branch | `main` |
| Commit | `ec31413a5fffbe2ba1cb1066751a54332b1cc03f` |
| Parent commit | `39466ca5d3767b3a203c83dede276c8933919db4` (v1.0.0 baseline) |
| Snapshot date | 2026-12-31 |
| Snapshot method | `git archive` at pinned commit (tracked files only) |
| Original source license | MIT, Copyright (c) 2026 Donchitos |

The source tree is not vendored as a Git submodule. The generated `studio/` tree,
presets and metadata are committed, so the plugin installs without the source
checkout. `scripts/build.py` reproduces the conversion from the pinned commit.

## Snapshot v4 delta (`39466ca5..ec31413a`)

- **169 skills** (+7: `als-architect`, `als-gasp-architect`, `gasp-architect`,
  `ue-als-blueprint-architecture`, `ue-als-gasp-hybrid-architecture`,
  `ue-anim-capability-extension`, `ue-anim-morphology-generalization`; 7 updated).
- **52 role agents / presets** (+3: `als-blueprint-architect`,
  `als-gasp-blueprint-architect`, `gasp-blueprint-architect`, growing delegating
  roles from 5 to **8**; 4 updated).
- **Traceability docs**: root `docs/P0_TRACEABILITY_MATRIX.md` mapped to
  `studio/workflow-docs/P0_TRACEABILITY_MATRIX.md`.
- **Animation build & Unreal plugin tooling**: `tools/anim-build/` (65 changed
  files, including `animloco_cli.py`, `safe_ubt_build.py`, recipes, builders,
  intake, and 3 new offline unit test files — note: 3 of 11 tests in
  `test_clean_hub_p0_gates.py` pass vacuously on Linux when Windows `ROUND_A_DIR`
  is absent while the 8 synthetic P0 tests execute real assertions) and
  `tools/unreal-plugins/AnimLoco/`
  (35 changed files, including `AnimLocoCleanRoomLibrary.{h,cpp}`,
  `clean_room_toolset.py`, 19 MCP tool wrappers, and project-agnostic
  `verify_toolset.py`).
- **Build cleanliness**: v2.0.0 snapshots directly from the committed `ec31413a`
  archive with no excluded uncommitted source edit.

## Excluded files and verbatim provenance

Excluded from the runtime:

- pure Claude Code host files (`.claude/settings.json`,
  `.claude/settings.local.json`, `.claude/statusline.sh`);
- build outputs and per-machine files (`.claude/worktrees`, `agent-memory`,
  `Saved/`, `Intermediate/`, `Binaries/`, `node_modules/`);
- the source root `README.md` and its licensing prose, replaced by this DSH
  repository's own README and notices;
- `.mcp.json` (DSH uses `cordis.patch.yml` rows and `setup-mcp.sh dsh-config`).

Kept strictly **verbatim** (never passed through markdown conversion):

- `studio/upstream-docs/LICENSE`
- `studio/upstream-docs/CHANGELOG.md`
- `studio/upstream-docs/UPGRADING.md`
- `studio/upstream-docs/CONTRIBUTING.md`
- `studio/upstream-docs/SECURITY.md`

## Preserved repository improvements

- **PR #1 (`blueprint-reader` dependency lockfiles)**:
  `scripts/overrides/tools/blueprint-reader/{package.json,package-lock.json}`
  preserves `htmlparser2@12.0.0`, `domutils@4.1.2`, and `dom-serializer@3.2.0`
  across every rebuild. `node_modules/` is still not bundled.
- **PR #2 (`.agents/environment.json`)**: preserved intact as the sole file in
  this repository's `.agents/` directory.

The plugin uses the on-disk inventory recorded in `studio/manifest.json` (schema
2: 169 skills, 52 agents, 8 delegating, 19 standalone guardrail hooks, 34 scripts,
221 adapted `studio-tests/` specs, 3 pre-declared HTTP MCP servers). See
[CONVERSION.md](CONVERSION.md) for the full converter pipeline.

## Rights confirmation

On 2026-12-15 the repository owner confirmed that the studio skills, including
the six skills whose upstream metadata previously carried a "keep the repository
private" / "no commercial redistribution" note (`RESTRICTED_SKILLS` in
`scripts/build.py`), are their own work and may be published in this public
MIT-licensed plugin. Their attribution and provenance were retained; the
restriction text was updated in the published metadata and documents.
Third-party licenses and notices recorded in the source were not removed. See
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Updating

From a checkout of the source at the desired commit:

```sh
python3 -B scripts/build.py --source /path/to/Claude-Code-Game-Studios
python3 -B tests/test_bundle.py
python3 -B scripts/make_index.py --check
```

If the source commit changes, deliberately update `UPSTREAM_COMMIT` in
`scripts/build.py` (the build refuses to silently use another commit) and update
this file plus regenerate `studio/manifest.json` and `index.json`.

The standalone CLI guardrail scripts in `studio/hooks/` and the maintenance
tools in `studio/tools/` are carried for DSH workflows and provenance; they do
not turn the DSH host into a Claude Code host.
