# 动画蓝图蒸馏合入记录 / AnimBP Distillation Merge Record (2026-11-03)

用户指示（2026-11-03）：按两份蒸馏指南（`UE5_GASP_ALS_Mover_AnimBP_蒸馏指南.md`、
`UE5_GASP_ALS_Mover2_MCP_Distillation_Guide.md`），结合本工作室与官方 MCP，升级动画蓝图部分；
能合并的合并，没有的新增；所有引擎指向 `D:/UE_5.8`；可以自行升级修复克隆的旧工程。

Provenance, destination map, what was left out and why, what is unverified, and how to re-run.

## 1. Inputs

| Input | Version / commit | Licence | How it was used |
|---|---|---|---|
| UE source build `D:/UE_5.8` | `Build.version` 5.8.4, branch `UE5` | Epic EULA | headers grepped for every API/CVar claim; editor binary ran the headless exports |
| Game Animation Sample (local copy) | last saved in 5.8.3 | Epic Content Licence | **headless export** of 268 + 63 assets (structure recorded, dump not committed) |
| `SAM-tak/GASP-ALS-R` | `a227dfe` (2026-09-13) | C++ MIT / content Epic | headers + `Documents/*.md` |
| `Anaylan/GASP-Refactored` | `698585f` (2026-10-29) | MIT | headers, README, `CONSOLE_COMMANDS.md` |
| `PolygonHive/GASPALS` | `a6d3812` | Epic Content Licence | README (already distilled in `/ue-gasp-overlay-layering`) |
| `Sixze/ALS-Refactored` | `b754d6f0` | MIT | `AlsConstants.h`, `AlsGameplayTags.cpp`, `AlsAnimationInstance.h/.cpp` |
| `PanicPetal/ALS-Community` | `d044fcd` | see repo | `ALSCharacterEnumLibrary.h` |
| `daftsoftware/DaftMover` | `100676b` | see repo | README, header list |
| `munimaru62o/GameCoreFramework-Docs` | `07878a1` | MIT (docs) | `Document/en/Architecture/*.md` |
| Epic MCP toolsets | `D:/UE_5.8/Engine/Plugins/Experimental/Toolsets` | Epic EULA | inventory: which toolsets touch animation |

No upstream code was copied into the studio. Everything below is restated in the studio's words.

## 2. Where it went

| Guide target | Destination | Merge or new |
|---|---|---|
| §2.1 GASP Chooser 结构、PSS 通道、Database 划分与偏置 | `gasp/asset-dump-5.8.md` | **new** (first editor-exported facts; confirms `deep-dive.md` §2.3) |
| §2.2 ALS 状态模型、Overlay 分层曲线、**ALS↔GASP 映射表** | `gasp/als-gasp-mapping.md` | **new** |
| GASP-ALS-R / GASP-Refactored / FGMovement / GCF；CMC↔Mover 社区实现 | `gasp/community-ports.md` | **new** |
| §2.4 调试 CVar、§2.5 故障卡片 / 术语表 / 版本矩阵 | `gasp/troubleshooting.md` | **new** |
| §7 Learned Motion Matching | `gasp/learned-motion-matching.md` | **new** (public notes only) |
| §4 Step 4 / MCP guide 步骤 1–3（二进制资产导出） | `<STUDIO>/tools/anim-dump/headless/` (`run-headless.sh`, `export_anim_assets.py`, `dump_animbp_graphs.py`, `chooser_t3d_to_md.py`, README) + `<STUDIO>/tools/anim-dump/tests/test-chooser-t3d.sh` | **new** offline channel next to the live `anim-dump` MCP channel |
| `dump_chooser_table` 成员名（MCP guide 步骤 1 第 3 点） | `<STUDIO>/tools/anim-dump/mcp-extension/Cpp/UnrealMCPAnimDumpCommands.cpp`, `mcp-blueprint-introspection-merge.md` §5 | **merged** — names now source-verified; Bool-column bug fixed |
| §2.5 任务型 Skill（重定向 / 加 ALS Overlay / CMC→Mover） | existing `/ue-animation-system` (`references/ik-retargeting.md`), `/ue-gasp-overlay-layering`, `/ue-gasp-mover-pipeline` | **merged** — pointers added; no new skill (each target already had an owner skill) |
| Pointers | `/ue-gasp-motion-matching-data` 1.1.0, `/ue-gasp-overlay-layering` 1.1.0, `/ue-gasp-mover-pipeline` 2.2.0, `/ue-gasp-cpp-performance` 1.1.0, `/ue-gasp-multiplayer-replication` 1.1.0, `/ue-gasp-rebuild` 1.1.0, `gasp/README.md`, `<STUDIO>/tools/anim-dump/README.md` | merged |

No skill, agent or MCP channel was added, so `ue-skill-map.md`, `workflow-skill-map.md` and the
skill counts are unchanged.

## 3. Corrections found while verifying

1. **`FBoolColumn` rows** (5.8.4 `BoolColumn.h`): live cells are `RowValuesWithAny`;
   `RowValues_DEPRECATED` is declared first. The anim-dump C++ looked up `RowValues`, then the first
   array — i.e. the empty deprecated one. Fixed; the converter has a fixture test for it.
2. **GASP-ALS-R `Documents/Mover.md`** says its modes derive from `FLayeredMoveBase` /
   `UMoverDataSourceBase`; its headers say `UBaseMovementMode` / `UWalkingMode`. Recorded in
   `community-ports.md` §1.2.
3. **`a.MotionMatching.*`** names circulating in guides are not defined in 5.8.4's animation plugins;
   the real ones are `a.AnimNode.MotionMatching.*` (`troubleshooting.md` §1).
4. **Duplicate asset name in GASP**: `PSD_Dense_Stand_Walk_Stops` exists in both `Databases/Dense/`
   and `Databases/Extreme_Sparse/`; the first export lost one. The exporter now names files by
   package path (rerun: 155/155).
5. **Pose History is recorded at the end of the GASP graph**, after the procedural layers — not
   before the layering, as the MCP guide's sample pose-flow spec (and this merge's first draft) put it.
   Safe because GASP's pose channels are feet + pelvis only (`asset-dump-5.8.md` §3, §7).
6. Epic's MCP in 5.8.4 has **no** AnimBP / Chooser / PoseSearch toolset (`AnimationAssistantToolset`
   is Sequencer + Control Rig). The guide's assumption that the official server can dump them is wrong;
   the studio's `anim-dump` channel and the headless path cover it.

## 4. Local projects touched (outside the repo)

| Project | Change | Backup |
|---|---|---|
| `D:/AnmationBP/GameAnimationSample` | `EngineAssociation` → `D:/UE_5.8` build id; `PythonScriptPlugin`, `EditorScriptingUtilities` enabled; studio MCP set installed (`epic` + `AllToolsets`, `vibeue`, `blueprint-dump`) | `GameAnimationSample.uproject.bak-5.8.3` |
| `D:/AnmationBP/GASPALS` | `EngineAssociation` 5.7 → `D:/UE_5.8` | `GASPALS.uproject.bak-5.7` |
| `D:/UE_5.8` | editor plugin modules built for GASP (`Build.bat UnrealEditor … -Project=`) | — |
| AdvancedLocomotion V1–V4 | **not touched** — UE 4.14–4.24 content-only. Second round: content copied to `D:/AnmationBP/ALS_UE58` and read on 5.8.4 (§7); the original folder is still untouched |

## 5. Unverified

| Item | State |
|---|---|
| Pose History placement | **resolved for GASP** by the headless `DumpAnimBP` run (20/20 ABPs): it is the last node before Output Pose; the draft inference ("before the overlay") was wrong and is corrected in `als-gasp-mapping.md` §4. GASPALS / GASP-ALS-R graphs not dumped yet (GASPALS is repointed to 5.8 but not built) |
| `troubleshooting.md` CVar list on pins other than 5.8.4 | NOT SOURCEABLE; §1.4 gives the grep |
| GameCoreFramework claims | repo docs only (source is not public) |
| Learned MM / NNE | public notes only |
| `UnrealMCPAnimDumpCommands.cpp` | still not compiled (unchanged gate: `<STUDIO>/tools/anim-dump/INSTALL.md` step 6) |

## 6. Re-run

```bash
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/headless/run-headless.sh" --engine D:/UE_5.8 --project <abs .uproject>
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/headless/run-headless.sh" --engine D:/UE_5.8 --project <abs .uproject> --script dump_animbp_graphs.py
bash "$DSH_UE_STUDIO_ROOT/tools/anim-dump/tests/test-chooser-t3d.sh"
```

Then diff the regenerated tables against `gasp/asset-dump-5.8.md` and update its numbers.

## 7. 第二轮：所有工程接官方 MCP 实时蒸馏（2026-11-03）

用户指示：「所有文件夹的 UE 项目都链接 mcp 自行蒸馏学习」。

### 7.1 工程与处理

| 工程 | 处理 | 5.8.4 编译 | MCP 读取（蓝图 / 图） |
|---|---|---|---|
| GameAnimationSample | MCP 套件已装（第一轮） | 通过 | 129 / 704 of 715（+ Control Rig 131 / 131） |
| GASPALS（`/GASPALS`） | `setup-mcp.sh install`；`.uproject` 加 PythonScript + EditorScriptingUtilities | 通过 | 82 / 357 of 361 |
| Init（宿主：ALS-Refactored `/ALS`、GASP-ALS-R `/GAR`、GASP-Refactored `/GASP`） | 同上；ALSV4_CPP、FGMovement 在此工程中禁用 | 通过 | 239 / 1385 of 1391 |
| Unreal-3rd-Person-Parkour | 同上；Target V5→V7、`<functional>`、PoseSearch API 两处、double→float、禁用缺失的 DazToUnreal | 通过（改后） | 50 / 172 of 175 |
| ALSV4Host（新建，ALS-Community `/ALSV4_CPP`） | 从 Init 拆出（与 ALS-Refactored 头文件同名）；副本 `.uplugin` EngineVersion 5.4.0→5.8.0（否则 `-unattended` 自动拒绝加载） | 通过（无代码改动） | 23 / 351 of 351 |
| ALS_UE58（新建，AdvancedLocomotion V1–V4 内容的 5.8 副本） | 原 UE4 工程不动，内容复制 | 通过 | 59 / 973 of 1031（43 个为 EditorToolset 折叠图 bug，DumpBP 补齐） |
| FGMovement（DaftMover） | 未移植：Mover API 自 5.6 起多处改名 / 改签名（`community-ports.md` §7） | **不通过** | —— |

所有 `.uproject` 改动前留了 `*.bak-premcp`；原始克隆仓库（`D:/AnmationBP/<repo>`）未改。

### 7.2 目的地

| 内容 | 文件 |
|---|---|
| GASP 蓝图逻辑：Mover 输入、步态 / 朝向 / 方向阈值、Walking 与 CMC 速度表、ABP 更新链、实验状态机转换、Traversal、脚部 Control Rig、GASP 自定义 CVar | `gasp/blueprint-logic-5.8.md`（**new**） |
| GASPALS Overlay：Linked Layer / Linked Graph 接法、ALS 分层算法、17 条分层曲线 | `gasp/gaspals-overlay-5.8.md`（**new**） |
| 四个工程的 Pose History 位置对比、三种分层实现、GAR 的 Tag 状态机、5.8.4 编译状况、Parkour 的 C++ 重写与移植改动 | `gasp/community-ports.md` §7–8（**merged**） |
| ALS ↔ GASP 映射 §4 补 GASPALS 实证；§6 ALS 谱系（V1–V4、ALS-Community、ALS-Refactored、GASPALS、GASP-ALS-R） | `gasp/als-gasp-mapping.md`（**merged**） |
| 工具 | `<STUDIO>/tools/anim-dump/mcp-live/`（`mcpc.py`、`mcp_distill.py`、`resolve_enums.py`、README）+ `tests/test-resolve-enums.sh`（**new**） |
| 指针 | `/ue-gasp-overlay-layering` 1.2.0、`/ue-gasp-motion-matching-data` 1.2.0、`/ue-gasp-mover-pipeline` 2.3.0、`/ue-gasp-animgraph-warping` 1.1.0、`gasp/README.md`、`<STUDIO>/tools/anim-dump/README.md` |

### 7.3 更正与新发现

1. **Pose History 位置四个工程四种**（`community-ports.md` §7.1）：GASP 最末端；GASPALS 在 Overlay + Hand IK 之后；GASP-ALS-R 在最顶（含 Ragdoll）；
   GASP-Refactored 在 Traversal 槽与 Action 层**之前**。第一轮「Pose History 在最后」只对 GASP 本体成立。
2. GASP `JustLanded_Heavy` 与 `JustLanded_Light` 在 5.8.4 条件完全相同，`HeavyLandSpeedThreshold` 未被读取（`blueprint-logic-5.8.md` §3）。
3. GASP 的 CMC 角色与 Mover 角色速度不同（CMC 为前 / 侧 / 后向量 200/180/150、500/350/300、700；Mover 为 165 / 375 / 585）。
4. GASP 的 UserDefinedEnum 内部名与显示顺序无关（`NewEnumerator4 = OnGround`）—— 读 T3D / DSL 时的头号陷阱。
5. `execute_python_code` 默认先保存所有脏包；只读蒸馏必须传 `auto_save=false`（每次调用的 `saved_packages` / `dirtied_packages` 均为空）。
6. Epic MCP 服务器只在完整编辑器里由 `-ModelContextProtocolStartServer` 启动；commandlet（第一轮的无头路径）不会启动它。
7. 编辑器打开时编译另一个工程会因引擎 DLL 被锁失败（`LNK1104 UnrealEditor-NetCore.dll`）：先关编辑器再编。
8. Git Bash 把单独的 `/Game` 参数改写成 `C:/Program Files/Git/Game`；`mcp_distill.py` 现在拒绝这种根路径并报 NOT DONE，0 个资产也报 NOT DONE（此前误报 DONE）。
9. `BlueprintTools.read_graph_dsl` 读不了折叠图（复合节点）里的图（`Cannot cast type 'K2Node_Composite' to 'Blueprint'`）；`DumpAnimBP` 的平铺输出按资产名覆盖同名 ABP —— 均以 `DumpBPFolder` 的逐路径导出为准。

### 7.4 未验证

| 项 | 状态 |
|---|---|
| 运行期（PIE）行为 | 未做 —— 本轮只读编辑器里的资产与图 |
| DSL 有损处 | 结构体字段名、部分成员 Get 由 DumpBP 补；Control Rig 只到节点列表，未读引脚连线 |
| FGMovement | 未移植 |
| GASPALS / GASP-ALS-R / GASP-Refactored 的 Chooser / PoseSearch 资产 | 未做无头 T3D 导出（`<STUDIO>/tools/anim-dump/headless/` 可重跑） |

## 8. 第三轮：从蒸馏结果抽方法论，接任意资产包（2026-11-04）

目标：用户给任意骨架（人、动物、机械）的动画包，按需求自行搭出 ALS / GASP / ALS-GASP 或别的组合。

| 产出 | 位置 | 状态 |
|---|---|---|
| 七层模型、每层选型判据、能力目录、跨工程规则、流程 | [`anim-architecture-method.md`](anim-architecture-method.md) | 写完；战斗与非人形 MM 无实物依据（该文 §6） |
| 资产接收：骨架画像（几何识别腿 / 手臂 / 脊柱 / 头 / 尾）、动画分类（运动 + 名字）、覆盖报告 | [`<STUDIO>/tools/anim-build/`](<STUDIO>/tools/anim-build/README.md) | 离线测试 31 项通过（人形 / 四足 / 六足合成骨架，中性骨骼名），每条规则改坏后测试都会失败；真实资产：Manny、UEFN、机甲画像正确（机甲与 Epic `CR_Walker` 的 PBIK / Locomotor 骨骼一致），GASP 1879 段只看运动的角色一致率 73%、能力一致率 85% |
| 选型草稿 | `<STUDIO>/tools/anim-build/intake/decide.py` | 机甲 → 程序化 Locomotor，UEFN 动画 → Motion Matching，与 Epic 的选择一致 |
| 程序化分支搭建 + PIE 验收 | `<STUDIO>/tools/anim-build/build/` | 机甲：Control Rig 结构与 `CR_Walker` 完全一致；PIE 每只脚踩住约 45%、踩地 11–15 次（Epic 原版 46–51%、11–13 次）；测试先在 Epic 原版上验证能通过、在坏 Rig 上能失败 |
| PoseSearch 从零搭建 | `<STUDIO>/tools/anim-build/plugin/AnimBuildEditor` + `build/build_posesearch.py` | 51 个数据库全部建索引（15.7 万姿势）；与 GASP Dense 库按成员比对召回 90%、精确 85% |
| MM ABP + MM 角色 PIE | `build/build_mm.py` | Motion Matching → Pose History（自生成轨迹）→ 输出；UEFN 角色 PIE 通过（每只脚踩住 35–37%、踩地 9–17 次），换成只出参考姿势的 ABP 时测试失败 |
| Chooser（按状态切库） | `build/build_chooser.py` + 插件运行时模块 `UAnimBuildMotionMatchingAnimInstance` | 走速 PIE 通过，Chooser 依次选中 待机→起步→循环→急停→待机；跑速脚踩住 10–15%（GASP CMC 原版同速 18–19%），差距归 L4 未做 |
| L4 步幅扭曲 | `build/build_mm.py --warping` | 跑速脚踩住 10–15% → 21–24%（GASP CMC 原版 18–19%），走速 33–41%，均通过 |
| L4 朝向扭曲、Foot Placement | `build/build_mm.py --orientation --foot-placement` | 已搭、PIE 通过；朝向扭曲生效（只有前向动画时右移骨盆转 97°，无它 68°），但补不了缺失的侧/后向数据；Foot Placement 在平地测不出效果，需要坡面/台阶测试 |

新增依据：GASP 5.8 的滑铲是 Mover 模式 `BP_MovementMode_Slide`，进入条件「水平速度 > 380 且带 `Mover.Stance.IsCrouching`」；
非人形程序化步态用 5.8 Experimental `RigUnit_Locomotor`（`FootSet` 分组 + 相位偏移，读自头文件，未在 PIE 运行）；
ALS-Refactored 落地翻滚条件 `AlsCharacter.cpp:517`。

新增坑（均已写入 `<STUDIO>/tools/anim-build/README.md`）：Control Rig 的代理骨必须在构造图里加（放静态层级运行时消失、无任何警告）；
5.8 的 AnimGraph Control Rig 节点要用 `import_text` 设 `ControlRigAssetReference`；`unreal.Rotator` 位置参数是 (roll, pitch, yaw)；
PoseSearch 的 Schema / Database 工厂必须弹窗选骨架 / Schema，数据库动画列表与建索引只有 C++ 能碰，由 AnimBuildEditor 插件暴露。

**测试补强（用户目测发现）**：原 PIE 判据只看双脚交替与腿长，"身体漂出去再回正"也能通过。现加连贯性判据（以 GASP 原版 CMC 为基准，四项均为 0），
重判后：最早的单库 MM 版本由"通过"改为"不通过"（回正 15 次）；Chooser + 步幅扭曲通过；加 Foot Placement 的版本脚瞬移 0.57%、略超阈值，改判不通过。

**L4 调参（2026-11-04）**：脚瞬移的真正来源是起步首几帧的步幅扭曲（根运动速度≈0 时缩放爆炸），夹紧 0.6–1.4 并插值后，平地走/跑/侧移连贯性四项全 0，与 GASP 原版一致。
GASP 的 CMC ABP 不用步幅扭曲。Foot Placement 改用 GASP 的植地/插值/骨盆/检测参数后，平地脚高误差 0.7–0.8 cm，但 15° 坡上脚陷约 15 cm（仅步幅扭曲的版本 2–5 cm），原因未查明；
GASP 原版的坡面对照因编辑器在复制关卡时崩溃未跑成。

**坡面调查（2026-11-04）**：对照 GASP 原版（坡上脚高误差中位 1.2 cm）定位到根因——脚部贴地之后缺 **Leg IK**（GASP 链：Foot Placement → Leg IK），
腿没被解到 IK 脚骨，盆骨被压低、脚随之陷入坡面约 15 cm。加 Leg IK（膝转轴由骨架推出，UEFN = Z，与 GASP 手设一致）后坡面通过；
但步幅扭曲与脚部贴地同开会在停下后漂移约 1 m 再回正，而 GASP 本来就不用步幅扭曲。最终采用 GASP 同构的
「朝向扭曲 + 接触曲线脚部贴地 + Leg IK」（L4j），走 / 跑 / 侧移 / 坡面+台阶全部通过。台阶段弱于坡面（中位 7.6 cm），GASP 对照样本不足。

**ALS-GASP 上半身 Overlay v1（2026-11-04）**：MM 之后一层 Layered Blend Per Bone（分支 = 画像的脊柱起点、深度 0，网格空间旋转，腿与盆骨保持 locomotion），
曲线必须用底层的（`UseBasePose`，否则 Overlay 帧的接触曲线让脚部贴地踩错时机、跑步滑步）。PIE：手离 Overlay 姿势 2–4 cm，走 / 跑 / 侧移通过；
坡面全程 3 次中 2 次通过。未做：ALS 的按部位曲线权重、加性「Overlay + 运动增量」、手臂 MS/LS 双路、道具手 IK。
另发现 L4j 配置本身有间歇问题（停下后原地转身片段让盆骨漂出约 1 m 再回正，加不加 Overlay 都会出现），GASP 用 Offset Root Bone 处理，待做。
