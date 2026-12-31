# CCGS minimal Lyra template

The Lyra architecture as code this studio ships itself, so a project can be put on Lyra with
nothing downloaded: no Launcher sample, no Fab content, no engine source checkout.

**Provenance.** Every file here is studio-written. It follows Lyra's architecture and keeps Lyra's
framework class and plugin names, so the ★ skills (`ue-lyra-*`, `ue-game-features`,
`ue-common-user-online`) and ☆ `ue-gameplay-abilities` apply to it. It is not a copy of Epic's
Lyra sample, which ships under the Unreal Engine EULA. No file carries an Epic copyright header;
`/studio-doctor` checks that.

**Verified.** `template_version` in `manifest.yaml` is the engine the code targets (5.8).
`template_verified_with` is the engine it was last compiled against (5.8.3, Launcher build,
every stage in order, in a blank C++ project, no errors or warnings). A headless `-game` run of
that project, with the config fragments merged and no assets yet, loads the map under
`<Prefix>GameMode`, shows the loading screen during `LoadMap`, selects the project-default
experience and reports that the asset does not exist yet. The PIE boot with assets is the
Phase 5 check of each real project. A different pin is handled by
`<STUDIO>/docs/lyra-source-resolution.md` § Version gap.

## Layout

| Path | Rendered to | Names |
|---|---|---|
| `plugins/<Plugin>/` | `<Project>/Plugins/<Plugin>/` | Lyra's framework names, unchanged |
| `module/<path>` | `<Project>/Source/<Module>/<path>` | `{{PREFIX}}` → the project prefix |
| `config/<File>.ini` | merged into `<Project>/Config/<File>.ini` as a reviewed diff | tokens substituted |
| `manifest.yaml` | — | stage of every file; counterpart overrides; stage-0 wiring |

Tokens: `{{PREFIX}}` (class prefix, e.g. `MG`), `{{MODULE}}` (game module), `{{MODULE_API}}`
(`<MODULE uppercase>_API`). Render with:

```bash
bash "$DSH_UE_STUDIO_ROOT/skills/lyra-bootstrap/render-template.sh" --project <dir> --module <Module> --prefix <Prefix> --stage <n>
```

The renderer never overwrites: an existing identical file is `present`, a differing one is
`present-differs` and goes to the lead.

## Stages

| Stage | Content |
|---|---|
| 0 | Module wiring (Build.cs dependencies and include path, `.uproject` plugins — applied as diffs) + `{{PREFIX}}LogChannels`, `{{PREFIX}}GameplayTags` |
| 1 | Framework plugins A: ModularGameplayActors, GameplayMessageRouter, AsyncMixin, GameSubtitles, PocketWorlds |
| 2 | Framework plugins B: CommonUser, CommonGame, UIExtension, CommonLoadingScreen, CommonStartupLoadingScreen, GameSettings |
| 3 | Ability and input data: ASC, GameplayAbility, AbilitySet, tag relationship mapping, AttributeSet base, InputConfig |
| 4 | Experiences and UI: PawnData, Experience definition / action set / manager (+ component), settings, world settings, game state, `AsyncAction_ExperienceReady`, asset manager, game instance, local player, HUD, activatable widget, UI manager, UI messaging, WorldActionBase, AddWidgets action |
| 5 | Pawn, controller, input and the GAS wiring: pawn extension, hero component, character, player controller, player state (owns the ASC), game mode, input component, AddInputMapping / AddInputBinds / AddAbilities actions; then the config fragments |

The build order follows compile dependencies: PawnData points at ability sets and the input
config, so those data types build first (stage 3). The architecture is unchanged — GAS is used the
Lyra way, owned by the player state and granted through PawnData and Experience actions, and that
wiring happens in stage 5.

## Minimal versus Lyra

What each piece leaves out, and who adds it later:

| Piece | Left out | Added by |
|---|---|---|
| GameplayMessageRouter | the editor K2 node that adds a typed Payload pin (use `GetPayload` on the proxy) | — |
| CommonUser | online login, privileges, `UCommonSessionSubsystem` (hosting, joining) | the online story (`ue-common-user-online`) |
| CommonGame | async push node, split-screen toggle mode | UI stories (`ue-lyra-ui`) |
| UIExtension | priority ordering of extension entries | UI stories |
| CommonLoadingScreen | hang detection, performance-setting changes while loading | — |
| CommonStartupLoadingScreen | branded startup widget (shows a throbber) | art/UI story |
| GameSettings | detail view, key-rebind rows, visual-data driven tabs | the settings story (`ue-lyra-ui` § settings) |
| GameSubtitles | media subtitles player | the story that plays subtitled media |
| PocketWorlds | alpha-mask capture | the preview-screen story |
| Core | camera modes, health/damage sets, teams, indicators, inventory/equipment, interaction, local/shared settings, cue manager, game phases, bots, replication graph | the story that first needs each, on the same pattern |

## Not here

Assets: experiences, PawnData, input actions and contexts, the root layout and UI policy, dialogs,
the test map. Agents never write `.uasset`; `/lyra-bootstrap` Phase 5 prints the editor checklist.
The project scaffold (`.uproject`, `Target.cs`, the primary module) comes from the editor too.
