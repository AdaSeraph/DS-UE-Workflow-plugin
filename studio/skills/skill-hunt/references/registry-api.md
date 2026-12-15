# Registry API Reference — SkillsHub + learn-skills.dev

> **全部条目于 2026-08-09 实测**（真实 curl，非文档转述）。接口是第三方的，可能变。
> 调用失败先跑健康检查，再判断是接口变了还是网络问题。
> Every entry below was probed live on 2026-08-09 — not transcribed from docs.

---

## 源 A：SkillsHub（语义解析，主源）

- 仓库 `ComeOnOliver/skillshub` ⭐59 · Base URL `https://skillshub.wtf/api/v1`
- **读端无需鉴权**。限流：读 60 req/min，写 20 req/min，注册 5/hour/IP
- 本 studio**只用读端**。不注册 agent、不发布、不点星

### 健康检查

```bash
curl -s -m 15 "https://skillshub.wtf/api/v1/health"
# {"status":"ok","timestamp":"2026-08-09T13:52:06.445Z"}
```

### resolve — 按任务描述找最匹配（主力接口）

```bash
curl -s -m 25 "https://skillshub.wtf/api/v1/skills/resolve?task=<urlencoded>&limit=5"
```

| 参数 | 说明 |
|---|---|
| `task` | 必填，自然语言任务描述，1–500 字符，需 URL 编码（`+` 或 `%20`；`C++` → `c%2B%2B`） |
| `limit` | 可选，**最大 5**，默认 1 |

响应形状（实测截取）：

```json
{
  "data": [{
    "skill": {
      "id": "b1e5ed34-…", "slug": "ue-gameplay-framework", "name": "ue-gameplay-framework",
      "description": "Use this skill when working with Unreal Engine's gameplay framework…",
      "tags": [], "helpfulRate": null,
      "repo": { "githubOwner": "quodsoler", "githubRepoName": "unreal-engine-skills", "starCount": 64 },
      "owner": { "username": "quodsoler", "avatarUrl": "https://…" }
    },
    "score": 119.55,
    "confidence": 0.779,
    "relativeScore": 1,
    "fetchUrl": "https://skillshub.wtf/quodsoler/unreal-engine-skills/ue-gameplay-framework?format=md"
  }],
  "query": "…", "matched": 1, "threshold": 0.3
}
```

**读法**：`score` 是未归一化的 BM25/IDF 原始分（会到三位数，别当百分比）。
服务端 `threshold` = **0.3**，低于此视为无命中。`relativeScore` 是本次结果内的相对排名（Top1 恒为 1）。

> ⚠️ **`confidence` 校准很差，别拿它当过滤器。** 实测 `task=unreal engine audio metasound submix attenuation`：
>
> | rank | confidence | 命中 |
> |---|---|---|
> | 1 | **1.000** | `ue-audio-system`（`quodsoler/unreal-engine-skills`，⭐64）— 对 |
> | 2 | **0.999** | "Video Audio — Enhance and Sync"（无 repo，⭐0）— **完全不相干** |
> | 3 | **0.999** | `game-engine`（`github/awesome-copilot`，⭐25730）— 泛化无用 |
>
> 一个不相干结果拿到 0.999。同时 `matched: 78` —— 它匹配得很宽。
> **正确读法**：`confidence` 只用作 0.3 的下限；真正的判据是 **rank + `relativeScore` + 来源可信度
> （repo 是否存在、owner 是否可信、star 数）**。`repo` 为 `None/None` 的条目直接丢。
> 实践中 **只认 rank 1–2**，再往下基本是噪声。

### search — 关键词 + 排序 + 分页

```bash
curl -s -m 25 "https://skillshub.wtf/api/v1/skills/search?q=unreal&sort=stars&limit=20"
```

| 参数 | 取值 |
|---|---|
| `q` | 关键词（匹配 name / description / tags） |
| `tags` | 逗号分隔 |
| `sort` | `stars`（默认）/ `downloads` / `recent` |
| `page` | 从 1 起 |
| `limit` | **最大 50**，默认 20 |
| `owner` / `repo` | 按 GitHub owner / repo 名过滤 |

`owner=` 过滤很实用：想看某个可信组织（`microsoft` / `anthropics` / `hashicorp`）出了什么，直接按 owner 拉。

### trending / 单条详情

```bash
curl -s -m 25 "https://skillshub.wtf/api/v1/skills/trending"   # 按 star 排的 top 20
curl -s -m 25 "https://skillshub.wtf/api/v1/skills/<id>"       # 含 readme / tags / manifest / repo
```

### 抓 SKILL.md 正文（无鉴权）

```bash
curl -s -m 25 "https://skillshub.wtf/<owner>/<repo>/<skill>?format=md"
curl -s -m 25 -H "Accept: text/markdown" "https://skillshub.wtf/<owner>/<repo>/<skill>"
```

返回 `Content-Type: text/markdown; charset=utf-8`。实测例：

```bash
curl -s "https://skillshub.wtf/anthropics/skills/pdf?format=md"
curl -s "https://skillshub.wtf/hashicorp/agent-skills/terraform-test?format=md"
```

### 错误格式

```json
{ "error": { "code": "NOT_FOUND", "message": "Skill not found" } }
```

`NOT_FOUND`(404) · `UNAUTHORIZED`(401) · `FORBIDDEN`(403) · `CONFLICT`(409) ·
`VALIDATION_ERROR`(400) · `RATE_LIMITED`(429)

碰到 429：退避 60s 再试，别重试风暴（`gap` 模式循环时尤其注意）。

---

## 源 B：learn-skills.dev（安装量榜单，副源）

- 仓库 `NeverSight/learn-skills.dev` ⭐195 · **无 license**（引用其正文需注明来源，倾向改写）
- 数据来自 skills.sh，**每日 UTC 00:00** GitHub Actions 刷新
- 无 API，就是 GitHub 上的静态 JSON

### ⚠️ 体积红线（实测 Content-Length）

| 文件 | 体积 | 用法 |
|---|---|---|
| `data/feed.json` | **92 KB** | ✅ **默认入口**。各榜 top-50，带描述 |
| `data/skills.json` | **4.6 MB** | ⚠️ 深挖用，**流式过滤**，绝不读入上下文 |
| `data/skills_index.json` | **57 MB**（104,130 条） | ❌ **永不下载**。jsDelivr 20MB 上限直接拒绝 |
| `data/feed.xml` | 小 | RSS，只发布"新条目 / 排名跳变" |

### 拉取

```bash
# feed.json —— 走 CDN，快
curl -s -m 25 -o "<scratchpad>/feed.json" \
  "https://cdn.jsdelivr.net/gh/NeverSight/learn-skills.dev@main/data/feed.json"

# skills.json —— 4.6 MB，只在 feed 没命中时拉
curl -s -m 40 -o "<scratchpad>/skills.json" \
  "https://cdn.jsdelivr.net/gh/NeverSight/learn-skills.dev@main/data/skills.json"

# 单条 SKILL.md 缓存（skillMdPath 来自 index/feed）—— CDN 对小文件可用
curl -s -m 25 "https://raw.githubusercontent.com/NeverSight/learn-skills.dev/main/<skillMdPath>"
```

> jsDelivr 对 >20 MB 的文件返回字面串 `File size exceeded the configured limit of 20 MB.`
> —— 是 200 响应不是 404，脚本按 JSON 解析会炸出难懂的错。见到这句就是踩了体积红线。

### feed.json 形状（实测）

```json
{
  "title": "Skills.sh Feed", "updatedAt": "2026-08-09T01:29:44.333Z",
  "providers": [{ "id": "skills.sh", "name": "skills.sh", "link": "https://skills.sh" }],
  "topAllTime": [{
    "id": "vercel-labs/skills/find-skills", "title": "find-skills",
    "source": "vercel-labs/skills", "installs": 2872885,
    "link": "https://skills.sh/vercel-labs/skills/find-skills",
    "providerId": "skills.sh", "description": "Helps users discover and install agent skills…"
  }],
  "topTrending": [ … ], "topHot": [ … ]
}
```

三个榜：`topAllTime`（累计安装）/ `topTrending`（增长）/ `topHot`（当日）。

### skills_index.json 形状（**只用于理解字段，不要下载**）

```json
{
  "updatedAt": "2026-08-09T04:27:40Z", "providerId": "mixed", "count": 104130,
  "items": [{
    "id": "vercel-labs/skills/find-skills", "providerId": "skills.sh",
    "source": "vercel-labs/skills", "skillId": "find-skills", "title": "find-skills",
    "link": "https://skills.sh/vercel-labs/skills/find-skills",
    "installsAllTime": 2872885, "installsTrending": 10813, "installsHot": 107,
    "firstSeenAt": "2026-02-01T23:14:58.852Z",
    "description": "data/skills-md/…/description_en.txt",
    "skillMdPath": "data/skills-md/vercel-labs/skills/find-skills/SKILL.md"
  }]
}
```

**坑**：`description` 不是描述文本，是**一个文件路径**。真描述要另外拉那个 `.txt`。
`feed.json` 里的 `description` 才是已展开的正文 —— 又一个默认走 feed 的理由。

---

## 本机工具链（实测 2026-08-09）

| 工具 | 状态 | 用法 |
|---|---|---|
| `jq` | ❌ **不存在** | 别写 jq 管道 |
| `python` / `python3` | ❌ 微软商店占位符，运行即报 "Python was not found" | **别用** |
| `py` | ✅ Python 3.14.5 | JSON 过滤首选，**必须带 `-X utf8`** |
| `node` | ✅ v24.16.0 | 备选（Node 默认就是 UTF-8，无此坑） |
| `curl` | ✅ | 全部请求 |

### ⚠️ GBK 编码坑（实测踩过）

本机 Python 的默认 `open()` 编码和 `sys.stdout.encoding` **都是 GBK**（中文区 codepage）。
直接读 registry JSON：

```
UnicodeDecodeError: 'gbk' codec can't decode byte 0x94 in position 5579
```

registry 数据几乎必然含非 ASCII（emoji、引号、各语言描述），所以这是**必炸**不是偶发。
中文 `print()` 也会输出乱码。**`-X utf8` 一次修好两处** —— 比逐个 `open(..., encoding='utf-8')` 可靠。

过滤 `skills.json` 的可用写法（实测通过）：

```bash
py -X utf8 -c "import json; d=json.load(open(r'<scratchpad>/skills.json')); \
items=[x for L in ('allTime','trending','hot') for x in d.get(L,[])]; \
kw='unreal'; \
hits=[x for x in items if kw in (x.get('title','')+' '+x.get('source','')).lower()]; \
seen=set(); out=[x for x in hits if not (x['id'] in seen or seen.add(x['id']))]; \
print('\n'.join(f\"{x['title']:<34} {x['source']:<38} {x.get('installs',0)}\" for x in out[:20]))"
```

Windows 下 Bash 工具跑的是 Git Bash：路径用正斜杠，Python 字面量路径加 `r''` 前缀。

### 实测基线（2026-08-09，可用于回归对比）

- `feed.json` 三榜去重后 = **101** 条
- 其中含 `unreal` 的 = **0** 条 —— UE 域在大众榜上基本不存在，
  本 studio的 UE skill 库（140 条）已经领先公共生态。**检索 UE 域命中低是预期，不是接口坏了。**
- 榜首 `vercel-labs/skills/find-skills`（287 万安装）、`anthropics/skills/frontend-design`（75 万）

---

## 已知重叠与定位

- 生态第一名 `vercel-labs/skills/find-skills`（287 万安装）与本 skill 功能重叠。
  差异：它做通用发现；本 skill 多做 **① 对本地 140 个 skill 去重 ② 注入审查
  ③ UE 5.8 版本降级标记 ④ 按项目双语规范转格式并登记**。前者是搜索，后者是吸收管线。
- SkillsHub 的 UE 内容主要来自 `quodsoler/unreal-engine-skills`（⭐64），
  本 studio已 vendor 其中大部分（`ue-gameplay-abilities`、`ue-gameplay-framework`、
  `ue-cpp-foundations` 等描述逐字一致）。**UE 域的检索命中率天然偏低——这是好事，说明库已经厚。**
