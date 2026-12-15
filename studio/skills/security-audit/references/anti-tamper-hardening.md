# Anti-Tamper Hardening — UE 5.8, scope-tiered
# 防篡改加固 —— UE 5.8，按项目范围分级

> **Provenance.** The threat-model taxonomy and detection-decision discipline in §1 and §4
> are distilled from [`gmh5225/awesome-game-security`](https://github.com/gmh5225/awesome-game-security)
> (skills `anti-cheat`, `research-rigor`, MIT © 2022 gmh, fetched 2026-08-09), rewritten and
> cut to what a single-player UE title can act on. The upstream `anti-cheat` skill is ~980
> lines covering EAC / BattlEye / Vanguard / VAC internals, kernel callbacks, DMA and
> hypervisor detection. **Pull it in full only when this project actually ships multiplayer** —
> see §5.
>
> **来源说明。** §1 与 §4 的威胁模型分类与检测判定纪律取自上游 MIT 项目，已改写并裁剪到
> 单机 UE 项目能落地的范围。上游全文约 980 行（内核回调 / DMA / hypervisor 检测），
> **等项目真上联机再整份拉取**。

> **All UE APIs below verified against the 5.8.1 source build** at
> `<STUDIO>/engine-reference/unreal/engine-path.local` on 2026-08-09.
> 以下 UE API 均已对 5.8.1 源码构建核实。

---

## 1. Decide the tier before spending anything / 先定级，再花力气

Effort spent above your tier is waste; effort below it is negligence.
高于所处层级的投入是浪费，低于则是失职。

| Tier | Condition | What is actually worth doing |
|---|---|---|
| **T0 — Single-player, offline** | No `OnlineSubsystem` / `OnlineServices` / `EOSSDK` in `<UPROJECT>` | Save integrity only (§2). Make tampering **fail closed**, not undetected. Nothing else. |
| **T1 — Leaderboards / achievements / cloud saves** | Any score or progression reaches a backend | T0 + server-side plausibility bounds on every submitted value; never let the client assert "unlocked". |
| **T2 — Co-op / PvE with shared state** | Players share a session | T1 + server authority (§3). Listen-server host is trusted-by-construction; say so in the ADR. |
| **T3 — Competitive PvP** | Player-vs-player with stakes | T2 + third-party AC (EAC via EOS is free with UE) + telemetry (§4). Only here does kernel AC earn its cost. |

**Determine the tier before spending anything.** Read `<UPROJECT>`'s plugin list and grep
`Source/**` for `UFUNCTION(Server|Client|NetMulticast)` outside engine plugins. State the tier
and the evidence in the report; re-run the decision whenever an online plugin is added.

**Do not mistake `NetworkPrediction` for multiplayer** — Mover depends on it, so a strictly
single-player project can have it enabled and still be T0.
**先判层级再花力气**：`NetworkPrediction` 只是 Mover 的依赖，不构成联机。

---

## 2. Save integrity (T0 — where this is the entire job)

### The default is plaintext and unsigned / 默认明文、无签名

`UGameplayStatics::SaveGameToSlot` (`Kismet/GameplayStatics.h:1167`) hands bytes to
`ISaveGameSystem::SaveGame` (`Runtime/Engine/Public/SaveGameSystem.h:52`). The stock
`FGenericSaveGameSystem` (same header, line 110) writes them **raw** to
`Saved/SaveGames/<Slot>.sav`. There is no checksum, no signature, no obfuscation.
A hex editor finds a `float Currency` in seconds.

### Goal: fail closed, not "unhackable" / 目标是失败即拒绝，不是不可破

A local attacker on their own machine always wins eventually. The realistic goals are:

1. **Casual save editing costs more than it's worth** — a hash check defeats hex-editor edits.
2. **A tampered save never becomes a corrupt save.** The expensive failure is not a player
   with infinite gold; it is a player whose file no longer loads and who files a bug.
3. **Detection is recorded, not punished.** In single-player there is nobody to ban.

### Pattern: versioned + hashed `USaveGame` / 版本化 + 摘要

```cpp
// Verified APIs: UObject::Serialize(FArchive&) — CoreUObject/Public/UObject/Object.h:388
//                FSHA1::HashBuffer(const void*, uint64) -> FSHAHash — Core/Public/Misc/SecureHash.h:375
UCLASS()
class UMyGameSaveGame : public USaveGame
{
    GENERATED_BODY()
public:
    UPROPERTY() int32 SaveVersion = kCurrentSaveVersion;  // bump on every field change
    UPROPERTY() FString IntegrityHash;                    // over the payload, excluding itself

    virtual void Serialize(FArchive& Ar) override
    {
        Super::Serialize(Ar);
        if (Ar.IsLoading())
        {
            // 1. Reject unknown-future versions outright. 2. Migrate known-old ones.
            // 3. Recompute the hash over the payload and compare.
            // 4. On mismatch: log, refuse the slot, offer the backup — never partially apply.
        }
    }
};
```

**Rules / 规则**

- **Clamp on apply, not only on load.** A save that passes the hash can still carry a value
  your later code never anticipated. Bound-check where the value enters gameplay.
  在应用时钳制，不只在加载时。
- **Version every field change.** An unversioned archive lets a forged old save skip newer
  fields and inherit whatever the constructor left behind.
- **Keep one rolling backup** and swap to it on integrity failure. This is what turns a
  tamper detection from a support ticket into a non-event.
- **The hash is not a signature.** It stops a hex editor, not someone who reads your binary.
  Do not describe it as security in the ADR — describe it as *corruption and casual-edit detection*.
  摘要不是签名——对付十六进制编辑器，不对付读你二进制的人。

### If you go further: encryption / 若要再进一步：加密

`FAES::EncryptData(uint8* Contents, uint64 NumBytes, const FAESKey&)` — `Core/Public/Misc/AES.h:68`
(block size 16, line 21). **The key ships inside your binary.** AES here raises the bar from
"hex editor" to "attach a debugger once, dump the key, share it on a forum". That is a real
but one-time increase. Do not adopt it believing it is confidentiality.
密钥随二进制发布——AES 只把门槛从"十六进制编辑器"抬到"调试器 dump 一次密钥"。

---

## 3. Server authority (T2+, design-ahead only)

Not audit findings today. Recorded so the architecture does not have to be retrofitted.
今天不作为审计发现，只为架构不必回头返工。

- Every `UFUNCTION(Server, ...)` carries `WithValidation` and a **real** `*_Validate` body.
  The engine's own reference implementation is `ACharacter::ServerMove_Validate`
  (`GameFramework/Character.h:401`). A `_Validate` that returns bare `true` is a defect.
- Gate mutations on `HasAuthority()` / `ROLE_Authority`.
- `DOREPLIFETIME_CONDITION(..., COND_OwnerOnly)` for per-player-private data. Unconditional
  replication of other players' state is a wallhack you shipped yourself.
- GAS: clamp in `UAttributeSet::PreAttributeChange` **and** `PostGameplayEffectExecute`.
  The client predicts; the server decides.
- Cap length on every string/array RPC parameter before use. An unbounded reliable RPC is
  a free client-disconnect DoS.

---

## 4. If you ever build detection: keep the layers apart

Distilled from upstream `research-rigor`. This is the part that generalises beyond
anti-cheat — it is the same discipline as this project's verify-against-source rule.
这部分可推广到反作弊之外，与 studio "对源码核实"是同一种纪律。

**observation → finding → attribution → decision.** Never collapse them.
**观察 → 发现 → 归因 → 决策**，四层绝不合并。

- An anomaly or hash mismatch is a **finding** under stated measurement assumptions.
  It is not proof of cheating, and it does not identify who did it.
  哈希不匹配只是「发现」，不等于作弊，更不等于确定了是谁。
- Before calling an invariant violation malicious, exclude the boring causes: rollback,
  retry, reconnect, replication delay, legitimate transition, admin/test path, stale
  baseline, and **your own bug** — which is by far the most likely.
- Record what is *server-observed* vs *client-reported*. Client reports are adversarial input.
- A score in `[0,1]` is not a probability unless you calibrated it on held-out representative data.
- Never turn missing data into a clean result. "No signal observed within scope" ≠ "clean".
  缺数据不等于干净。

---

## 5. When multiplayer lands, pull the full upstream

Trigger: an `OnlineSubsystem` / `OnlineServices` / `EOSSDK` entry appears in
`<UPROJECT>`, **or** any `UFUNCTION(Server|Client|NetMulticast)` is authored
outside engine plugins.

Then run:

```bash
npx skills add https://github.com/gmh5225/awesome-game-security --skill anti-cheat-systems
```

and re-run `/skill-hunt vendor gmh5225/awesome-game-security/anti-cheat` to absorb it under
this project's conventions. Relevant upstream sections at that point: EAC/BattlEye/Vanguard
architecture comparison, telemetry pipeline design, and detector evaluation (FPR/FNR,
review-volume budgeting). Note that EAC is available at no cost through Epic Online Services
for UE titles — evaluate that before any third-party contract.

**Do not absorb it before that trigger.** 980 lines of kernel-driver and DMA research in a
141-skill library dilutes `description`-based routing for every other skill.
**触发前不要吸收** —— 会稀释全库的 description 路由准确度。

---

## See also

- `<STUDIO>/skills/ue-save-game-system/SKILL.md` — this project's save architecture
- `<STUDIO>/skills/ue-thirdparty-library/SKILL.md` — vendoring rules for Category 6
- `<STUDIO>/skills/learn-engine-api/SKILL.md` — verify any API above before writing code
- `<STUDIO>/agents/security-engineer.md` — the UE 5.8 mapping table
