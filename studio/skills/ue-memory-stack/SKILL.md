---
name: ue-memory-stack
description: FMemStack bump allocator for per-frame scratch memory. Triggers on FMemStack, FMemMark, TMemStackAllocator, scratch allocator, per-frame allocation, allocation churn in hot paths. 中文触发：内存栈/临时内存/帧内分配/减少堆分配/热路径内存。
user-invocable: true
metadata:
  version: 1.0.0
  verified: 2026-08-09 — API read from UE 5.8.1 engine source Source/Runtime/Core/Public/Misc/MemStack.h
  argument-hint: '[scratch allocation question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-memory-stack/SKILL.md
---

> **DSH invocation:** `/ue-memory-stack [scratch allocation question]`

# FMemStack — 帧内临时内存 / per-frame scratch memory

引擎内部到处在用、但业务代码几乎没人知道的一个设施。

`FMemStack` 是**每线程的 bump 分配器**：分配就是指针往前挪，几乎零成本；
释放是把指针**整体回退**到某个标记处，一次性释放这期间的全部分配。
代价是：**必须严格后进先出，且不调析构函数**。

A per-thread bump allocator. Allocation is a pointer increment; freeing rewinds the
pointer to a mark, releasing everything after it at once. Strictly LIFO, and
**destructors are never called**.

## Activation / 何时用

- Trigger —— profiler 显示热路径上有大量短命的 `TArray` 堆分配
- Trigger —— 需要一个只在**当前函数/当前帧**内存活的临时缓冲
- Trigger —— 读引擎源码时遇到 `FMemMark Mark(FMemStack::Get());` 想知道它在干什么

**不适用**：
- 生命周期跨帧或跨函数的数据 → 普通 `TArray` / `UPROPERTY`
- 元素有**非平凡析构函数** → 别用（析构不会被调用，见下）
- 没测过就想「优化一下」→ 先 profiler，见 `ue-performance-optimization`
- 后台线程的通用并发内存 → `ue-async-threading`

**这是个窄用途设施。** 绝大多数代码用 `TArray` 就对了；只有在 profiler 明确指出
分配开销时才值得引入这个复杂度。

---

## API（对 5.8.1 `Misc/MemStack.h` 核实）

| 类型 | 行号 | 作用 |
|---|---|---|
| `FMemStackBase` | `:77` | 分配器基类 |
| `FMemStack` | `:244` | `TThreadSingleton<FMemStack>` + `FMemStackBase` —— **每线程一个实例** |
| `TMemStackAllocator<Alignment>` | `:390` | 给 `TArray` 用的分配器模板 |
| `FMemMark` | `:505` | RAII 标记，析构时把栈回退到构造时的位置 |

> 注意头文件路径是 **`Misc/MemStack.h`**，不是 `HAL/`（常见的猜错）。

### 规范用法

```cpp
#include "Misc/MemStack.h"

void AMyActor::GatherVisibleThings()
{
    // 标记当前栈位置；Mark 析构时全部回退
    FMemMark Mark(FMemStack::Get());

    // 用 mem-stack 分配器的 TArray —— 元素内存来自栈，不进堆
    TArray<FMyLightweightStruct, TMemStackAllocator<>> Scratch;
    Scratch.Reserve(EstimatedCount);

    for (...)
    {
        Scratch.Add(...);
    }

    DoSomethingWith(Scratch);

}   // Mark 析构 → 一次性回退，零逐元素释放开销
```

引擎里的真实用例（同版本源码）：
`Animation/AnimBoneCompressionCodec.cpp:75`、`Animation/AnimCompressionTypes.cpp:254`、
`Animation/AnimBank.cpp:579` —— 全是 `FMemMark Mark(FMemStack::Get());` 起手。
**动手前读一个真实用例，比读任何说明都快。**

---

## 四条会咬人的约束

1. **不调析构函数。** 栈回退只是移动指针。元素类型必须是平凡可析构的
   （POD 或等价物）。放 `FString`、`TArray`、`TSharedPtr` 进去 = **内存泄漏**。

2. **严格 LIFO。** `FMemMark` 必须按构造的逆序析构。正常写法（栈上的局部变量）
   天然满足；但如果把 mark 存进成员变量或堆对象，就会破坏顺序 —— 别这么做。

3. **每线程独立。** `FMemStack::Get()` 返回**当前线程**的实例。
   **绝不能把 mem-stack 上分配的内存传给另一个线程**，也不能在 A 线程分配、
   B 线程释放。异步任务里要用就在那个线程自己 `Get()`。

4. **不要长期持有。** 分配的内存在 mark 析构后立即失效。指向它的指针/引用
   逃出作用域就是悬垂。**尤其不要把它塞进 lambda 捕获后异步执行。**

---

## Verification Checklist

- [ ] **有 profiler 数据**证明这条路径的堆分配确实是热点 —— 没有就别引入
- [ ] 元素类型**平凡可析构**（没有 `FString` / `TArray` / 智能指针 / 任何自定义析构）
- [ ] `FMemMark` 是**栈上局部变量**，没有存进成员或堆对象（否则破坏 LIFO）
- [ ] 分配与释放在**同一线程**；没有把 mem-stack 内存跨线程传递
- [ ] 没有任何指针/引用/lambda 捕获**逃出 `FMemMark` 的作用域**
- [ ] `#include "Misc/MemStack.h"`（不是 `HAL/`）
- [ ] 有 before/after 实测数据，证明这个复杂度换来了实际收益
- [ ] 若收益不明显 —— **回退到普通 `TArray`**，别为了「用上了高级设施」而保留

## Related skills

- `ue-performance-optimization` — 先测量再优化；本 skill 的前置
- `ue-cpp-foundations` — `TArray` 与分配器、UE 内存与 GC 的常规路径
- `ue-async-threading` — 跨线程内存与生命周期（本 skill 的禁区所在）
- `ue-mass-entity` — 大规模数据的另一条路（结构性方案而非分配器微优化）
