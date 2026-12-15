# Reference project map

The engine-modification approaches, and which project in the collection
demonstrates each.

## Approaches A and B, side by side

**`UnrealEngineRetroreflections/`** — one effect (directional retroreflection)
shipped two ways, which makes it the ideal study of the tradeoff:

- **Option A — drop-in** (`Unreal Engine 5/.../Drop In/Engine/Shaders/Private/ShadingModels.ush`):
  hijacks the Clear Coat shading model, reading the retroreflection mask/depth from
  `GBuffer.CustomData.x/.y`. Works on a binary engine; sacrifices Clear Coat.
- **Option B — custom shading model patch** (`.../Custom Shading Model/*.patch`
  and `*.diff`): adds a real "Retro-reflective" model with "Retroreflection
  Mask/Depth" pins across ~25 engine files. Needs a source build; sacrifices
  nothing. The patch header is a ready-made map of the change surface.

The `README.md` states the choice plainly: Option A for a single drop-in file on
any engine (replaces Clear Coat), Option B (recommended) for a source build with
no sacrifice. Multiple engine versions are shipped separately (4.26, 5.0 EA,
5.0.x, 5.6) — concrete evidence that these edits are version-locked.

## Approach C

**`MooaToon/`** — a production toon/NPR solution built as a maintained **engine
fork**, integrating stylized shading into the `DeferredShadingRenderer` with
Lumen/VSM/RT-shadow compatibility. The repository here is the **distribution and
install tooling** (batch scripts to install/run/update/clean the engine and
project, switch branches, fetch fast GitHub IPs) rather than engine source — which
itself illustrates approach C: a fork is shipped as a precompiled engine plus a
mini package-manager of scripts, not as a drop-in file. See `README.md` for the
feature set (per-light rimlight, ramp/face shadow, anisotropic hair highlight,
outline via overlay material, cinematic exposure).

## Related skills

- **`ue-scene-view-extension`** — the plugin alternative to all of the above; try
  it first when you only need to read the G-buffer and composite.
- **`ue-rdg-compute-shaders`** — standalone GPU compute that doesn't touch engine
  shading.
