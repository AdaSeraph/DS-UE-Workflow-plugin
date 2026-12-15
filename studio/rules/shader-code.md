---
paths:
  - "assets/shaders/**"
  - "Shaders/**"
  - "Plugins/*/Shaders/**"
  - "**/*.{usf,ush}"
---

# Shader Code Standards

All shader source (`.usf`/`.ush` under `Shaders/` or a plugin's `Shaders/`, and
shader source kept in `assets/shaders/`) and every Material authored for the
project must follow these standards to maintain visual quality, performance, and
cross-platform compatibility. Owner: `technical-artist` (the render pipeline,
`<STUDIO>/docs/code-pipeline.md` § Roles); patterns in `/ue-stylized-render-pipeline`,
`/ue-materials-rendering`, `/ue-scene-view-extension`, `/ue-rdg-compute-shaders` and
`/ue-engine-shader-modification`.

## Naming Conventions
- Asset naming: `M_` Material, `MI_` Material Instance, `MF_` Material Function,
  `PP_` post-process material — e.g. `M_Env_Water`, `MI_Env_Water_Lake`
- Global shader source: `[Category][Name].usf` / `.ush` (e.g. `OutlinePass.usf`)
- Use descriptive names that indicate the material purpose

## Code Quality
- All uniforms/parameters must have descriptive names and appropriate hints
- Group related Material parameters by Group/Sort Priority; group shader parameter structs by pass
- Comment non-obvious calculations (especially math-heavy sections)
- No magic numbers — use named constants or documented uniform values
- Include authorship and purpose comment at the top of each shader file

## Performance Requirements
- Document the target platform and complexity budget for each shader
- Use appropriate precision: `half`/`mediump` on mobile where full precision isn't needed
- Minimize texture samples in fragment shaders
- Avoid dynamic branching in fragment shaders — use `step()`, `smoothstep()` and
  `lerp()` (HLSL; the `Lerp` / `If` material nodes in a Material graph)
- No texture reads inside loops
- Two-pass approach for blur effects (horizontal then vertical)

## Cross-Platform
- Test shaders on minimum spec target hardware
- Provide fallback/simplified versions for lower quality tiers
- Document which rendering path the shader targets (Deferred, Forward, Mobile) and whether it assumes Lumen, Nanite or Substrate
- Do not mix shaders for different rendering paths in the same directory

## Variant Management
- Minimize shader variants — each variant is a separate compiled shader
- Document all keywords/variants and their purpose
- Use feature stripping where possible to reduce build size
- Log and monitor total variant count per shader
