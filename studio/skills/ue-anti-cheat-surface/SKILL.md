---
name: ue-anti-cheat-surface
description: UE attack surface and server-authority design constraints. Triggers on anti-cheat, tamper, exploit, trust boundary, server authority, pak encryption, SDK dumper, UE4SS, save tampering, Shipping hardening. 中文触发：反作弊/外挂/篡改/存档被改/资产被扒/服务器权威/信任边界。Audit report → /security-audit.
user-invocable: true
metadata:
  version: 1.0.0
  risk: safe
  engine: UNVERIFIED (upstream targets UE4–UE5.3) — 核实前不进 Loading Table
  provenance: gmh5225/awesome-game-security（⭐3.3k, CC0）的 `Game Engine Protection:Unreal` 与 `anti-cheat-systems` / `game-engine-resources` 两条 agent skill — 吸收于 2026-08-09。 仅取防守向；`dma-attack-techniques` / `windows-kernel-security` / `game-hacking-techniques` / `mobile-security` / `reverse-engineering-tools` 五条**明确未收**（见 §拒收边界）。
  upstream-license: MIT（2026-08-09 实取 LICENSE 与 GitHub API 双向确认； 注意**不是** awesome list 常见的 CC0，转述其内容时按 MIT 保留归属）
  argument-hint: '[attack surface or trust-boundary question]'
  allowed-tools: Read, Glob, Grep
  model: sonnet
  portability: universal
  source-format: claude-code-skill
  source-path: .claude/skills/ue-anti-cheat-surface/SKILL.md
---

> **DSH invocation:** `/ue-anti-cheat-surface [attack surface or trust-boundary question]`

# UE Anti-Cheat Surface — UE 攻击面与信任边界

> ⚠️ **未对 UE 5.8 核实。** 本文的机制取自上游 `gmh5225/awesome-game-security`，其 UE 条目
> 成文于 UE4–UE5.3 时代。**引用其中任何引擎 API / 配置键前，先跑 `/learn-engine-api`**，
> 对 `engine-path.local` 指向的真实头文件确认。本文刻意把这类断言写成**待核对项**而非结论，
> 每条都注明去哪个源文件看——照抄结论正是这类外部内容最容易坑人的地方。

这条 skill 回答一个问题：**UE 这个引擎，天然把什么东西送到了攻击者手里？**
不是"怎么防作弊"（那要买 EAC/BE），是**设计阶段就别把命门放在客户端**。

按项目的联机状态读本文（`project.yaml` 的平台与联机字段、架构 ADR）。本文按
「**联机即使尚未实现，也现在就把信任边界定死，别等做了联机再返工**」组织——§2 是现在就要遵守的设计约束，
§3 是单机也已经在暴露的面。

## Activation / 何时用

- **Mandatory** —— 设计任何**玩家可获益**的系统时（GAS 属性、经济、进度、掉落、伤害结算）。
  联机没做不等于可以先写成客户端权威——**那是最贵的返工**。
- **Mandatory** —— 新增任何从磁盘或网络读入并**据以改变游戏状态**的路径（SaveGame、DataTable 热更、RPC）
- Trigger —— 出现"客户端算好结果发给服务器"的接口形状
- Trigger —— 讨论 pak 加密 / 资产保护 / 防扒模型 / Shipping 构建加固
- Trigger —— 有人提议用混淆、加壳、反调试来"解决"作弊

**不适用**：
- **跑一次完整审计并产出报告** → `/security-audit`（本条是它的知识源，不是它的替代）
- **复制/RPC 的具体写法** → `ue-network-replication`；GASP 联机分层 → `ue-gasp-multiplayer-replication`
- **SaveGame 的实现机制** → `ue-save-game-system`（本条只管它的**篡改面**）
- **GAS 属性/技能怎么写** → `ue-gameplay-abilities`（本条只管**谁有权改它**）
- 内核态/DMA/虚拟化检测、外挂实现、脱壳、移动端 RE → **本 skill 不收**，见下方拒收边界

---

## 0. 拒收边界 / What this skill deliberately excludes

上游那 9 条 skill 里有 5 条是**攻击方与反作弊厂商**的活，与"做一款游戏"无关。
收进来只会稀释 145 条库的路由准确度，并把 agent 引向和"做一款游戏"无关的方向。

| 未收 | 为什么与做游戏无关 |
|---|---|
| `dma-attack-techniques` | PCIe FPGA 读内存。防它要硬件级遥测，是 EAC/Vanguard 的产品，不是游戏代码能做的 |
| `windows-kernel-security` | PatchGuard / DSE / MMVAD / 恶意驱动检测。要签名内核驱动，游戏代码不发驱动 |
| `game-hacking-techniques` | 外挂实现视角。防守只需要知道**结论**（客户端内存全可改），不需要实现路径 |
| `mobile-security` | Frida / Zygisk / root 绕过。移动端项目另找专门方案；PC 项目用不上 |
| `reverse-engineering-tools` | 脱壳、dump 修复、反分析对抗。同上，是攻方/厂商工具链 |

**判据**：一条知识若不能改变游戏**代码或设计**的写法，就不收。
上面 5 条改变不了 `<SOURCE_ROOT>/` 里的任何一行。

---

## 1. 第一性原理：UE 把什么免费送给了攻击者

UE 的反射系统是它最大的工程优势，也是它最大的信息泄漏面。**这不是 bug，是设计。**

**客户端进程内的一切都是攻击者的。** 内存、显存、磁盘上的 pak、网络包——
玩家的机器上没有秘密。所有"保护"客户端的手段（加密、混淆、加壳、反调试）
都只是**抬高时间成本**，从不构成安全边界。

由此得到唯一有效的分界线：

> **能被玩家获益的判定，必须在玩家控制不到的地方做出。**
> 联机 = 服务器；单机 = 无处可躲，因此单机的目标不是"防住"，是**别让作弊污染到别人**
> （排行榜、成就、云存档、未来的联机迁移）。

---

## 2. 服务器权威：现在就要定死的信任边界（联机前置）

工程若采用 **GAS（技能/属性）+ Mover NetworkPrediction（移动）** 这类组合，
两套都是**客户端预测 + 服务器裁决**模型——预测本身不是漏洞，**把预测结果当结论才是**。
（先读工程的架构决策记录确认走的是哪套；没有记录就 grep `<UPROJECT>` 的插件列表。）

### 2a. 三条不可越界的规则

- **客户端只发"意图"，永不发"结果"。**
  合法：`ServerRPC_RequestAttack(TargetId, InputTimestamp)`。
  非法：`ServerRPC_ApplyDamage(TargetId, 87.5f)`。
  **违反后果：伤害数值直接由客户端决定，作弊者改一个浮点数就是一击必杀，且服务器无从察觉——
  因为服务器从未独立算过这个数。**

- **服务器永不信任客户端报告的位置，只信任输入。**
  Mover/NetworkPrediction 的模型是客户端跑输入、服务器重跑同一份输入并纠正。
  若哪里出现"直接采信客户端 `SetActorLocation` 的结果"，瞬移/穿墙就是零成本的。
  **典型实例**：Mover 系的战斗 Pawn 通常在构造函数里 `SetReplicateMovement(false)`——
  因为 NetworkPrediction **自管复制**，与 `AActor::bReplicateMovement` 冲突（两者同开会互相打架）。
  关掉它同时也意味着：**移动的唯一真相源是 NetworkPrediction 的输入流**，别再从别处旁路写位置。
  先 grep 项目的 Pawn 构造函数确认走的是哪套模型，再判定旁路写入是不是缺陷。

- **GAS 属性的最终值只在服务器结算。**
  客户端预测 GE 是为了手感，服务器的 `PostGameplayEffectExecute` 才是账本。
  钳位（clamp）必须在 `PreAttributeChange` / `PostGameplayEffectExecute`，
  **不能只在 UI 层钳**——UI 是客户端的，钳了也白钳。
  详见 `ue-gameplay-abilities`。

### 2b. RPC 输入验证清单（每个 Server RPC 都要过）

`UFUNCTION(Server, Reliable, WithValidation)` 的 `_Validate` 只挡**格式**，挡不住**语义**。
两层都要：

| 层 | 查什么 | 漏了会怎样 |
|---|---|---|
| `_Validate` | 参数范围、指针非空、枚举合法 | 崩服务器（DoS），或触发未定义行为 |
| `_Implementation` 开头 | **调用者是否有资格现在做这件事**：冷却是否真的到了、目标是否在合理距离、状态机是否允许 | 加速外挂、超距攻击、状态跳跃——格式全合法，语义全非法 |

**最常被漏的是第二层。** 冷却若只由客户端的 Ability 计时器控制，
服务器不独立校验，连发就是免费的。

### 2c. 上游的三个可参考实现（**未审计，仅作设计参考**）

上游列表里与"服务器权威 + 输入流"模型同构的三个，值得读设计而非抄代码：

- `violetweather/Certael` —— 服务器权威反作弊框架，带 Unreal adapter。看它怎么划分"哪些判定必须上服务器"
- `vul-os/magnetite` —— **确定性重放校验**：服务器保存输入流，事后重跑验证结果一致性。
  与 Mover/NetworkPrediction 的输入流模型天然契合，是 Mover 项目最省力的一条校验路径
- `oomph-ac/oomph` —— MiTM 代理式的服务器权威移动与战斗校验，看它的判据阈值怎么定

> ⚠️ 这三个是**外部未审计代码**。此处只记录"它们解决了什么问题、思路是什么"。
> 若要真的引入任何一个，走 工程的第三方依赖审批流程
> （本模板：`<STUDIO>/docs/technical-preferences.md` 的 Allowed Libraries），
> 不要因为本文提到就当已批准。

---

## 3. 单机现在就已经暴露的面

联机没做，不代表没有攻击面。下面四条**当前就成立**。

### 3a. 反射系统 = 你的所有 `UPROPERTY` 都可按名字寻址

`GObjects`（`FUObjectArray`）与 `GNames`（`FNamePool`）在**任何构建**里都存在——
引擎自己要靠它跑。工具（`Dumper-7`、`UnrealFinderTool`、`UE4SS`）遍历它们即可还原出
接近源码的类布局：类名、成员名、类型、偏移。

**后果：给 `UPROPERTY` 起个含糊的名字没有任何保护作用；`bIsInvincible` 和 `bFlag_7` 一样好找。**

**唯一便宜且真实有效的一条**：真正敏感、且**不需要**反射的成员，
就**别加 `UPROPERTY()`**——普通 C++ 成员不进反射表，工具枚举不到（仍可被内存扫描找到，
但成本从"按名字直取"变成"扫描+验证"，差着数量级）。

> ⚠️ **代价必须说清**：不加 `UPROPERTY()` 就**不受 GC 保护**、不可蓝图访问、不可复制、不可序列化。
> 对 `UObject*` 成员**绝不能**这么做（见 `ue-cpp-foundations`：漏标 = GC 静默回收 → 空指针崩溃）。
> 这条只适用于**纯数值 POD**（`float`/`int32`/`bool`）且确实不需要 BP/复制/存档的那些。

`UE4SS` 值得单独知道：它是 Lua modloader，通过反射在**未做任何保护的 UE 游戏**里
调用任意 `UFUNCTION`、读写任意 `UPROPERTY`。任何标了 `BlueprintCallable` 的函数
都等于给它开了一个入口。**这与引入 UnLua 脚本层（`ue-unlua`）的方向正交**，
但结论相同：BP 暴露面 = 外部脚本可达面。

### 3b. `.pak` 加密是延迟手段，不是保护

打包加密（Project Settings → Packaging → Encryption，键写在 `Config/DefaultCrypto.ini`）
可开 index / assets / ini 三档。但——

**AES key 必须随游戏一起发出去**，否则游戏自己解不开。
它就在二进制里。`FModel` / `UModel` / `repak` 这类工具的工作流就是先取键再解包。

**结论：加密 pak 挡的是顺手下载的人，挡不住想扒的人。** 值得开（成本低），
但**不要把任何安全假设建立在"资产是加密的"之上**——尤其别把配置数值、
掉落表、或任何"服务器应该独占的知识"只放在 pak 里当秘密。

- ✅ 合理用途：抬高门槛、表明版权立场、防止美术资产被顺手商用
- ❌ 错误用途：把反作弊判据、经济公式、未来内容的剧透藏在 pak 里当保密手段

**待核对（5.8）**：加密相关配置键的**确切名称与位置**在 5.x 各版本间调整过。
用前查 `Engine/Source/Runtime/PakFile/` 与项目 `Config/DefaultCrypto.ini` 实际生成的键，
不要照抄本文或任何博客里的键名。

### 3c. SaveGame 是明文结构化数据

`UGameplayStatics::SaveGameToSlot` 写出的 `.sav` 落在 `Saved/SaveGames/`，
是可解析的序列化流。改血量、改金币、改进度，一个十六进制编辑器就够。

- **加密没用**（键在客户端），**校验有用**：存**载荷的 HMAC**，载入时先验后用，
  不匹配就当损坏存档处理。它挡不住铁了心的人（他能同时改载荷和 HMAC），
  但能挡住 99% 的顺手改档，且**成本极低**。
- **真正要紧的是分类**：哪些字段"改了只影响他自己"（无所谓），
  哪些"改了会污染排行榜/成就/云存档/未来联机迁移"（这些必须服务器侧或至少可检测）。
  这个分类**现在就该做**，因为它决定 SaveGame 的结构。

实现细节见 `ue-save-game-system`；本条只负责提出**必须做这个分类**。

### 3d. Shipping 构建的调试面

开发期的便利在 Shipping 里就是入口：控制台、`Exec` 函数、`UCheatManager`、
统计命令、日志里泄漏的路径与内部状态。

**待核对（5.8，BLOCKING）**：控制台与 cheat manager 在 Shipping 下**是否默认关闭、
以及被哪个宏/配置控制**，5.x 期间调整过不止一次。
**不要照抄任何博客里的 `bAllowConsoleInShipping` 之类结论**——
查 `Engine/Source/Runtime/Engine/` 里 `UE_BUILD_SHIPPING` / `ALLOW_CONSOLE` 的实际用法，
并在真机 Shipping 包上**实测按 `~` 会发生什么**。这是唯一可信的验证方式。

同时自查：`UFUNCTION(Exec)` 有多少个、有没有哪个能改属性或给资源。

### 3e. 上游的 UE 保护插件：一条反面参考

上游 `Game Engine Protection:Unreal` 一节列了三个仓库。逐个看过，结论要说清：

| 仓库 | 实际是什么 | 评价 |
|---|---|---|
| `gmh5225/UE-Plugin-SCUE4-Plugin` | UE4 时代商城插件。加密 BP 属性的 Get/Set、`SafeGameInstance` 内建 Game-Guard、加密 `.sav` | **不建议采用**。它加密的是**客户端内存里的值**——攻击者控制着解密后的那一刻。FAQ 自承联机未验证。属于 §1 说的"抬高时间成本"，却容易让人误以为拿到了安全边界 |
| `zompi2/Static-Variables-Obfuscator-UE4` | 静态变量混淆 | 同上，混淆非安全。对内存扫描器有一点点成本，对反射枚举几乎无效 |
| `gmh5225/UnrealEngine-Protection` | 保护技法集合 | 作为**了解攻击面**的读物有价值，作为方案不成体系 |

**为什么仍然写进来**：不写，下次有人搜到 SCUE4 会当成解法。
**写清楚"这是混淆不是安全"，比不提它更有用。**

---

## 4. 优先级：投入产出比排序

以"单机、已规划联机、PC"这一常见状态为例（按项目实际状态调整）：

| 优先级 | 动作 | 成本 | 真实收益 |
|---|---|---|---|
| **P0** | §2 的三条信任边界写进设计，新代码一律遵守 | 近乎零（现在做） | **极高**——晚做就是重写战斗与经济 |
| **P0** | SaveGame 字段分类（自己 vs 会污染他人） | 低 | 高——决定存档结构，改起来贵 |
| **P1** | 每个 Server RPC 的第二层语义校验（§2b） | 中 | 高 |
| **P1** | Shipping 调试面自查（§3d） | 低 | 中高——发出去就收不回 |
| **P2** | SaveGame HMAC | 低 | 中——挡顺手改档 |
| **P2** | pak 加密开启 | 低 | 低——延迟手段，别有安全假设 |
| **P3** | 敏感 POD 去 `UPROPERTY`（谨慎，看代价） | 低 | 低 |
| **不做** | 混淆 / 加壳 / 反调试 / 自研内核反作弊 | 高 | ~零，且引入崩溃与误报风险 |

**「不做」那行是本文最重要的结论。** 商业反作弊（EAC / BE）是有理由存在的产品：
它们靠的是内核态视野 + 全网遥测 + 持续对抗人力，这三样自研都做不出来。
真要上联机竞技，**买**，别自研。

---

## Verification Checklist

- [ ] 没有任何 Server RPC 接受"已算好的结果"（伤害值、最终位置、最终属性）作为参数——
      只接受意图/输入。逐个 grep `UFUNCTION(Server` 核对
- [ ] 每个 `_Implementation` 开头有**语义**校验（冷却/距离/状态机），不只有 `_Validate` 的格式校验
- [ ] GAS 属性钳位在 `PreAttributeChange` / `PostGameplayEffectExecute`，不是只在 UI 层
- [ ] 除 NetworkPrediction 的输入流外，没有任何旁路直接写 Pawn 位置（grep `SetActorLocation` 于战斗/移动路径）
- [ ] SaveGame 字段已分类为「仅影响自己」/「会污染排行榜·成就·云存档·未来联机」，后者有记录
- [ ] `UFUNCTION(Exec)` 已清点，无一可直接改属性或发资源
- [ ] Shipping 包**实测**过按 `~` 的行为（不是查博客结论），控制台/cheat manager 状态已确认
- [ ] 未把任何经济公式、掉落表、反作弊判据当作"藏在加密 pak 里就安全"
- [ ] 若引入了 §2c 的任何外部框架，已走 Allowed Libraries 审批，不是因本文提及就默认可用
- [ ] 本文所有标「待核对」的引擎断言（加密配置键、Shipping 控制台宏）已用 `/learn-engine-api`
      对 `engine-path.local` 的 5.8 源码核实，并把结论回写本文

## Related / 相关

- `/security-audit` —— 跑一次完整审计并出报告（本条是它的 UE 知识源）
- `ue-network-replication` / `ue-gasp-multiplayer-replication` —— 复制与 RPC 的具体写法
- `ue-gameplay-abilities` —— GAS 属性与技能实现（本条只管权威归属）
- `ue-save-game-system` —— SaveGame 实现（本条只管篡改面）
- `ue-character-movement` —— 移动与预测模型
- `/learn-engine-api` —— 本文所有「待核对」项的核实通道
- 工程的第三方依赖审批入口（本模板：`<STUDIO>/docs/technical-preferences.md` 的 Allowed Libraries）
