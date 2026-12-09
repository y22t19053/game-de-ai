# scripts/

## 1. `shot.mjs` · 无头浏览器真机截图

零 npm 依赖截图工具（Node 内置模块 + CDP over WebSocket），自动探测本机 Edge / Chrome，把 `visual/prototype/` 渲染成 `2×` PNG 供视觉验收。

```bash
node shot.mjs --url "file:///<project>/visual/prototype/index.html" \
  --out "<project>/visual/preview/main-1440x900.png" \
  --width 1440 --height 900 --scale 2
```

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| `--url` | `http(s)://`、`file:///…`、`data:` 或本机存在的文件路径 | 必填 |
| `--out` | 输出 PNG 路径 | 必填 |
| `--width` / `--height` | 视口尺寸（CSS px） | 1440 / 900 |
| `--scale` | `deviceScaleFactor` | 2 |
| `--full` | 整页截图（移动端长页用） | 关 |
| `--wait` | 截图前等待 ms（等字体/图片） | 0 |
| `--timeout` | 总超时 ms | 30000 |
| `--browser` | 指定浏览器可执行文件 | 自动探测 |

要点：
- **带 query 的深链**写完整 `file:///` URL：`file:///<project>/index.html?screen=game`。
- **查 `content.width`**：大于 `--width` 说明页面横向溢出（常见于绝对定位装饰件），必须修。
- **移动端窄屏**用 `--width 390 --height 844 --full`，重点检查顶部宿主栏遮挡与 4 人局手牌裁切。
- Godot 工程不要用本脚本截网页，走 Godot 视口截图或 [`goldmaster-showcase`](../../goldmaster-showcase/SKILL.md) 管线。

---

## 2. `copy_scan.py` · 游戏文案去 AI 味静态门禁（G01–G17）

零依赖 Python 标准库扫描器，毫秒级筛出机械可判定的文案病灶，支持 `--fail-on-p1` 作为 CI / 提交前硬门禁。

```bash
python copy_scan.py --json items.json --out report.json --fail-on-p1
python copy_scan.py --file dialogue.txt --type dialogue --fail-on-p1
python copy_scan.py --markdown STORE_COPY.md --platform taptap --fail-on-p0
```

| 规则 | 级别 | 拦截对象 |
| --- | --- | --- |
| `G01` | P1 | 长度超预算 / 单屏字墙（如 `button <= 6`、`choice <= 20`、`narration <= 120`） |
| `G02–G04` | P1/P2 | 连接词堆砌（然而/因此/此外）、客服腔（抱歉/您的/温馨提示）、宣传空话（极致/沉浸式/赋能） |
| `G05–G12` | P2/P3 | 解释已知、无事实评价、`不是…而是…` 对仗、套话四字格、破折号/感叹号滥用、「的」过密、中英混排 |
| `G13` | INFO | 占位符登记（`{name}`、`%s`、`$var`、HTML 标签，改写后必须 diff 核对未丢） |
| `G14` | P0 | 跨平台物料导流/泄漏词（`--platform taptap` / `miniapp`） |
| `G15` | P1 | 伪口语脏话（他妈的/老子/牛逼等）与单条 `>=2` 处生猛比喻堆砌 |
| `G16` | P1 | **反句号癌**：`<=120` 字单段 `>=3` 个句号、`<8` 核心字碎电报句乱断气、UI 按钮/选项末尾残留 `。` |
| `G17` | P1 | **零元指令**：`按 WASD 移动`、`点击下方按钮`、`永久加点`、`买牌钱` 等说明书废话与自报家门调试词 |
