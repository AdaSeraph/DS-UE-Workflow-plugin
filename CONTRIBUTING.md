# Contributing

This repository is generated from a pinned Claude Code Game Studios snapshot. To
change converted studio content, change the converter in `scripts/build.py` and
rebuild; do not hand-edit generated files under `studio/` or `presets/` unless
you also update the build path that creates them.

```sh
python scripts/build.py --source /path/to/Claude-Code-Game-Studios
python tests/test_bundle.py
```

Keep these constraints:

- Frontmatter in skills may use only `name`, `description`, `user-invocable`,
  `disable-model-invocation` and `metadata`; preserve source fields in metadata.
- No Claude-only dynamic tokens (`$ARGUMENTS`, `${CLAUDE_SKILL_DIR}`) or
  auto-executed `!` preludes in a skill body. Convert them to visible DSH steps.
- Paths are resolved from `<STUDIO>` / `DSH_UE_STUDIO_ROOT`; never reintroduce a
  runtime dependency on `.claude/` or a project `.mcp.json`.
- Do not add install-time scripts or network activity to the package. The Host
  plugin only registers an environment variable; the preset plugin only adds a
  prompt section.
- Do not remove third-party notices or license files. The owner's rights
  confirmation for the previously restricted content is recorded in
  `UPSTREAM.md`; third-party attribution must stay.

For changes to the DSH preset schema, bump `engines.dsh` only after checking the
new installed DSH package names and testing a real install.
