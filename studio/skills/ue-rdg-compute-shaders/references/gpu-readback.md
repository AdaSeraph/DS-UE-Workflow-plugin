# Getting GPU results back to the CPU without stalling

## The sync-point problem

The GPU runs one to several frames behind the CPU. If, on the game thread, you
`Lock()` a buffer or read a render target's pixels *now*, the CPU must block
until the GPU has finished producing them — a **sync point** that drains the
pipeline and causes a hard frame-rate cliff. The `LXR` real-time light-detection
system exists precisely because the naive "read the render target on the game
thread" approach was unusable for a per-frame stealth visibility check.

The fix is always the same shape: **enqueue a copy of the GPU result into a
readback object as part of the graph, then poll it on a later frame** and hand
the value to the game thread once it is ready. You trade a few frames of latency
(fine for analysis, detection, adaptive systems) for zero stall.

## Pattern A — one-shot self-polling readback

Best for occasional, fire-and-forget work (a Blueprint "compute this" node, a
tool action). Compact and self-contained. From the `ComputeShaderDemo` project:

```cpp
// After adding the compute pass that fills OutputBuffer:
FRHIGPUBufferReadback* Readback = new FRHIGPUBufferReadback(TEXT("MyReadback"));
AddEnqueueCopyPass(GraphBuilder, Readback, OutputBuffer, 0u);   // copy happens in-graph

auto RunnerFunc = [Readback, AsyncCallback](auto&& Self) -> void
{
    if (Readback->IsReady())                       // non-blocking check
    {
        int32* Buf = (int32*)Readback->Lock(1);
        int Result = Buf[0];
        Readback->Unlock();

        AsyncTask(ENamedThreads::GameThread, [AsyncCallback, Result]()
            { AsyncCallback(Result); });           // deliver on the game thread
        delete Readback;
    }
    else
    {
        // not ready yet — re-check next render-thread tick
        AsyncTask(ENamedThreads::ActualRenderingThread, [Self]() { Self(Self); });
    }
};
AsyncTask(ENamedThreads::ActualRenderingThread, [RunnerFunc]() { RunnerFunc(RunnerFunc); });
```

The recursive lambda re-queues itself on the rendering thread until the copy
lands, then marshals the result to the game thread. Nothing ever blocks.

## Pattern B — production, per-frame readback (fence-guarded)

For something running **every frame** you don't want to `new`/`delete` a readback
object each time or risk reading before the copy completes across engine
versions. The `LXR-Flux` project wraps this in a small `FLXRBufferReadback`
helper and guards readiness with a GPU fence. The shape:

```cpp
// --- dispatch frame: enqueue copy + write a fence, mark in-flight ---
DispatchParams->DataReadbackBuffer = MakeUnique<FLXRBufferReadback>(TEXT("ReadBack"));
DispatchParams->DataReadbackBuffer->EnqueueCopy(GraphBuilder, OutDataBuffer, NumBytes);
DispatchParams->bReadbackInFlight.Store(true);

GraphBuilder.AddPass(RDG_EVENT_NAME("Finalize"), ERDGPassFlags::NeverCull,
    [DispatchParams](FRHICommandListImmediate& RHICmdList)
    { if (DispatchParams->Fence.IsValid()) RHICmdList.WriteGPUFence(DispatchParams->Fence); });

// --- later frames (render thread): poll, then read once ready ---
void BeginPollingReadback_RenderThread(TSharedPtr<FParams> P)
{
    check(IsInRenderingThread());
    if (IsEngineExitRequested() || !P->bReadbackInFlight.Load() || !P->DataReadbackBuffer) return;

#if ENGINE_MAJOR_VERSION == 5 && ENGINE_MINOR_VERSION < 5
    const bool bReady = P->Fence.IsValid() && P->Fence->Poll();
#else
    const bool bReady = P->DataReadbackBuffer->IsReady();
#endif
    if (!bReady) return;

    const uint32* Data = (const uint32*)P->DataReadbackBuffer->Lock(NumBytes);
    // ... decode Data into P->Output ...
    P->DataReadbackBuffer->Unlock();
    P->DataReadbackBuffer.Reset();
    P->bReadbackInFlight.Store(false);
}
```

Key ideas worth copying:

- **A version-guarded wrapper.** `FRHIGPUBufferReadback` (5.5+) vs a staging
  buffer + `FRHIGPUFence` on older versions — hide the difference behind one
  small class (`EnqueueCopy` / `IsReady` / `Lock` / `Unlock` / `Reset`) so call
  sites stay clean.
- **An `in-flight` flag** (atomic) so you never enqueue a second copy before the
  first is consumed, and never poll a buffer that isn't pending.
- **Encode floats as scaled integers** when the shader accumulates with atomics
  (e.g. `InterlockedAdd` needs `uint`): multiply by a `LUMINANCE_SCALE` in the
  shader, divide back on the CPU. The `LXR-Flux` `Analyze.usf` does exactly this
  to sum radiance across the frame.
- **Ping-pong / ring the target** if you sample from a render target that is also
  being written, to avoid reading a half-written frame.

## Choosing

Use **A** for one-shot or infrequent readback where simplicity wins. Use **B**
when the readback runs continuously and you care about steady frame time, version
robustness, and never overlapping two copies. Either way the rule is absolute:
**never block the game thread waiting on the GPU.**
