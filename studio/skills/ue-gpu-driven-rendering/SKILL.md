---
name: ue-gpu-driven-rendering
description: GPU-driven rendering architecture under Nanite. Triggers on indirect draw, ExecuteIndirect, GPU/compute culling, bindless, meshlet, cluster culling, Nanite internals, draw-call bottleneck, BVH build. 中文触发：GPU 驱动渲染/间接绘制/剔除/无绑定/万物同屏。
user-invocable: true
metadata:
  argument-hint: '[GPU-driven rendering question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-gpu-driven-rendering/SKILL.md
---

> **DSH invocation:** `/ue-gpu-driven-rendering [GPU-driven rendering question]`

# GPU-driven rendering: how the CPU stops being the bottleneck

## Activation / 何时用

- Trigger —— 帧时间瓶颈在 **CPU 提交 draw call**（不是 GPU 着色）
- Trigger —— 需要理解 indirect draw / compute culling / bindless 的原理
- Trigger —— 评估 Nanite 是否已经覆盖了需求

**不适用**：具体 compute pass 写法 → `ue-rdg-compute-shaders`。本 skill 是**原理与判断**，绝大多数情况下结论是「用 Nanite，别自己重建」。


## What this is for

Understanding why Nanite is shaped the way it is, and what it would take to build
GPU-driven submission for a custom pass. This is background architecture — you
rarely implement it wholesale in UE, but you cannot reason about Nanite,
instanced rendering at scale, or custom mesh passes without it.

## The inversion

Classic rendering: CPU walks the scene, culls, sorts, and issues one draw call
per object, binding resources between them. The CPU is the bottleneck and the
GPU idles.

GPU-driven rendering: **the GPU decides its own work.**

- **CPU** shrinks to: upload object data, kick a compute pass, issue a small
  number of indirect draws.
- **GPU** takes over: culling, work generation, and deciding draw parameters.

Reported scale from the reference material: **>1 million objects culled in under
0.5 ms**, and **250,000 draw calls at 60fps+ on Nintendo Switch**.

## The three enabling pieces

### 1. Indirect draw

Draw calls read their parameters — index count, instance count, offsets — from a
**GPU buffer** rather than from the API call. Since a compute shader can write
that buffer, the GPU can decide what to draw without a CPU round trip. This is
the mechanism that breaks the CPU dependency; everything else supports it.

### 2. Compute culling

A compute shader iterates scene objects. For each, it fetches transform and cull
bounds by `ObjectID`, tests visibility (frustum, then typically HZB occlusion),
and **conditionally appends a draw command** to the indirect buffer. Culling
becomes a data-parallel filter over a flat array — exactly the shape GPUs are
fastest at.

Two-phase occlusion culling is the standard refinement: draw last frame's
visible set, build an HZB from it, then test everything against that HZB to catch
newly-visible objects. This is what UE's Nanite and instance culling do.

### 3. Bindless resources

Indirect draw is useless if each object still needs different buffers and
textures bound — binding is a CPU operation and you are back where you started.
Bindless removes it: merge all geometry into a few large buffers, put all
textures in a descriptor heap, and have each draw command carry **indices**
instead of requiring a binding.

`vkCmdBindPipeline` is called out as one of the most expensive per-draw
operations in Vulkan — the point of bindless is that the GPU can index freely
into resources with no state change at all.

**This is the hard prerequisite.** A team that wants GPU-driven rendering but has
not solved bindless will not get there.

## The parallel primitive underneath: BVH construction

Acceleration structures must also be built in parallel or they become the new
bottleneck. The canonical approach (Karras):

1. **Morton codes** — interleave the binary digits of the x/y/z coordinates
   (inserting two gaps after each bit) so that 3D position maps onto a 1D
   Z-order curve. Spatially close objects get numerically close codes.
2. **Parallel radix sort** by Morton code (~0.18 ms for 12K objects on a GTX 690
   in the reference measurement).
3. **Fully parallel hierarchy generation.** Top-down recursive builds starve the
   GPU — the top levels have almost no parallelism. Karras' insight is to
   **number the internal nodes so that any node can determine its own object
   range without knowing anything about the rest of the tree.** All N−1 internal
   nodes are then built simultaneously: each thread binary-searches the Morton
   array for its range, splits at the highest differing bit, and writes its child
   references.

Measured effect: **0.02 ms vs 0.2 ms — a 50× speedup**, purely from maintaining
full occupancy.

**Why this generalizes:** Morton-code ordering plus parallel-sort plus
independent-index-derivation is a *pattern*, not just a BVH trick. It applies to
spatial hashing, cluster assignment, and particle binning — any time you need
spatial structure built on the GPU.

## What this means in UE specifically

- **Nanite is the productized form of this.** Cluster/meshlet hierarchy, GPU
  culling, software rasterization for small triangles, indirect submission. When
  Nanite performance surprises you, the questions to ask are cluster-culling
  questions.
- **You rarely rebuild this yourself.** UE's mesh drawing pipeline, instance
  culling manager, and Nanite already occupy this space. Custom GPU-driven passes
  are justified for genuinely non-standard workloads (huge procedural instance
  sets, custom vegetation/crowd systems) — not for ordinary geometry.
- **The transferable diagnostic:** if your frame is CPU-bound on draw submission,
  the fix is structural (fewer, fatter, indirect draws with GPU culling), not
  incremental (shaving per-draw CPU work).

## Reading order if implementing

1. Indirect draw — get one indirect draw working with CPU-filled parameters.
2. Move parameter generation into a compute shader.
3. Add frustum culling in that compute shader.
4. Add HZB occlusion culling (two-phase).
5. Only then attack bindless — it is the largest structural change.

## Verification Checklist

- [ ] 已用 profiler 确认瓶颈**确实在 CPU draw 提交**（正文 §transferable diagnostic），不是凭感觉
- [ ] 已确认 Nanite / 实例化绘制**不能**覆盖需求——这是自建 GPU 驱动管线的前置条件
- [ ] indirect draw 的参数缓冲由 GPU 写、CPU 不回读（回读会把异步优势抵消）
- [ ] compute culling 的结果与 CPU 侧可见性没有双重裁剪
- [ ] bindless 资源的生命周期与描述符表更新时机明确
- [ ] 有实测的 before/after 帧时间数据


## Sources

- GPU Driven Engines (vkguide) — https://vkguide.dev/docs/gpudriven/gpu_driven_engines/
- Thinking Parallel, Part III: Tree Construction on the GPU (NVIDIA) — https://developer.nvidia.com/blog/thinking-parallel-part-iii-tree-construction-gpu/
- Thinking Parallel, Part I / II (collision detection, tree traversal) — https://developer.nvidia.com/blog/thinking-parallel-part-i-collision-detection-gpu/
