# ALS-GASP hybrid contract

Generated assets stay below `/Game/_AnimBuild/als-gasp/`. The GASP base and native linked overlay are separate packages with a declared interface boundary (`Layering_Legs = 0`, `Layering_Pelvis = 0`). No runtime gameplay class or `AnimGraphNode_AnimBuildLayering` is used, and every fix must persist in reproducible builders/recipes/tools (zero isolated `.uasset` hot-edits). All `P0-1..P0-31` single-build gates (`S03d_Mouse_Sway_Small_And_Large`, `P0-28..31` pending Snapshot v4 live verification) and 4-view `SceneCapture2D` `read` visual audits apply.
