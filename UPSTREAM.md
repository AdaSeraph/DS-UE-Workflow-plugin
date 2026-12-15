# Upstream and provenance

## Source snapshot

| Field | Value |
|---|---|
| Source repository | `https://github.com/AdaSeraph/Claude-Code-Game-Studios` |
| Original project | `Donchitos/Claude-Code-Game-Studios` (MIT) |
| Branch | `feat/animloco-studio-complete` |
| Commit | `39466ca5d3767b3a203c83dede276c8933919db4` |
| Snapshot date | 2026-12-15 |
| Snapshot method | `git archive HEAD` (tracked files only) |
| Original source license | MIT, Copyright (c) 2026 Donchitos |

The source tree is not vendored as a Git submodule. The generated `studio/` tree,
presets and metadata are committed, so the plugin installs without the source
checkout. `scripts/build.py` reproduces the conversion from the pinned commit.

## Excluded worktree state

At snapshot time the source working tree had an uncommitted edit to:

`tools/unreal-plugins/AnimLoco/Source/AnimBuildEditor/Private/AnimLocoALSStateMachineLibrary.cpp`

(291 insertions, 2 deletions). Because the build reads the commit, that edit is
**not** in this plugin. Commit it upstream and rebuild the plugin if it should be
published.

Also excluded from the runtime:

- build outputs and per-machine files (`.claude/worktrees`, `.claude/settings.local.json`,
  `agent-memory`, `Saved/`, `Intermediate/`, `Binaries/`, `node_modules/`);
- the source root `README.md` and its licensing prose, replaced by this DSH
  repository's own README and notices;
- `.mcp.json` (DSH uses MCP server rows instead).

The source's tracked inventory was 162 skill directories and 49 agent files even
though some upstream prose says 161 skills and 48 agents. The plugin uses the
on-disk inventory. The source's hook scripts are included as helpers/reference;
they are not auto-executed as hooks (see [CONVERSION.md](CONVERSION.md)).

## Rights confirmation

On 2026-12-15 the repository owner confirmed that the studio skills, including
the five Unreal knowledge skills whose upstream metadata previously carried a
"keep the repository private" / "no commercial redistribution" note, are their
own work and may be published in this public MIT-licensed plugin. Their
attribution and provenance were retained; the restriction text was updated in
the published metadata and documents. Third-party licenses and notices recorded
in the source were not removed. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Updating

From a checkout of the source at the desired commit:

```sh
python scripts/build.py --source /path/to/Claude-Code-Game-Studios --keep-snapshot
python tests/test_bundle.py
```

If the source commit changes, deliberately update `UPSTREAM_COMMIT` in
`scripts/build.py` (the build refuses to silently use another commit) and update
this file plus the `sourceCommit` recorded in `studio/manifest.json`.

The source contains Claude-specific tools for maintaining itself: hook runners,
the original `studio-doctor`, registry tools, and repository-migration helpers.
They are carried for reference and for workflows that use them; they do not
convert the DSH host into a Claude Code host.
