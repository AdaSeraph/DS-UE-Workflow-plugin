# Third-party notices

This repository contains a DSH port of Claude Code Game Studios (Unreal Edition).
The source studio is MIT licensed by Donchitos. The port and its DSH integration
are MIT licensed by AdaSeraph; the shared license text is in [LICENSE](LICENSE).

The source snapshot is commit `39466ca5d3767b3a203c83dede276c8933919db4`. Provenance and
third-party-derived parts recorded by the source studio are retained below.
Some skills and reference documents are adapted from third-party MIT or
Apache-2.0 material; their original notices remain in the relevant skill
metadata and reference files. Bundle license files under `studio/tools/`
remain in place.

The repository owner confirmed authorship of studio content previously
marked with redistribution restrictions, and authorized its publication in
this MIT-licensed plugin (2026-12-15). Third-party attribution is preserved.

## Skill metadata attributions

The following entries are reproduced from DSH skill `metadata` fields.
A skill may have more provenance detail in its own `SKILL.md` or references.

- **`ue-actor-component-architecture`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-ai-navigation`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-animation-system`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2026 David Bingham, db-lyon/ue-mcp) for references/ue-mcp-*.md; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/ik-retargeting.md ported from ueboxai/uebox resources/skills/ue-animation-retargeting (+ api.md, measurement.md) @ dc7d643, merged 2026-10-21; references/scenario-animation/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-animation @ 5a7460b; references/ue-mcp-control-rig.md from db-lyon/ue-mcp skills/ue-mcp-animation @ 6dbf59a; merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-anti-cheat-surface`** — MIT（2026-08-09 实取 LICENSE 与 GitHub API 双向确认； 注意**不是** awesome list 常见的 CC0，转述其内容时按 MIT 保留归属）
  - provenance: gmh5225/awesome-game-security（⭐3.3k, CC0）的 `Game Engine Protection:Unreal` 与 `anti-cheat-systems` / `game-engine-resources` 两条 agent skill — 吸收于 2026-08-09。 仅取防守向；`dma-attack-techniques` / `windows-kernel-security` / `game-hacking-techniques` / `mobile-security` / `reverse-engineering-tools` 五条**明确未收**（见 §拒收边界）。
- **`ue-async-threading`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-audio-system`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-build`** — Apache-2.0 (ueboxai/uebox)
  - provenance: §2 Live Coding limits ported from ueboxai/uebox resources/skills/ue-cpp-workflow @ dc7d643, merged 2026-10-21
- **`ue-character-movement`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-controlflows`** — Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  - provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — see docs/engine-reference/unreal/xg-course-distillation.md
- **`ue-cpp-foundations`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; Apache-2.0 (Ben Humphreys / benui, benui-dev/UE-Specifier-Docs) for references/benui-specifiers/ — LICENSE and NOTICE in tools/ue-specifiers/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md; references/benui-specifiers/ generated from benui-dev/UE-Specifier-Docs @ 6964704 (tools/ue-specifiers/), references/pointers-uht-comparison.md written 2026-11-02 after MrRobinOfficial/Guide-UnrealEngine @ 5c22dc5 (no license file: restated and corrected, nothing copied) — record: docs/engine-reference/unreal/ue-knowledge-distillation-merge.md
- **`ue-data-assets-tables`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-editor-tools`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 tumourlove, tumourlove/monolith) for references/monolith-editor-api-map/
  - provenance: references/content-import-organize.md ported from ueboxai/uebox resources/skills/ue-content-import-organize @ dc7d643, merged 2026-10-21 (upstream plugin-only behaviour left out); references/scenario-expert/ + references/scenario-pipeline-automation/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-expert, scenario-unreal-pipeline-automation @ 5a7460b (toolkit in tools/scenario-unreal/), merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md; references/monolith-editor-api-map/ distilled from tumourlove/monolith 0.24.x @ 4548266 (README.md + reflection-layer.md hand-written; gen-*.md by tools/ue-ecosystem/monolith_api_map.py) — record: docs/engine-reference/unreal/ue-knowledge-distillation-merge.md
- **`ue-game-features`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md. references/lyra-distill-5.8/, cards/, evals/ distilled 2026-11-03 against UE 5.8.4 source (AdaSeraph/UnrealEngine5.8 @ f45729c) — record: docs/engine-reference/unreal/lyra-gamefeatures-distill.md
- **`ue-gameplay-abilities`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/, references/quodsoler-5.8-gameplay-tags-messaging/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-gameplay-cameras`** — MIT (Copyright (c) 2025 quodsoler)
  - provenance: quodsoler/unreal-engine-skills skills/ue-gameplay-cameras 2.0.0 @ f3742d7 (body kept whole in references/quodsoler-5.8/), merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-gameplay-framework`** — MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/scenario-gameplay/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-gameplay @ 5a7460b, merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7; references/unrealxu-cpp-gameplay/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-gasp-asset-migration`** — Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  - provenance: 本机 `E:\GameAnimationSample` 的 `AgentKit/ue-gasp-mcp-builder` — 2026-08-25 蒸馏合入
- **`ue-gasp-mover-pipeline`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8-mover/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-http-json`** — Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  - provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — corrections in docs/engine-reference/unreal/xg-course-distillation.md §2
- **`ue-input-system`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-k2node-custom-nodes`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/quodsoler-5.8-blueprint-cpp-interop/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7; references/unrealxu-blueprint-workflow/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-lyra-interaction`** — MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/unrealxu-world-interaction/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-mass-entity`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-materials-rendering`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/substrate.md + references/material-graph-authoring.md ported from ueboxai/uebox resources/skills/ue-material-substrate + ue-material-authoring @ dc7d643, merged 2026-10-21; references/scenario-materials/ + references/scenario-lighting-rendering/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-materials, scenario-unreal-lighting-rendering @ 5a7460b, merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-mcp-skill-sync`** — MIT (Copyright (c) 2026 Epic Games, Inc.)
  - provenance: §8 + references/agent-skill-authoring.md from EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.1 @ a6aa73a (skills/unreal-skill), merged 2026-10-20 — record: docs/engine-reference/unreal/epic-ue-skills-plugin.md
- **`ue-module-build-system`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/common-build-errors.md additions (LNK2005/MinimalAPI, UHT message table, CoreRedirects, editor-only packaging failures, triage order) ported from ueboxai/uebox resources/skills/ue-cpp-workflow @ dc7d643, merged 2026-10-21; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7; references/unrealxu-architecture/, references/unrealxu-auto-assistant/, references/unrealxu-module-router/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-networking-replication`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-niagara-effects`** — MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2026 David Bingham, db-lyon/ue-mcp) for references/ue-mcp-*.md; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/scenario-vfx/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-vfx @ 5a7460b; references/ue-mcp-niagara.md from db-lyon/ue-mcp skills/ue-mcp-niagara @ 6dbf59a; merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-performance-optimization`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/perf-diagnosis-and-audit.md ported from ueboxai/uebox resources/skills/ue-project-audit (+ performance-diagnosis, experimental-verification, report-format) @ dc7d643, merged 2026-10-21; references/scenario-performance/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-performance @ 5a7460b, merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/unrealxu-performance-packaging/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-physics-collision`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-procedural-generation`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/pcg-editor-authoring.md, landscape-rvt.md, geometry-script.md ported from ueboxai/uebox resources/skills/ue-pcg-scattering, ue-landscape, ue-geometry-editing @ dc7d643, merged 2026-10-21; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7; references/unrealxu-pcg-building/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-project-context`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-save-game-system`** — MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/unrealxu-save-load-replication/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-sequencer-cinematics`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/sequencer-editor-workflow.md ported from ueboxai/uebox resources/skills/ue-sequencer (+ black-screen-causes, frame-boundaries, engine-version-matrix, red-lines) @ dc7d643, merged 2026-10-21; references/scenario-cinematics/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-cinematics @ 5a7460b, merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-serialization-savegames`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-slate-standalone-program`** — Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  - provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — see docs/engine-reference/unreal/xg-course-distillation.md
- **`ue-state-trees`** — MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-testing-debugging`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/editor-diagnostics.md ported from ueboxai/uebox resources/skills/ue-system-diagnostics @ dc7d643, merged 2026-10-21; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7; references/unrealxu-debug-validation/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md; references/unrealhub-benchmark/ from blackplume233/UnrealMCPHub skills/ue-benchmark @ f4dffb6 (MIT declared in pyproject.toml), merged 2026-11-02
- **`ue-thirdparty-library`** — Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  - provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — see docs/engine-reference/unreal/xg-course-distillation.md
- **`ue-toolset-authoring`** — MIT (Copyright (c) 2026 Epic Games, Inc.)
  - provenance: §6 + references/epic-toolset-conventions.md from EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.1 @ a6aa73a (skills/create-toolset), merged 2026-10-20 — record: docs/engine-reference/unreal/epic-ue-skills-plugin.md
- **`ue-uasset-forensics`** — MIT (Copyright (c) 2026 Alex Coulombe Presents, ibrews/ue5-mcp)
  - provenance: references/blueprint-reader.md describes ibrews/ue5-mcp skills/blueprint-reader 0.4.0 @ 93c9df2, vendored in the template's tools/blueprint-reader/, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-ui-umg-slate`** — Apache-2.0 (ueboxai/uebox); MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/; MIT (Copyright (c) 2026 UnrealXu, UnrealXu/UnrealEngine5-Skills) for references/unrealxu-*/
  - provenance: references/widget-blueprint-authoring.md ported from ueboxai/uebox resources/skills/ue-widget-umg-layout @ dc7d643, merged 2026-10-21 (AddToViewport step replaced by the Lyra layer route); references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7; references/unrealxu-ui-umg-slate/ from UnrealXu/UnrealEngine5-Skills @ c21bb87, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue-websocket-tcp`** — Studio-authored/owned work; published under MIT in this DSH plugin (rights confirmed by AdaSeraph, 2026-12-15).
  - provenance: XG-UE-Cpp-Course-Skill (UE 5.4) — see docs/engine-reference/unreal/xg-course-distillation.md
- **`ue-world-level-streaming`** — MIT (Copyright (c) 2026 Scenario Inc., scenario-labs/skills) for references/scenario-*/; MIT (Copyright (c) 2025 quodsoler, quodsoler/unreal-engine-skills) for references/quodsoler-5.8*/
  - provenance: references/scenario-world-building/ from scenario-labs/skills skills/game-engines/unreal/scenario-unreal-world-building @ 5a7460b, merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/quodsoler-5.8/ from quodsoler/unreal-engine-skills 2.0.0 @ f3742d7, merged 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md
- **`ue5-mcp`** — MIT (Copyright (c) 2026 Alex Coulombe Presents, ibrews/ue5-mcp) for §1–§13; MIT (Copyright (c) 2026 Epic Games, Inc.) for §0 and epic-server-*.md; Apache-2.0 (ueboxai/uebox) for editor-scene-ops.md and blueprint-graph-editing.md; MIT (Copyright (c) 2026 David Bingham, db-lyon/ue-mcp) for §0b and ue-mcp-*.md
  - provenance: §1–§13 server-agnostic body from ibrews/ue5-mcp (SKILL.md, vendored 2026-09 from 3.2.0, brought to 3.3.0 @ 93c9df2 on 2026-11-02 — record: docs/engine-reference/unreal/ue-ecosystem-merge.md); §0 + references/epic-server-*.md from EpicGames/unreal-engine-skills-for-claude-code-plugin 3.1.1 @ a6aa73a (skills/unreal-mcp), merged 2026-10-20, updated to 3.1.2 @ 0e27bde 2026-11-02 — record: docs/engine-reference/unreal/epic-ue-skills-plugin.md; references/editor-scene-ops.md + references/blueprint-graph-editing.md ported from ueboxai/uebox resources/skills/ue-actor-placement, ue-level-organize, ue-editor-inspection, ue-blueprint-graph-editing @ dc7d643, merged 2026-10-21 — record: docs/engine-reference/unreal/uebox-skills-merge.md; §0b + references/ue-mcp-*.md from db-lyon/ue-mcp @ 6dbf59a (npm 1.4.11: skills ue-mcp-workflow, ue-mcp-epic-routing, ue-mcp-native-cpp, ue-mcp-blueprint + docs), merged 2026-10-30 — record: docs/engine-reference/unreal/scenario-ue-mcp-merge.md; references/mcp-server-landscape.md gains the Monolith row (tumourlove/monolith 0.24.x @ 4548266, README + SECURITY.md + source, 2026-11-02) — record: docs/engine-reference/unreal/ue-knowledge-distillation-merge.md; references/blueprint-distillation.md written 2026-11-03 from ChiR24/Unreal_mcp @ 1f64129, chongdashu/unreal-mcp @ 4e5f00d, Flux-Point-Studios/unreal-mcp @ efab758, kevinpbuckley/VibeUE @ 4b0486e, knight-scripts/ue5-blueprint-dump-tool @ 64a0199, Jinphinity/BlueprintSerializer @ 38e666b, JohnnYoru/Json2AnimBP @ b0b94d3 (facts restated, no text copied) — record: docs/engine-reference/unreal/mcp-blueprint-introspection-merge.md

## Unreal MCP extension sources

These tracked source trees remain Unreal Editor plugins/research tooling;
they are not DSH runtime plugins:

- `studio/tools/unreal-plugins/VibeUE/` — VibeUE (MIT; its LICENSE is below).
- `studio/tools/unreal-plugins/BlueprintDumpTool/` — BlueprintDumpTool (MIT; LICENSE below).
- `studio/tools/unreal-plugins/AnimLoco/` — AnimLoco source from the upstream studio (no separate LICENSE file upstream).
- `studio/tools/anim-dump/` — chongdashu/unreal-mcp extension sources and installer.

## Bundled tool and plugin license files

These files are copied with the source tools and remain authoritative:

- `studio/tools/blueprint-reader/LICENSE`
- `studio/tools/scenario-unreal/LICENSE`
- `studio/tools/ue-specifiers/LICENSE`
- `studio/tools/ue-specifiers/NOTICE`
- `studio/tools/unreal-plugins/BlueprintDumpTool/LICENSE`
- `studio/tools/unreal-plugins/VibeUE/LICENSE`
- `studio/tools/unrealxu/LICENSE`

The upstream studio's full license and changes are also bundled at
`studio/upstream-docs/`.
