# Substrate materials (UE 5.4+)

> **Provenance.** Ported from `ueboxai/uebox` `resources/skills/ue-material-substrate`
> (+ `nodes.md`, `recipes.md`, `pitfalls.md`, `versions.md`), Apache-2.0, commit `dc7d643`,
> merged 2026-10-21. Upstream states every table was checked against engine source for
> UE 5.4 → 5.8 and every recipe compiled in Substrate-enabled 5.4 and 5.8 editors. **Not
> re-verified here** — apply spans up to the project's pinned version only, and the pinned
> engine's headers win on any conflict. Upstream drove the editor through its own plugin
> tools; the workflow below is rewritten for Epic's MCP toolsets and the editor's Python API.

## The model in one paragraph

A Substrate material is built from **Slabs** — each one physically described layer
(surface reflection plus what lies underneath). **Operators** combine Slabs: side by side
through a mask, stacked as a coat, or faded by coverage. The finished tree plugs into
**one** input on the material output, `FrontMaterial`. Once `FrontMaterial` is wired the
classic output pins (BaseColor, Metallic, Roughness, Normal, Emissive …) stop counting.

## Step 1 decides everything: is Substrate on, and does this material need it?

| State | What it means | Do |
|---|---|---|
| Engine < 5.4 | No Substrate (5.0–5.3 had experimental *Strata*) | Build with classic pins; say which part of the look is lost |
| Substrate off | Every Substrate node and every `FrontMaterial` link is refused | Do not work around it. Tell the user the cost of switching (below) and ask |
| Substrate on, 5.4 / 5.5 | Classic pins are unsupported | Build through `FrontMaterial` |
| Substrate on, 5.6+ | Classic pins still work (hidden conversion) until `FrontMaterial` is wired | Ordinary material → classic pins; layered look → Substrate |

**Substrate being on does not mean every material must use it.** When the user asks for an
ordinary material ("普通的"、"传统做法", plain plastic / metal / translucent) on 5.6+, build it
with BaseColor / Roughness / Opacity — the compiler converts them. Reach for Substrate nodes
when the look needs layers, coats, fuzz, thin film or coloured transmission, or when the
output offers only `FrontMaterial` (5.4/5.5 with Substrate on).

**Switching it on** is `r.Substrate=True` under `[/Script/Engine.RendererSettings]` in
`Config/DefaultEngine.ini` (Project Settings → Rendering → Substrate). It is read only at
startup. Before writing it, tell the user: editor restart, a recompile of **every** shader in
the project, and classic materials start going through conversion. Turning it off later
leaves Substrate-built materials rendering their (usually empty) classic pins — black or
default.

### Status by version

| Version | Status | On in new projects | Classic materials while Substrate is on |
|---|---|---|---|
| 5.0 – 5.3 | named Strata, experimental | no | — |
| 5.4 | experimental / beta | no | engine inserts a `Substrate Shading Models` conversion node on load; saving makes it permanent |
| 5.5 | beta | no | same, also on edit |
| 5.6 | beta | no | asset left alone; compiler converts in the background; output shows classic pins **and** `FrontMaterial` |
| 5.7 | production | yes, unless the template turns it off | same as 5.6 |
| 5.8 | production; adds Toon BSDF (experimental) | yes, unless the template turns it off | same as 5.6 |

Upgrading a project never turns Substrate on by itself. The output node's "Convert To
Substrate" (5.6+) is a one-way explicit conversion; rebuilding with Slabs is the scripted
alternative.

## Driving it from this studio

There is no Substrate-specific tool. Author the graph like any material
(`material-graph-authoring.md` in this folder), with these specifics:

- **Epic MCP connected** (`ue5-mcp` §0): find the material toolset with `list_toolsets` →
  `describe_toolset`, read its node-type and pin listing before writing, and write the
  whole graph in as few calls as the toolset allows. When the toolset has no whole-graph
  write, batch the graph into one `ProgrammaticToolset.execute_tool_script` call.
- **Python fallback** (`unreal.MaterialEditingLibrary`): nodes are
  `unreal.MaterialExpression<NodeType>` (e.g. `MaterialExpressionSubstrateSlabBSDF`),
  created with `create_material_expression`, wired with `connect_material_expressions(from,
  "<out pin>", to, "<in pin>")`, then `recompile_material`. Wiring the root goes through
  `connect_material_property`; **check `hasattr(unreal.MaterialProperty,
  "MP_FRONT_MATERIAL")` before relying on it** — its script exposure is not verified here.
- **Pin names contain spaces** (`Diffuse Albedo`, `Top Thickness`) — write them exactly as
  the node listing prints them. Every BSDF and operator has one output, `Out`.
- **Node settings that are not pins** (`SubSurfaceType`, `bUseParameterBlending`,
  `SubsurfaceProfile`) are properties: over Python, `set_editor_property` with the
  snake_case name (`sub_surface_type`, `use_parameter_blending`). Read the current value and
  its enum type back with `get_editor_property` before writing an enum — do not guess enum
  member spellings.
- **A clean compile is not the result.** Screenshot the object under the level's lighting
  (glass from the side, coats at a grazing angle) and compare with what was asked.
- Changing a material that already exists: list its referencers first; every instance and
  level using it changes. Duplicate it to experiment.

## Pick the building block

| The user wants | Build | Recipe |
|---|---|---|
| plain surface, metal or dielectric | `SubstrateSlabBSDF` (+ `SubstrateMetalnessToDiffuseAlbedoF0` for a metalness workflow) | R1 |
| car paint, lacquer | `SubstrateSimpleClearCoatBSDF`, or two Slabs in `SubstrateVerticalLayering` | R2 |
| skin, wax, jade | Slab with SSS (`SubsurfaceProfile` or `SSS MFP`), Opaque only | R3 |
| velvet, cloth sheen | Slab `Fuzz Amount` / `Fuzz Color` | R4 |
| coloured glass, liquid | Slab + `SubstrateTransmittanceToMFP`, `SubSurfaceType=MSS_SimpleVolume` (5.6+), `SubstrateWeight`, blend `TranslucentColoredTransmittance` | R5 |
| soap bubble, oil slick | `SubstrateThinFilm` into the Slab's `F0` / `F90` | R6 |
| two materials by a mask | `SubstrateHorizontalMixing` | R7 |
| wet / dust / snow coat | `SubstrateVerticalLayering`, top coat faded by `SubstrateWeight` | R8 |
| glowing, unlit | `SubstrateUnlitBSDF` or Slab `Emissive Color` | R9 |
| water, hair, eye | the dedicated BSDF, alone at the root | R10–R12 |
| UI, post process, light function, decal, fog volume | the dedicated node, straight into `FrontMaterial` | R13 |

## Rules the engine enforces

- **`FrontMaterial` takes Substrate data only.** A colour or number wired into it is refused.
  Put a BSDF in between.
- **With `FrontMaterial` wired, the classic output pins are ignored.** Pins that still count:
  `WorldPositionOffset`, `AmbientOcclusion`, `OpacityMask` (Masked), `Refraction`
  (translucent with distortion), `PixelDepthOffset`, `Displacement` (tessellation).
- **Opacity is coverage.** Fade a BSDF with `SubstrateWeight` (`A` = the BSDF, `Weight` 0
  transparent … 1 solid). With `FrontMaterial` wired, the output's `Opacity` pin only
  matters in AlphaComposite. A classic material keeps using `Opacity`.
- **Subsurface scattering needs Opaque or Masked.** On a translucent material the engine
  forces the blend mode back to Opaque.
- **One BSDF output feeds one place.** Wiring the same Slab's `Out` into two operators fails
  to compile — add a second Slab.
- **At most 15 operators + BSDFs, and at most 4 distinct normal/tangent inputs.** Share one
  normal source between Slabs.
- **The domain follows the root.** `SubstrateUI`, `SubstratePostProcess`,
  `SubstrateLightFunction`, `SubstrateConvertToDecal` or `SubstrateVolumetricFogCloudBSDF`
  at the root sets the domain; a Slab at the root of a UI material turns it back into a
  surface material.
- **One material represents one kind of BSDF.** Do not mix Hair, Eye or Water with Slabs.
  In 5.8, Horizontal / Vertical / Add accept only Slabs; earlier versions accept others but
  render them wrong.
- **Never blend Substrate data with math nodes** (Lerp, Multiply, constants on the Substrate
  path) — use operators.

## Blend modes

| Look | Blend mode |
|---|---|
| solid, SSS | Opaque (default) |
| cut-out (leaves, fences) | Masked + wire `OpacityMask` |
| coloured glass, tinted liquid | `TranslucentColoredTransmittance`, coverage via `SubstrateWeight` (accepted only with Substrate on) |
| grey-tinted transparency, cheaper | Translucent |
| glow only | Additive |

## Node reference

Conventions: Substrate-typed inputs (operator inputs) accept only another BSDF or operator;
every BSDF pin is a number. Lengths are **centimetres** (`SSS MFP`, `Top Thickness`,
`Thickness`). `F0` is reflectance straight on — 0.04 for plastic, paint, glass; ~0.02 for
water; for metals F0 is the metal's colour and `Diffuse Albedo` is 0.

### SubstrateSlabBSDF — the workhorse

| Pin | Type | Default | Notes |
|---|---|---|---|
| Diffuse Albedo | float3 | 0.18 | base colour of a dielectric; 0 for metal |
| F0 | float3 | 0.04 | specular colour at normal incidence |
| F90 | float3 | 1 | edge tint; connecting it makes the Slab more expensive |
| Roughness | float | 0.5 | |
| Anisotropy | float | 0 | −1..1; expensive; needs Tangent |
| Normal / Tangent | float3 | vertex | Tangent only used with Anisotropy |
| SSS MFP | float3 | 0 | mean free path in cm; ignored when a Subsurface Profile is set |
| SSS MFP Scale | float | 1 | still applies with a profile |
| SSS Phase Anisotropy | float | 0 | −1..1 |
| Emissive Color | float3 | 0 | |
| Second Roughness / Second Roughness Weight | float | 0 / 0 | second specular lobe (skin, haze) |
| Fuzz Roughness / Fuzz Amount / Fuzz Color | float / float / float3 | = Roughness / 0 / 0 | cloth sheen |
| Glint Density / Glint UVs | float / float2 | 1 (none) / 0 | shows "(Disabled)" when `r.Substrate.Glints` is off |

Settings: `SubsurfaceProfile`, `SpecularProfile` (expensive), `SubSurfaceType` (5.6+:
`MSS_None`, `MSS_Wrap`, `MSS_TwoSidedWrap`, `MSS_Diffusion` default, `MSS_SimpleVolume`
glass-like), `bUseSSSDiffusion` (5.4/5.5 only; replaced by `SubSurfaceType`). A Slab that is
not the bottom of a stack can only use `MSS_SimpleVolume`.

### Other BSDFs

| Node | Pins (defaults) | Notes |
|---|---|---|
| `SubstrateSimpleClearCoatBSDF` | `Diffuse Albedo` (0.18), `F0` (0.04), `Roughness` (0.5), `Clear Coat Coverage` (1), `Clear Coat Roughness` (0.1), `Normal`, `Emissive Color`, `Bottom Normal` (5.6+, needs `r.ClearCoatNormal=1`) | cheaper than two Slabs. **Coverage is how much surface carries the coat, not thickness**; for a thick coat use Vertical layering with `Top Thickness` |
| `SubstrateUnlitBSDF` | `EmissiveColor` (0), `TransmittanceColor` (1 = background fully visible), `Normal` (refraction only) | no lighting; not allowed in `SubstrateSelect` |
| `SubstrateSingleLayerWaterBSDF` | `BaseColor`, `Metallic`, `Specular` (0.5), `Roughness` (0.5), `Normal`, `EmissiveColor`, `TopMaterialOpacity`, `WaterAlbedo`, `WaterExtinction` (1/cm), `WaterPhaseG`, `ColorScaleBehindWater` (1) | root only, Opaque, never parameter-blended |
| `SubstrateHairBSDF` | `BaseColor`, `Scatter`, `Specular` (0.5), `Roughness` (0.5), `Backlit`, `Tangent`, `EmissiveColor` | root only |
| `SubstrateEyeBSDF` | `DiffuseColor`, `Roughness` (0.5), `CorneaNormal`, `IrisNormal`, `IrisPlaneNormal`, `IrisMask`, `IrisDistance`, `EmissiveColor`; setting `SubsurfaceProfile` | root only |
| `SubstrateVolumetricFogCloudBSDF` | `Albedo`, `Extinction` (1/m), `EmissiveColor`, `AmbientOcclusion` (1); setting `bEmissiveOnly` (5.5+) | makes the material Volume domain, Additive |
| `SubstrateToonBSDF` (5.8, experimental) | `BaseColor` (0.18), `Metallic`, `Specular` (0.5), `Roughness` (0.5), `Normal`, `EmissiveColor`, `PatternUVs`, `Anisotropy`, `Tangent`; setting `ToonProfile` | |

### Operators

| Node | Pins | Behaviour |
|---|---|---|
| `SubstrateHorizontalMixing` | `Background`, `Foreground`, `Mix` (0.5) | side by side: Mix 0 = Background, 1 = Foreground; `bUseParameterBlending` |
| `SubstrateVerticalLayering` | `Top`, `Bottom`, `Top Thickness` (0.01 cm) | Top coated over Bottom; `bUseParameterBlending` |
| `SubstrateAdd` | `A`, `B` | adds light energy — not physical, avoid; `bUseParameterBlending` |
| `SubstrateWeight` | `A`, `Weight` (1) | coverage: 1 solid, 0 invisible |
| `SubstrateSelect` (5.6+) | `A`, `B`, `SelectValue` (0); setting `Threshold` (0.5) | picks B when SelectValue > Threshold; always parameter-blended |

Both inputs of Horizontal / Vertical / Add must be connected — a missing one is a compile
error.

### Utility nodes (plain numbers out)

| Node | Inputs (default) | Outputs |
|---|---|---|
| `SubstrateMetalnessToDiffuseAlbedoF0` | `BaseColor` (0.18), `Metallic` (0), `Specular` (0.5) | `DiffuseAlbedo`, `F0` |
| `SubstrateTransmittanceToMFP` | `TransmittanceColor` (0.5), `Thickness` (0.01 cm) | `MFP`, `Thickness` |
| `SubstrateHazinessToSecondaryRoughness` | `BaseRoughness` (0.1), `Haziness` (0.5) | `Second Roughness`, `Second Roughness Weight` |
| `SubstrateThinFilm` | `Normal`, `F0` (0.04), `F90` (1), `Thickness` (1 = 10 µm, 0 = off), `IOR` (1.44) | `Specular Color`, `Edge Specular Color` |

The Slab has no thin-film pins: ThinFilm's two outputs feed the Slab's `F0` and `F90`.

### Dedicated output nodes (straight into `FrontMaterial`)

| Node | Pins | Domain |
|---|---|---|
| `SubstrateUI` | `Color`, `Opacity` (1) | UI |
| `SubstratePostProcess` | `Color`, `Opacity` (1) | Post Process |
| `SubstrateLightFunction` | `Color` | Light Function (forced Opaque) |
| `SubstrateConvertToDecal` | `DecalMaterial` (a Slab, required), `Coverage` (1) | Deferred Decal; must be the root |

**Availability:** every node above exists 5.4 → 5.8 except `SubstrateSelect` (5.6+),
`SubstrateToonBSDF` (5.8) and ClearCoat `Bottom Normal` (5.6+). Pins were not renamed
between 5.4 and 5.8.

## Recipes

Notation: `node(Type, value).OutPin → other.InPin`; every recipe ends with
`… .Out → FrontMaterial`. Swap constants for `ScalarParameter` / `VectorParameter` wherever
the user will tune the value in an instance. On 5.4/5.5 there is no `SubSurfaceType`: for
`MSS_Diffusion` set `bUseSSSDiffusion=true`, for `MSS_SimpleVolume` leave it out (the glass
still compiles and tints, less accurately).

- **R1 Plain surface (metalness).** `BaseColor(VectorParameter).RGB → m2d.BaseColor`;
  `Metallic(ScalarParameter) → m2d.Metallic`; `m2d.DiffuseAlbedo → slab.Diffuse Albedo`;
  `m2d.F0 → slab.F0`; `Roughness(ScalarParameter) → slab.Roughness`. A pure dielectric skips
  `m2d`: colour straight into `Diffuse Albedo`, `F0` left at 0.04.
- **R2 Car paint.** Cheap: one `SubstrateSimpleClearCoatBSDF` (paint → `Diffuse Albedo`,
  base roughness 0.4, `Clear Coat Roughness` 0.03). Layered: base Slab (`F0` = flake colour,
  `Diffuse Albedo` 0, roughness 0.35) into `layer.Bottom`, clear Slab (`Diffuse Albedo` 0,
  roughness 0.02) into `layer.Top`, `Top Thickness` 0.02 — two closures, or one with
  `bUseParameterBlending` on the layer node.
- **R3 Skin, wax, jade.** Opaque/Masked. Slab `SubSurfaceType=MSS_Diffusion`, skin colour →
  `Diffuse Albedo`, MFP (≈1.0, 0.4, 0.25 cm) → `SSS MFP` (or set `SubsurfaceProfile` to an
  existing profile asset), roughness 0.45 → `Roughness` and → `haze.BaseRoughness`;
  `haze.Second Roughness` / `Second Roughness Weight` → the Slab's matching pins.
- **R4 Velvet.** Slab with dark cloth colour, `Roughness` 0.8, `Fuzz Amount` 0.9, sheen
  colour → `Fuzz Color`.
- **R5 Coloured glass.** Blend `TranslucentColoredTransmittance`. Tint →
  `t2mfp.TransmittanceColor`, thickness (cm) → `t2mfp.Thickness`; `t2mfp.MFP → slab.SSS
  MFP`; Slab `SubSurfaceType=MSS_SimpleVolume`, `Diffuse Albedo` 0, roughness 0.02;
  `slab.Out → cov.A`, coverage 1 → `cov.Weight`, `cov.Out → FrontMaterial`. Lower coverage
  for frosted or dirty glass. Cheaper tint without reflections: `SubstrateUnlitBSDF` with
  `TransmittanceColor`, same blend mode.
- **R6 Bubble / oil slick.** `film.Thickness` 0.4, `film.IOR` 1.33; `film.Specular Color →
  slab.F0`, `film.Edge Specular Color → slab.F90`; Slab `Diffuse Albedo` 0, roughness 0.05.
  Bubble: wrap in `SubstrateWeight` (coverage ≈0.2), blend `TranslucentColoredTransmittance`.
  Oil slick: Opaque, no Weight, dark `Diffuse Albedo`.
- **R7 Two materials by a mask.** Steel Slab → `mix.Background`, rust Slab →
  `mix.Foreground`, mask (a texture channel in production) → `mix.Mix`,
  `bUseParameterBlending=true` keeps one closure.
- **R8 Wet / dust / snow coat.** Base Slab → `layer.Bottom`; coat Slab (wet: `Diffuse Albedo`
  0 and low roughness; dust/snow: light and rough) → `cov.A`, mask → `cov.Weight`,
  `cov.Out → layer.Top`, `Top Thickness` ≈0.005, `bUseParameterBlending=true`.
- **R9 Emissive.** Lit + glow: Slab `Emissive Color`. Pure glow: `SubstrateUnlitBSDF.EmissiveColor`.
- **R10 Water.** Opaque; `SubstrateSingleLayerWaterBSDF` alone at the root (`WaterAlbedo`,
  `WaterExtinction`, `Roughness`), no operators around it.
- **R11 Hair / R12 Eye.** Same shape as R10 with `SubstrateHairBSDF` / `SubstrateEyeBSDF`;
  the Eye BSDF also needs its `SubsurfaceProfile`.
- **R13 UI / post / light function / decal.** The dedicated node straight into
  `FrontMaterial`. Decal: Slab → `SubstrateConvertToDecal.DecalMaterial`, mask → `Coverage`,
  decal node → `FrontMaterial`; nothing may come after it.

## Cost

- **Closure ≈ one full lighting evaluation per pixel.** Each Horizontal / Vertical / Add
  without parameter blending adds one. From 5.7 the default per-pixel limit is 4 on Windows
  desktop and 1 on lower platforms; in Blendable GBuffer mode it is always 1.
- **Slab class rises with features:** Simple (albedo, F0, roughness) → Single (F90, Fuzz,
  SSS, second roughness, MFP) → Complex (anisotropy, specular profile, several Slabs, hair,
  eye, toon) → Complex Special (glints). Each step is a more expensive shading path; an
  instruction count does not show this extra lighting work.
- **Game assets:** aim for Simple/Single with one closure — set `bUseParameterBlending` on
  Horizontal / Vertical / Add (the look becomes a blend of parameters instead of two layers
  of light, and usually holds up). Hero assets, automotive and film can afford 2–4.
- **Over budget is not an error at first:** the engine simplifies the material and the
  material editor's Substrate panel says so. It fails only when it still cannot fit.
- **Inspecting cost** is an editor task: viewport Substrate view modes (Material
  Classification, Material Count, Bytes Count) and the material editor's Substrate tab.

## Errors and their fixes

| Error contains | Cause | Fix |
|---|---|---|
| `Missing Foreground/Background/Top/Base/A/B input` | an operator input is empty | connect both; Vertical's bottom pin is `Bottom` |
| `Could not find any Substrate operators or BSDFs` | nothing Substrate reaches `FrontMaterial` | the chain must end in a BSDF or operator |
| `does not support generating/processing/flowing Substrate data` | a math node sits on the Substrate path | blend with operators, never math nodes |
| `Cannot force a cast between non-numeric types` | Substrate data and numbers mixed on one wire | usually paired with the line above |
| `have too many Substrate Operators` | > 15 operators + BSDFs | parameter blending, or merge Slabs |
| `more unique normal/tangent basis than the allowed limit` | > 4 distinct normal/tangent sources | one normal node for all Slabs |
| `not possible to uses a Substrate BSDF ... multiple times` | one BSDF's `Out` wired twice | duplicate the BSDF |
| `Material has no BSDF ... material attributes are enabled` | the material uses MaterialAttributes | turn it off, or rebuild without it |
| `SingleLayerWater BSDF node cannot be used with parameter blending` | water BSDF inside an operator | water alone into `FrontMaterial` |
| `Convert To Decal node must be the root` | an operator after the decal node | decal node straight into `FrontMaterial` |
| `Select node requires both inputs to have a valid local basis` (5.6+) | Unlit BSDF inside Select | use Slabs |
| `Operator %s cannot be used with the following data flowing through` (5.8) | Hair / Eye / Water / Unlit into Horizontal, Vertical, Add or Decal | only Slabs go into those |
| `Static Switch nodes processing Substrate data do not support dynamic branching` (5.8) | switch on Substrate data driven by a runtime value | static parameter or constant |
| `could not be simplified to fit in Substrate per pixel` | over budget after simplification | fewer closures and expensive features |

**Compiles, looks wrong:**

- **Glass opaque or grey** — blend must be `TranslucentColoredTransmittance`, Slab
  `MSS_SimpleVolume` (5.6+) with an MFP from `SubstrateTransmittanceToMFP`, opacity as
  `SubstrateWeight` coverage.
- **SSS does nothing and blend went back to Opaque** — SSS and transparency do not combine;
  use a Simple Volume Slab for translucent media.
- **Layered look collapses into an average** — `bUseParameterBlending` is on; that is the
  trade. Turn it off only if the user accepts the extra closure.
- **Glints show "(Disabled)"** — `r.Substrate.Glints` is off (default from 5.7, on in the
  Windows platform config). Project setting + shader recompile: ask first.
- **UI / post material renders as a lit surface** — a Slab is at the root.
- **Edits to BaseColor etc. do nothing** — `FrontMaterial` is wired; move the input onto the
  Slab (BaseColor → `Diffuse Albedo`, Roughness → `Roughness`, Normal → `Normal`, Emissive →
  `Emissive Color`, Metallic via `SubstrateMetalnessToDiffuseAlbedoF0`, Opacity → a
  `SubstrateWeight`'s `Weight`).

## Project cvars (explain; change only when asked)

| Cvar | Meaning |
|---|---|
| `r.Substrate.ProjectGBufferFormat` (5.7+) | 0 Blendable (fast, one closure, some features off), 1 Adaptive (full features) |
| `r.Substrate.BytesPerPixel` | per-pixel material data budget (default 80; Blendable fixes it at 20) |
| `r.Substrate.ClosuresPerPixel` / `r.Substrate.ProjectClosuresPerPixel` (5.7+) | layers of light a pixel may carry |
| `r.Substrate.Glints` | glint flakes; default off from 5.7 |
| `r.Substrate.OpaqueMaterialRoughRefraction` | rough refraction between stacked layers, experimental |
| `r.Substrate.ShadingQuality` | meaning flipped in 5.7: now 0 approximate, 1 accurate |

## Hand to the user (not scriptable here)

Creating Subsurface / Specular Profile assets (a Slab can point at an existing one), the
editor's one-way "Convert To Substrate", material layer stacks
(`r.Substrate.EnableLayerSupport`, experimental), and per-platform budget cvars — each
affects the whole project, so the user decides.
