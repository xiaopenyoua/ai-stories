# Pagekin 初始阶段契约（源码核对版）

核对对象：`EthanYoQ/Pagekin` master（2026-11-30，产品 1.5.x）与官网 `https://www.orz.md/ai-novel-writer/`（2026-12-01 抓取）。本文件只记录影响「设定 + 架构」的事实，逐条给出源码位置，便于日后版本升级时复核。

## 1. 流程与落点

四个阶段（`src/stores/navigation/navigation-intents.ts` 的 `WorkStage`）：

```
设定 setup → 架构 architecture → 蓝图 blueprint → 正文 manuscript
```

架构内部四节固定顺序（`src/services/architecture-step-selection.ts`、`src/services/workflows/architecture-workflow.ts`）：

```
premise 故事前提 → characters 角色名单 → worldbuilding 世界观 → synopsis 情节大纲
```

打开作品时落在第一个未完成阶段；设定齐了且已有蓝图/正文时直接落在正文（`stage-progress.ts` 的 `landingStage`）。设定齐全但架构未完成，落在架构。

## 2. 设定（Setup）

数据实体是 `NovelConfig`（`src/shared/ipc-channels.ts:646`）。UI 在 `src/components/stage/setup/StageSetup.tsx`。

### 2.1 必填与门槛

`src/stores/navigation/stage-progress.ts`：

```ts
SETUP_FIELDS = ['coreOutline', 'genre', 'length', 'targetAudience']
missingSetup():
  length 需要 totalChapters 与 wordsPerChapter 都是正安全整数
  其余三项 trim 后非空
```

四项不齐时「下一步：故事架构」不可用，底栏提示「还差 N 项：…」。

### 2.2 全部字段

本 skill 的 `00-设定.md` 按 Pagekin 设定页的粘贴顺序编号，共 15 项：

```
1 类型        2 篇幅（总章数/每章字数）  3 目标读者   4 叙事视角
5 故事结构    6 细分类型                7 写作语言   8 伏笔沉寂提醒
9 主角人设   10 世界观基盘             11 金手指    12 文风
13 全局写作要求 14 参考作品             15 核心大纲
```

| 字段 | UI 中文 | 必填 | 取值 / 默认 | AI 可生成 |
| --- | --- | --- | --- | --- |
| `genre` | 类型 | 是 | 18 个枚举之一：玄幻、仙侠、都市、科幻、历史、军事、游戏、末世、悬疑、灵异、言情、古言、现言、奇幻、武侠、轻小说、同人、职场（`use-novel-config-form.ts`） | 可补空；不覆盖作者已选 |
| `subGenre` | 细分类型 | 否 | 自由文本，如「修仙/重生/末世」 | 是（整体补全时） |
| `targetAudience` | 目标读者 | 是 | 男频 / 女频 / 双性向 / 全龄（`novel-config-localization.ts`） | 可补空；不覆盖作者已选 |
| `totalChapters` | 篇幅·总章数 | 是 | 正整数；空值失焦回退 100 | 否（作者权威） |
| `wordsPerChapter` | 篇幅·每章字数 | 是 | 正整数（min 100）；空值回退 3000 | 否 |
| `narrativePOV` | 叙事视角 | 否 | `third_limited` 第三人称有限 / `first_person` 第一人称 / `third_omniscient` 第三人称全知 / `multi_pov` 多视角轮换 | 整体补全时推荐，但不覆盖作者已选 |
| `plotStructure` | 故事结构 | 否 | `three_act` 三幕 / `heros_journey` 英雄之旅 / `save_the_cat` 节拍表 / `kishotenketsu` 起承转合 / `multi_thread` 多线 / `freeform` 自由 | 同上 |
| `writingLanguage` | 写作语言 | 否 | `zh-CN` 简体中文 / `en-US` English | 否 |
| `narrativeThreadDormantChapterThreshold` | 伏笔沉寂提醒 | 否 | 默认 3，范围 1–50（`src/shared/narrative-thread.ts`） | 否 |
| `coreOutline` | 核心大纲 | 是 | 自由文本；提示词要求 ≥150 字，包含开局困境、核心目标、冲突升级、最终危机、差异化吸引力（`generate-field.command.ts`） | 是 |
| `protagonistProfile` | 主角人设 | 否 | 性格、来历、核心目标；生成架构时 AI 会补关系与成长弧线 | 是 |
| `worldSetting` | 世界观 | 否 | 背景、时代、力量体系；某章必须写到的内容另起一行 `【第N章必现】具体要求` | 是 |
| `goldenFinger` | 金手指 | 否 | 主角与众不同的优势或故事核心卖点 | 是 |
| `writingStyle` | 文风 | 否 | 句子长短、用词、节奏、叙述距离；写稿/修稿严格遵循。提示词要求 ≥100 字 | 是 |
| `globalGuidance` | 全局写作要求 | 否 | 贯穿全书的规则、禁忌、节奏。硬合同：4–8 条、每条一行、总计 ≤600 字、不得逐章列大纲（`novel-config-expansion.ts`） | 是（不符合会做一次字段级替换） |
| `referenceWorks` | 参考作品 | 否 | 参考哪些作品的风格、设定或机制 | 整体补全时 |

### 2.3 AI 补全规则

- 单字段「AI 生成」：`GenerateFieldCommand`（`src/services/workflows/commands/generate-field.command.ts`）。输入是已有配置摘要；输出只写该字段。已写内容保留，生成内容接在后面（`preserveAuthorText`）。
- 「AI 补全其余设定」：`GenerateConfigCommand`（`architecture.command.ts:699`），用 `generate_global_config` 模板，要求一次返回完整 JSON。字段合同：9 个必填文本字段（genre、targetAudience、subGenre、coreOutline、worldSetting、goldenFinger、protagonistProfile、globalGuidance、writingStyle）+ plotStructure/narrativePOV 枚举；totalChapters/wordsPerChapter 若输出必须与作者值相同；referenceWorks 可选。
- 合并时：7 个可扩写文本字段保留作者原文再追加生成；`genre/subGenre/targetAudience/plotStructure/narrativePOV` 是作者选择，不被 AI 覆盖（`mergeExpandedNovelConfig`）。
- 没有模型时 AI 按钮禁用；没有核心大纲时「AI 补全其余设定」禁用，提示「先写核心大纲，AI 按它补全其余设定」。

## 3. 故事架构（Architecture）

### 3.1 四节与"已确认"

`src/services/architecture-step-selection.ts` 的 `judgeArchCore`：

| 节 | 内容来源 | 已确认条件 |
| --- | --- | --- |
| 故事前提 `premise` | project_core.premise | DB 全文长度 > 50（落库带 `# 故事前提\n\n` 前缀，净正文约 >40 字） |
| 角色名单 `characters` | 结构化角色名单快照 | 名单 status 为 `ready`，且不需要修复 |
| 世界观 `worldbuilding` | project_core.worldbuilding | DB 全文长度 > 50（落库带 `# 世界观\n\n` 前缀） |
| 情节大纲 `synopsis` | project_core.synopsis | 有内容且 `outlineProgress = complete`：长度 >50、无可恢复检查点、最后章号不为 0（只有序章不算）、无可见覆盖/未完成标记。运行时**不强制**逐章标题；生成合同仍要求 `## 第N章：标题`，本 skill 也按逐章标题与全书覆盖校验（更严格，便于后续蓝图）。 |

四节计数 `filled / 4`；全部确认后「下一步：章节蓝图」才启用（`StageArchitecture.tsx`）。没有单独的"确认"按钮——内容达标即视为确认。

### 3.2 生成对话框

`ArchitectureGenerateDialog.tsx` + `use-architecture-confirm-form.ts`：

- 勾选要生成的节；已确认的节默认不勾选，勾选会覆盖并警告。
- 每节可写「作者指导」（可选，会和设定一起交给 AI，最高优先级）。
- 情节大纲可设：章节范围（1 ≤ from ≤ to ≤ totalChapters，每次最多 10 章，默认 5 章）、每章大纲目标字数（默认 600，上限 1000，软目标）。
- 生成是工作流，运行侧页显示进度；可取消、可恢复。

### 3.3 故事前提

模板 `premise`（`src/services/builtin-prompt-templates.ts:283`），命令 `GenerateCoreSeedCommand`。

输入变量：genre、subGenre、coreOutline、targetAudience、totalChapters、wordsPerChapter、worldSetting、goldenFinger、protagonistProfile、globalGuidance、referenceWorks、stepGuidance。

硬性输出（提示词原文）：

- 300–500 字。
- `## 一句话前提（Logline）`：30–50 字，`当 [主角身份] 遭遇 [触发事件]，必须 [核心行动] 否则 [灾难后果]。`
- `## 核心冲突链`：初始困境 → 打破平衡的触发事件 → 核心主线目标 → 主要阻碍势力（约 100 字）。
- `## 金手指定位`：获取方式 → 机制与功能 → 与世界观规则的交互 → 进阶路线与限制/代价（约 100–150 字）。
- `## 悬念骨架`：显性冲突线 + 隐藏主线暗示（约 100 字）。
- 金手指必须是推动情节的核心手段；冲突链要有显性敌人与深层危机两层；只输出上述四节，不加解释。

落盘为 `# 故事前提\n\n<正文>`。

### 3.4 角色名单

数据实体 `CharacterRosterEntry`（`src/shared/character-roster.ts`）：

```
name, role(protagonist|antagonist|supporting|minor), gender, age,
appearance, personality, background, abilities, motivation,
relationships[{target, relation}], arc, notes,
currentState?{ location, powerLevel, physicalState, mentalState, keyItems, recentEvents, updatedAtChapter }
```

UI 基础设定字段（中文）：姓名、性别、年龄、定位、外貌、性格、背景、动机、能力、关系网、成长轨迹、备注。关系网每行一位。

生成是两阶段（`architecture.command.ts` + `src/services/prompt-language.ts`）：

1. **身份清单 manifest**：只出 `{"slots":[{slotId,name,role,narrativeDuty,relations:[{targetSlotId,relation}]}]}`；至少 3 人、必须至少一个主角、姓名/slotId 唯一、关系只能指向清单内其他人、不能自指。
2. **详情 details**：按批（每批 3 人）补 `gender,age,appearance,personality,background,abilities,motivation,arc,notes,currentState`。提示词合同：`appearance/personality/background/abilities/motivation/arc/notes` 每项 ≤120 字符；`currentState` 文本字段每项 ≤80 字符（运行时 v2 解析器不强制长度，这作为质量约束）；没有内容写「无」。

生成结果先作为"角色提议"给作者预览，采用后才写入正式名单（`AdoptGeneratedCharactersCommand`）。角色卡可以「粘贴 / 导入角色卡」：把整段文本发给模型提取，再预览确认（`CharacterCardImportButton.tsx` + `planning-material-prompts.ts`），提取合同字段同上，关系用 `{"target":"姓名","relation":"关系"}`。

注意：蓝图目录非空后不允许重新生成/补齐角色卡（`workflow-guards.ts` 的 `guardCharacterRegeneration`），所以初始阶段要把核心角色定清楚。

### 3.5 世界观

模板 `world_building`（`builtin-prompt-templates.ts:425`），三个维度：

1. `【核心规则与体系漏洞】`：世界运转的核心规则（修炼/科技/制度/超自然法则）；规则的绝对优势；金手指如何在规则下取得非对称优势。
2. `【阶层断层与资源战场】`：不可调和的势力/阶层/阵营对立；最稀缺资源、分配方式、主角位置、向谁争夺。
3. `【隐喻与深层危机】`：终极灾变/最大谜团；禁忌、历史谎言或被掩盖的真相，与主角命运交汇。

要求：每个设定自带冲突点；金手指交互具体可操作；不得与前提、角色、核心梗概矛盾。落盘为 `# 世界观\n\n<正文>`。

注意：设定页的 `worldSetting`（世界观基盘）与架构页的 `worldbuilding`（正式世界观文档）是两个不同字段/存储。前者是全局配置，后者是三段式正式文档，不要把后者写成前者的复述。

### 3.6 情节大纲

模板 `synopsis`（`builtin-prompt-templates.ts:493`）+ 批次合同（`architecture.command.ts`）。

- 系统按 `plotStructure` 注入结构指导（`architecture-workflow.ts` 的 `getPlotStructureGuide`）：
  - 三幕：第一幕 20%，第二幕 55%，第三幕 25%。
  - 起承转合：各 25%。
  - 英雄之旅十二阶段、节拍表十五拍、多线（2–4 条线，在第 25%/50%/75% 附近交汇）、自由结构（每 10–20 章一个高潮，前 10–15% 建置，后 10–15% 收尾）。
- 章节范围：每次最多 10 章（`PLANNING_ACTION_CHAPTER_LIMIT`），默认 5 章；每章大纲目标 600 字（默认，上限 1000），软目标。运行时可能按批或逐章发请求（主进程新合同一次物理请求只生成一章），但最终落盘都是同一份连续大纲；交付文件按最终格式写。
- 必须连续：下一批从已覆盖的下一章开始；不能跳章；不能只覆盖一部分就丢弃后面的已确认内容。
- 每章标题格式（`plot-outline-contract.ts` 的 `validPlotOutlineEntry`）：

```
## 第N章：标题
正文非空
```

- 允许 `## 第0章：…` 序章；章号用阿拉伯数字；一个标题只能对应一章，不能写「第4–5章」合并条目（大纲阶段）；不能出现代码围栏、批次进度行、「后续概览」占位。
- 覆盖不足全书时，应用会在末尾写一行 `> 本大纲已覆盖至第 X 章（全书 N 章），其余章节将在后续批次继续生成。`，这种状态不算"已确认"。
- 一个容易误解的边界：`outlineProgress` 的 complete 判定并不要求存在章标题。长度 >50、最后章号不为 0、无可恢复检查点、无覆盖标记时，即使是一段没有 `## 第N章` 标题的长散文也会被判 complete。但生成合同（chapter-outline-v3）与后续蓝图/正文上下文都依赖章标题，所以本 skill 始终要求逐章标题；不要利用这个边界交付无标题大纲。
- 手动改过大纲后续批会 fail-closed，要求重新生成；所以交付时尽量一次成型，之后在 Pagekin 里改也要知道会影响续批。

### 3.7 章节蓝图（不属于本 skill 交付）

本 skill 只交付「设定 15 项 + 架构 4 项」，不生成章节蓝图。蓝图是架构 4/4 之后的下一步，字段与生成规则不在本文件展开；需要时再看 Pagekin 蓝图页。

## 4. 写作 Skill（可选导出）

Pagekin 设置 →「写作 Skills」可导入提示词型 `SKILL.md`（`src/shared/writing-skills.ts`）：

- 最大 64 KiB；最多 16 个随附文本文件；只接受 `.md/.markdown/.txt`。
- frontmatter：`name`（必填，`^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`）、`display_name`、`description`、`version`、`language`（`zh-CN`/`en-US`/`bilingual`）、`stage`（`planning`/`drafting`/`review`/`refinement`）。
- 阶段绑定：一个项目每阶段最多一个；工作流启动时冻结内容。设定与架构生成属于 `planning`。
- 不能含脚本、hook、子代理、工具依赖；相对引用会被判不兼容（本 skill 的导出文件是单文件，不含引用）。
- 安装前软件会展示内容，由作者确认。

## 5. 初始阶段最容易踩的坑

1. 只写核心大纲就点"下一步"：类型、篇幅、受众没齐，按钮是灰的。
2. 故事前提/世界观只写一两句：不足 50 字不算确认。
3. 角色少于 3 人，或没有主角：生成/名单不通过。
4. 关系指向名单外的人或自己：结构化名单校验失败。
5. 大纲只写到第 10 章就停：架构显示"部分完成"，不能进蓝图；要续批到 totalChapters。
6. 大纲章号重复、乱序、合并（第4–5章）：后续批会被拒绝或无法保存。
7. 全局写作要求写成逐章大纲：超过 600 字或含多条章节行会被判无效并触发一次替换；仍无效则不应用。
8. 改了设定/角色/世界观后再续写旧大纲：源事实指纹变了，旧检查点不能续，必须从第 1 章重新生成。
9. 对已粘贴确认的架构再点"AI 生成架构"：会覆盖已有内容；要改就单节编辑或用单节重新生成。
10. 蓝图生成后想重生成角色卡：被 `guardCharacterRegeneration` 拦住；角色要在蓝图之前定清楚。

## 6. 官网原文对照（用于确认产品意图）

- 设定页：「类型、篇幅、目标读者和核心大纲必填。其余可以空着，写好核心大纲后交给 AI 补全，之后随时能改。」
- 架构页：「前提、角色、世界观和情节大纲。四节都确认后，就可以逐章规划蓝图。」
- 章节蓝图页：单章细纲，字段为「这章在故事中的位置 / 本章目的 / 关键事件（起因 → 行动与阻碍 → 结果）/ 悬念钩子」；软件里对应「章节定位 / 主角小目标 / 冲突与转折 / 悬念钩子」。
- 官网明确：章节蓝图模板是普通文本，不是 `.ainovel` 一键导入包；新建作品没有"导入设定"入口，初始阶段的内容需要粘贴到对应字段/编辑器。
