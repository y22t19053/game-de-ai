# game-de-ai

> 让 AI 参与做的游戏，少一点 AI 味。

[![ci](https://github.com/y22t19053/game-de-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/y22t19053/game-de-ai/actions/workflows/ci.yml)
![node](https://img.shields.io/badge/node-%E2%89%A522-informational)
![license](https://img.shields.io/badge/license-MIT-blue)

> **Adversarial multi-agent delivery court + cross-engine truth gates + 8 workflow skills for shipping indie games without AI slop.**

### English Overview

Coding agents make shipping fast — and rubber-stamping broken builds even faster. When the same model writes the code, runs a shallow test, and grades its own output 8/10, *"all checks green"* only proves the checks stopped where the author stopped.

**`game-de-ai`** pairs **8 lifecycle agent skills** (`skills/`, compliance layer) with **deterministic cross-engine & audio/prose truth gates** (`tools/`, static/media gate layer) and a **zero-dependency Node.js ESM adversarial court** (`court/src/court.mjs`, institutional enforcement layer) that plugs into terminal coding agents (`grok-build`, Claude Code, Codex, MCP workflows):

- **Hard Role & Evidence Separation (enforced in code, locked by 33 negative-first tests):**
  - `SELF_VERIFICATION` — The agent/executor that produced an artifact is rejected if it tries to verify it.
  - `JUDGE_IS_AUTHOR` / `JUDGE_IS_ADVOCATE` — Proposal authors and advocates cannot sit as judge on the same case.
  - `EVIDENCE_LAUNDERING` — Model inference cannot be registered as independently verified mechanical/human evidence.
  - `JURY_SEAL_BROKEN` — Each juror ballot is SHA-sealed into an isolated file; tampering turns `audit verify` red.
  - `NO_EVIDENCE_CITED` / `EVIDENCE_SOURCE_MISSING` — Rulings require ≥20 chars of reasoning backed by admitted, existing evidence files.
- **Cross-Engine Pitfall & Gameplay Truth Gates (`tools/` & `copy_scan.py`, zero third-party Python deps):**
  - `pitfall_doctor.py` — Blocks `>1000`-line monoliths (`<=650L` modular redline), silent WebGL `catch -> Canvas2D` fake stage fallbacks, `ffmpeg -f gdigrab` screen hijacking, Godot `[autoload]` export-exclusion crashes, and H5 external CDN leaks.
  - `audio_truth_qc.py` — Verifies `20–35s` unedited gameplay MP4s, catching continuous 400Hz hum noise floors, pure-sine `Oscillator` electronic beeps (`2450Hz` fake gun dry-fire), `setInterval` machine-gun footsteps, and non-standard `yuvj420p` ranges.
  - `copy_scan.py` (G01–G17) — Blocks single-screen text walls, telegraph "period cancer", fake-colloquial profanity padding, and meta-copy (*"Press WASD to move"*).
- **Production Telemetry (not synthetic demo data):** 20 real game-production cases, 53 evidence artifacts, 31 cross-examination rounds, 65 jury ballots, and **468 hash-chained audit log entries**. Red-teamed against 23 adversarial bypass attempts (21 blocked in code; 2 structural trade-offs documented openly below).

```bash
git clone https://github.com/y22t19053/game-de-ai && cd game-de-ai
npm test                                              # Run 33 adversarial court & arsenal tests (0 npm deps)
node court/bin/court.mjs metrics show --root court    # Inspect metrics across 20 real production cases
node court/bin/court.mjs case list --root court       # List dockets & rulings
python tools/pitfall_doctor.py .                      # Run cross-engine monolith & pitfall preflight
```

---
一套「AI 做游戏」的验收装置，四样东西：

| 目录 | 是什么 | 拿什么证明它有用 |
|---|---|---|
| [`skills/`](skills/) | 八个作业规范（Markdown skill，给 AI 用）：需求、摸底、视觉、文案、视角、海报、封盘物料、交付 | 15 条铁律、分流三档、A–H 主流程、R1–R12 反 AI 视觉规则、59 份制度档案 |
| [`court/`](court/) | 交付法庭：零依赖 Node，证据 / 争议 / 陪审 / 裁决 / 任务全留痕 | 20 个案卷、53 条证据、468 条哈希链日志、33 个自动化测试 |
| [`tools/`](tools/) | 跨引擎静态体检与音视频真值门禁（零三方 Python 依赖） | `pitfall_doctor.py`（拦巨石与假降级）、`audio_truth_qc.py`（拦电流底噪与电子假拟音）、`copy_scan.py`（G01–G17） |
| [`docs/`](docs/) | 把它们接起来的四份规范 | 制度动机 / 多执行端并行 / 三类证据 / 合并·出包·投稿闸门 |


### v1.0.0 新增：单步收口闸门、多视口真图连拍与零依赖 C++17 熔断守卫

- `tools/ship_gate.py`：把静态红线检查、四闸开源自检与自动化测试命令压缩为单条命令，并追加防篡改 SHA-256 `SHIP_RECEIPTS.jsonl` 收据。
- `tools/opensource_hygiene_gate.py`：四闸清理工具（`audit` / 保透明通道 `strip-png` / 8 MB `slice-zip`）。
- `skills/game-de-ai/scripts/shot.mjs --matrix`：单次拉起无头浏览器连拍 `1440x900` / `390x844` / `844x390` 2× 真机视口，并硬断言 WebGL 静默假降级与安全区碰撞。
- `hooks/agent_guard.cpp`：单文件 C++17 `PreToolUse`/`PostToolUse` 安全与 2-Strike/`stepIdx` 上下文熔断守卫（支持环境变量 `AGENT_READONLY_DIRS` 与 `AGENT_MAX_STEPS`）。

## 它解决什么问题

AI 让做游戏变快了，也让「糊」变快了。速度上去了，判断力没跟上，于是这些句子变得很便宜：

- 「截图我看过了，做好了。」——其实那是半年前的图。
- 「测试全绿，可以发了。」——测试全绿只证明测试写到了那里。
- 「已经上架了，完成。」——上架证明的是文件能下载，不是这游戏能玩。
- 「AI 评审说 8 分。」——AI 评审和 AI 作者是同一个底模。

这个仓库不加新功能，只做一件事：**把这些说法变成可查的事**。说「做好了」得指出哪张截图、哪次真机运行；说「好玩」得有人真的玩过；说「完成」得有一个不参与开发的人按清单验收过。

## 30 秒上手

```bash
git clone https://github.com/y22t19053/game-de-ai && cd game-de-ai
npm test                                              # 33 个制度与工具链测试
node court/bin/court.mjs metrics show --root court    # 20 个案卷汇总
node court/bin/court.mjs audit verify --root court    # 现在会报红，见下文
node court/bin/court.mjs case list --root court       # 案卷清单
python tools/pitfall_doctor.py .                      # 跨引擎巨石与暗坑静态扫描
```

CLI 参数顺序是 **组 → 动作 → 选项**：`case list --root court` 对，`--root court case list` 会打印用法。
可用组：`case evidence brief dispute cross jury judge task precedent redteam cost audit metrics log`。

证据流转：`submit → register → admit | reject`（`challenge` / `withdraw` 另记）。
陪审：`jury initial`（读书状前）→ `jury vote`（须 `--supports` 与 `--no-counter`，或 `--against`）。

## court 是什么

不是给 Agent 换个「法官」的名字，而是把英美对抗制、冰岛自由邦的分布式执行、张居正的考成法写成**会拒绝你**的代码。零依赖 ESM，一个 `src/court.mjs` 加一个 CLI。

被测试锁住的规则（每一条都先违规、再断言被拒——只测顺利路径不算测规则）：

- 方案作者不得任本案法官；控辩不得任法官 —— `JUDGE_IS_AUTHOR` / `JUDGE_IS_ADVOCATE`
- 执行人不得验收自己的产出 —— `SELF_VERIFICATION`
- 模型推论不得标记为「已独立验证」 —— `EVIDENCE_LAUNDERING`
- 裁决须 ≥20 字理由，每个论点必须挂一条已入卷证据 —— `NO_EVIDENCE_CITED` / `EVIDENCE_NOT_ADMITTED`
- 陪审每人一份带 sha 密封的独立文件，改一个字审计即红 —— `JURY_SEAL_BROKEN`
- 跨项目先例不得作绑定先例；失效或被推翻的先例不得引用 —— `PRECEDENT_CROSS_PROJECT` / `PRECEDENT_DEAD`
- 任务必须带期限与可被第三方执行的验收标准（≥10 字），否则不许派；交付不得只报「完成了」
- 有未销任务不得结案；尚未裁决不得派执行任务 —— `NO_RULING`
- 引用的证据文件必须真实存在 —— `EVIDENCE_SOURCE_MISSING`

## 实测数据（不是宣传语）

20 个案卷（重大 8 / 普通 10 / 高风险 2）、53 条证据、31 轮交叉询问、65 张陪审票、22 个任务、43 个缺陷记录、468 条哈希链审计日志。

**现在的 `audit verify` 是红的**：75 条问题 = 11 条「证据文件已不在」（这些任务的证据原本在作者本机的私有目录，不进公开仓）+ 9 条逾期任务 + 55 条「初判迟到」（书状入卷之后才补记初判）。这不是 bug。制度把「你没按时做」和「你引用的东西已经不在」都记下来，而不是替你掩盖；逾期只记录、不自动追缴（见「限制」）。**一个永远绿的审计器没有价值。**

红队 23 次攻击，挡住 21 次。没挡住的两处不打算补：

- **A4 用篇幅占优压倒对方**：纪律层不设字数上限，800 字只讲一条主张也算过闸（已知弱点 I-01）
- **A11 批量申报把闸门刷绿**：闸门只保来源力、不保收敛力（C-001 裁决认定的设计边界）

弱点写在文档里，比写在事后复盘里便宜。

## 限制（写在前面）

- 「独立性」只有「独立上下文 + 不同输入包」一层。同一底模的法官，独立性是打折的。
- 陪审 n=5 不构成统计保证，只是「多一个人看一眼」。
- token 成本未插桩。`metrics show` 里的 `"tokens": "unavailable"` 就是它诚实的地方，不编数字。
- 逾期任务只记录不通知，无跨案依赖，无双人并发写测试（单人使用场景，写入串行）。

## skills/：八个作业规范

按一个项目的生命周期排，详见 [`skills/README.md`](skills/README.md)。

| 阶段 | 技能 | 一句话 |
|---|---|---|
| 动手前 | `prompt-contract` | 把一句「优化一下」变成 9 字段任务书 |
| 动手前 | `project-audit` | 只读摸底：「文档 vs 现实」冲突表 + `<=650` 行巨石/两败熔断体检，0 行改动 |
| 做的过程 | `game-de-ai` | 视觉与文案主流程：定向 → 实物化 UI（Diegetic UI） → 素材 → 实施 → 真实预览 |
| 做的过程 | `poster-brief` | 当天要发的海报：4 行 brief → 出图 → 只调四层 |
| 做的过程 | `voice-deai` | 文案「太 AI 味」：逐句对照 + 七项自检 |
| 做的过程 | `pov-guard` | 对话与旁白的视角边界：角色不知道的事不许他知道 |
| 收尾 | `goldmaster-showcase` | 上架封盘双重焊死调试后门锁 `SHA-256`，并在 `tools/` 零污染产出 1080p 套图与 2分+ 实机视频 |
| 收尾 | `delivery-gate` | 想说「做完了」之前，先答四问证据表并过 `20~35s` 有声实机真值门禁 |

`game-de-ai` 是主流程，其余七个管边界。它们都靠 agent 自觉；`court/` 与 `tools/` 是这套规范的强制版——**技能靠自觉，法庭与门禁脚本靠代码拒绝**。

- 15 条铁律：先有命题再有像素 / 一款游戏一个身份 / 指不回方向的装饰删掉 / 不碰玩法 / 必须真实预览截图 / 一次只改一个维度 / 明确「不要什么」清单 / 用户拍板 / 素材必须进清单 / 经验回写 / 三案差异 ≥4 维 / 门下省先独立成文 / 文案也是身份 / 改文案不补事实 / AI 检测器分数不是标准
- 分流三档（轻 / 中 / 重），重档按「省—部」分工：礼部考据、兵部构图、工部实施、刑部裁决规范例外
- 主流程 A–H：项目理解 → 艺术指导 → **方向确认（必须停等用户拍板）** → 视觉规范 → 素材生产 → 前端实施 → 真实预览 → 经验沉淀
- `skills/game-de-ai/references/history/`：59 份制度档案（古代官僚制度怎么变成可执行流程），写自己的流程时当史料库查
- 安装：把技能目录放进 agent 的 skills 目录 —— DeepSeek Harness `~/.dsh/skills/`，Claude Code `.claude/skills/`

## docs

- [`docs/WHY.md`](docs/WHY.md)：为什么是「法庭」，而不是一张 checklist
- [`docs/MULTI_AGENT.md`](docs/MULTI_AGENT.md)：多个执行端并行改一个游戏工程怎么不互相踩（worktree 隔离 / 独占文件域 / 派单七要素 / 合并门禁四步）
- [`docs/EVIDENCE_TIERS.md`](docs/EVIDENCE_TIERS.md)：机械 / 真人 / 发行三类证据不得混用
- [`docs/GATES.md`](docs/GATES.md)：合并闸门、出包闸门、投稿闸门（含禁 AI 的 jam 与 AI 披露的坑）

## 溯源与许可

MIT，见 [LICENSE](LICENSE)。
`skills/game-de-ai/references/impeccable/` 摘编自 [pbakaus/impeccable](https://github.com/pbakaus/impeccable)（Apache-2.0，已修改），见 [THIRD_PARTY.md](THIRD_PARTY.md)。
案卷里的项目名（roll-cut-die / 1-6 / bistro-rush / diceverse 等）都是作者自己的游戏，作为真实案卷保留——它们不是演示数据，是这套制度实际处理过的事。
