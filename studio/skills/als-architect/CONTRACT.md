# ALS architecture contract

Generated assets stay below `/Game/_AnimBuild/als/`. Curves, sync markers, state transitions, and overlay clips are authored on generated copies (with clean-room `IK-Retarget` for any cross-skeleton clips). The source mount is never edited, and every fix must persist in builders/recipes/tools (zero isolated `.uasset` hot-edits).

The contract requires a real state machine with full `P0-1..P0-31` single-build verification + 4-view `SceneCapture2D` `read` visual confirmation (strictly protecting user-verified ALS behaviors while tracking `P0-29` `Slide -> Stand/Move` smooth exit and `P0-30` Jump-less Slide cancel as Snapshot v4 pending live verification) and does not accept an empty helper graph, a static hotkey asset, or an unconnected extension node as completion.
