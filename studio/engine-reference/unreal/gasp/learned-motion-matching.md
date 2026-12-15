# Learned Motion Matching（模型蒸馏）— 把 PSD 压成网络

> **Status: public notes only.** Nothing here was built or run in this studio. Sources: Holden et
> al., *Learned Motion Matching* (SIGGRAPH 2020), https://theorangeduck.com/page/learned-motion-matching ;
> reference code https://github.com/orangeduck/Motion-Matching ; UE runtime inference:
> Neural Network Engine (NNE) overview,
> https://dev.epicgames.com/documentation/en-us/unreal-engine/neural-network-engine-overview-in-unreal-engine .
> Before relying on any NNE API name, run `/learn-engine-api learn <ENGINE> NNE` on the pinned engine —
> **NOT SOURCEABLE** from `<STUDIO>/engine-reference/unreal/` today.

## 1. 三个网络替代了什么

| Network | 输入 → 输出 | 替代 MM 的哪部分 |
|---|---|---|
| Decompressor | 特征向量 + 潜变量 → 完整姿势 | 存储的原始动画数据 |
| Stepper | 当前特征/潜变量 → 下一帧特征/潜变量 | 顺序播放数据库 |
| Projector | 查询向量 → 最近的特征/潜变量 | 最近邻搜索（KD-tree / 暴力） |

收益是内存：数据库大小与动画时长成正比，网络大小近似常数。代价：训练管线、选帧质量
需对照原 MM 结果量化。

## 2. 与 GASP 的接口点

1. **特征定义来自 Schema**：网络的特征向量必须与 `PoseSearchSchema` 的通道一致（轨迹采样时间、
   骨骼、权重、归一化）。GASP 各 PSS 的通道对比见 [`deep-dive.md`](deep-dive.md) §2。
2. **数据导出**：动画骨骼变换（FBX 或编辑器 Python）+ 与 Schema 同定义的特征。无头导出 Schema 与
   Database 的配置：`<STUDIO>/tools/anim-dump/headless/`（[`asset-dump-5.8.md`](asset-dump-5.8.md)）。
3. **运行时**：自定义 AnimNode 调 NNE 推理，替换 Motion Matching 节点；Chooser 的离散分层
   （Gait/Stance → 数据库）可以保留，每个数据库一组网络。

## 3. 何时值得做

只在**数据库内存是真实瓶颈**（移动端、大量 NPC、动捕时长数小时）时考虑。先用
`PoseSearchDatabase` 自带的降维/LOD（`deep-dive.md` §2.2）和 Chooser 拆库把搜索集变小。

## 4. 验收

- [ ] 对同一段输入轨迹，网络与原 MM 的姿势误差（逐骨位置 RMSE）有数值记录
- [ ] 内存与 CPU 对比表（`stat anim`、Insights）
- [ ] Rewind Debugger 中无可见跳帧
