---
name: ue-mobile-tbdr-perf
description: GPU performance on tile-based (mobile/Quest) renderers and shader-level optimization. Triggers on TBDR, bandwidth, load/store actions, MSAA on mobile, Early-Z, HSR, discard cost, occupancy, register pressure, shader ISA. 中文触发：移动端优化/带宽/占用率/寄存器压力/着色器汇编。
user-invocable: true
metadata:
  argument-hint: '[TBDR or shader-cost question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-mobile-tbdr-perf/SKILL.md
---

> **DSH invocation:** `/ue-mobile-tbdr-perf [TBDR or shader-cost question]`

# Tile-based GPUs and shader-level performance

## Activation / 何时用

- Trigger —— 目标平台含移动端 / TBDR GPU，需要理解 tile 成本模型
- Trigger —— 桌面端直觉在移动端失效（alpha test、MSAA 的成本反转）
- Trigger —— 读 shader 汇编评估真实指令数

**不适用**：项目没有移动端目标平台时（看 `project.yaml` `platform.*`），本 skill 只作原理参考——其中「读汇编看真实指令数」「分支成本来自发散而非分支本身」两条对 PC 同样成立。


## What this is for

Desktop intuition is actively wrong on mobile. Two models you need:

1. **Tile memory** — why bandwidth, not ALU, is the mobile constraint.
2. **Wave occupancy vs register pressure** — why "optimize the shader" is
   ambiguous until you know which of two opposite strategies you need.

## Part 1: the tile cost model

A tile-based GPU renders the screen in small tiles held in fast on-chip memory:

```
1. LOAD   existing attachment contents from main memory → tile memory
2. RENDER all triangles touching that tile, entirely on-chip
3. STORE  results from tile memory → main memory
```

**Steps 1 and 3 are the bandwidth cost. Step 2 is nearly free by comparison.**

Critically, **step 1 is usually pointless** — you are about to overwrite the
whole attachment anyway. A Load you didn't need is pure wasted bandwidth,
repeated for every tile, every frame.

### The rules that follow

**Kill unnecessary Loads**
- Explicitly clear or invalidate every attachment after binding and *before* the
  first draw.
- Vulkan: set `loadOp` correctly. OpenGL: `glClear` or `glInvalidateFramebuffer`.
- Beware anything that triggers an **implicit flush before your invalidate**
  (a timer query is the classic offender) — it defeats the optimization silently.

**Kill unnecessary Stores**
- Invalidate attachments you will not read afterwards — MSAA buffers and depth
  attachments are the usual candidates.
- Vulkan: `VK_ATTACHMENT_STORE_OP_DONT_CARE`.
- **For MSAA, store only the resolved single-sample result, never the subsamples.**

**UE mapping (verified, UE 5.8.1 `RHIDefinitions.h`):** `ERenderTargetLoadAction`
is `ENoAction` / `ELoad` / `EClear`.
- `ENoAction` — "contents are undefined, existing content not preserved" → this
  is your no-Load path.
- `ELoad` — "existing contents are preserved" → **this is the expensive one on
  tilers.** Every `ELoad` you don't need is a full attachment read.

Anything that splits one logical pass into several RenderPasses forces a
Store+Load round trip at the seam. **On mobile, merging render passes matters
more than merging draw calls.**

**You cannot infer loads/stores from source — profile.** There is no reliable way
to know whether they are happening except a GPU profiler (`ovrgpuprofiler`,
GPU systrace, or the vendor tool for your chip).

### Two desktop intuitions that invert

- **Alpha test / `discard` is a *negative* optimization on tilers.** It defeats
  hidden-surface removal and Early-Z, because the GPU can no longer know a
  fragment's depth before running the shader. On desktop alpha-test beats
  alpha-blend; on mobile it is frequently the reverse.
- **MSAA is comparatively cheap on tilers** (resolve happens on-chip) and
  expensive on immediate-mode desktop GPUs. Opposite of the desktop instinct —
  *provided* you don't store the subsamples.

## Part 2: latency hiding — two strategies that conflict

A GPU hides memory latency two ways, and **they compete for the same resource**:

**Instruction-level.** Issue several independent ALU ops on different registers
before waiting on a load. Exploits parallelism *within* one wave. Needs **more
registers** to keep results in flight.

**Wave-level occupancy.** Run many wavefronts per compute unit; when one stalls
on memory, another executes. Needs **fewer registers per wave** so more waves fit.

**Register pressure and occupancy are directly opposed.** "Use fewer registers"
and "unroll to hide latency" are contradictory advice, and which one is right
depends on your shader's structure:

| Shader shape | Right strategy |
|---|---|
| Many **independent** texture reads, moderate ALU (post-process, blur, sampling) | Instruction-level — prioritize register efficiency, let ILP hide latency |
| **Data-dependent control flow** — branch on a texture result, loops with immediate dependencies, ray marching, ray tracing, deferred shading with branches | Occupancy — minimize per-wave registers so more waves hide the stalls |

**How to decide:** read the ISA disassembly and count ALU cycles between memory
operations and the `s_waitcnt` that consumes them. Plenty of ALU in between →
ILP is already working, optimize registers. Waits landing immediately after
loads → you need occupancy.

## Part 3: reading shader assembly

- Instructions are prefixed **`v_` (vector)** — one value per thread, 64 per
  wavefront — or **`s_` (scalar)** — one value shared by the whole wave.
  Constant-buffer reads are scalar; per-pixel colour math is vector. Moving work
  from vector to scalar is a real win.
- **`float4` multiply looks like one HLSL instruction and is four in assembly.**
- `tan()`, integer division and similar expand into many instructions.
- **Branch cost comes from divergence, not from branching.** If every thread in
  the wave takes the same path, the compiler removes the branch overhead
  entirely. Restructuring a conditional often turns it into a `v_cndmask`
  conditional move with no branch at all.

## Working method

1. Profile first — establish whether you are bandwidth-bound or ALU-bound. On
   mobile, assume bandwidth until proven otherwise.
2. If bandwidth: audit render passes for `ELoad` and unnecessary stores, and
   count pass transitions. Merge passes.
3. If ALU: get the ISA, classify the shader by the table above, then optimize in
   the correct direction.
4. Re-profile. Register/occupancy changes are non-monotonic — the compiler may
   undo your change or spill.

## Verification Checklist

- [ ] 确认目标平台**确实是 TBDR** —— PC 桌面 GPU 不适用本 skill 的 tile 成本模型
- [ ] 每个 render pass 的 load/store 动作显式确认（不必要的 store 是 TBDR 主要浪费源）
- [ ] MSAA 只 store 解析后的单采样结果，不 store 子采样
- [ ] 没有滥用 alpha test / `discard` —— 在 TBDR 上它破坏早期深度剔除，是**负优化**
- [ ] shader 复杂度以**汇编指令数**判断，不是 HLSL 行数
- [ ] 分支优化针对的是发散，不是分支本身


## Sources

- Loads, Stores, Passes, and Advanced GPU Pipelines (Meta) — https://developers.meta.com/horizon/blog/loads-stores-passes-and-advanced-gpu-pipelines/
- GCN: two ways of latency hiding and wave occupancy (Bart Wroński) — https://bartwronski.com/2014/03/27/gcn-two-ways-of-latency-hiding-and-wave-occupancy/
- How to read shader assembly (Interplay of Light) — https://interplayoflight.wordpress.com/2021/04/18/how-to-read-shader-assembly/
- GPU architecture resources — https://interplayoflight.wordpress.com/2020/05/09/gpu-architecture-resources/
- Life of a Triangle (NVIDIA) — https://developer.nvidia.com/content/life-triangle-nvidias-logical-pipeline
- UE 5.8 source: `Engine/Source/Runtime/RHI/Public/RHIDefinitions.h`
