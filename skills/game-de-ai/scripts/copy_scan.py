#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""copy_scan.py — 游戏文案与商店介绍确定性扫描器 v0.3（零依赖、零幻觉、毫秒级）

只做「机械可判定」的那一半：长度与字墙预算、连接词密度、客服/宣传腔、伪口语脏话与比喻堆砌、
句号癌与 UI 尾句号、零元指令废话、占位符保护。
需要判断力的部分（场景是否成立、人物像不像）由人/模型按 COPY_DEAI_GUIDE 的三层复核处理。

规则总表（G01–G17）：
  G01 长度与字墙预算 | G02 连接词密度 | G03 客服腔 | G04 宣传空话 | G05 解释已知 | G06 空泛评价
  G07 关联对仗句式   | G08 套话四字格 | G09 标点滥用 | G10 「的」密度 | G11 空格与标点连用
  G12 中英混排装饰   | G13 占位符登记 | G14 跨平台导流/泄漏词 (generic / taptap / miniapp)
  G15 去 AI 味最高原则守卫（拦截油腻伪口语脏话 & 生猛比喻堆砌）
  G16 反「句号癌」门禁（单段句号过密 / <8 核心字碎电报句断气 / UI 按钮选项末尾句号）
  G17 零元指令守卫（拦截「按 WASD 移动 / 点击下方按钮 / 永久加点 / 买牌钱」等说明书与调试腔）

用法:
  python copy_scan.py --file strings.txt --type ui
  python copy_scan.py --markdown STORE_DESC.md --platform taptap --fail-on-p1
  python copy_scan.py --json items.json --out report.json --fail-on-p1

退出码:
  0 = 扫描完成（未开启门禁，或开启 --fail-on-p0/--fail-on-p1 且未触发对应级别）
  1 = 开启 --fail-on-p0 或 --fail-on-p1 且命中阻断项
  2 = 输入参数或文件错误
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Dict, List, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ---------- 词表（识别线索，不是无脑禁词表） ----------
CONNECTIVES = [
    "然而", "因此", "此外", "值得一提的是", "不仅", "而且", "与此同时",
    "综上所述", "总而言之", "毫无疑问", "由此可见", "归根结底",
]
# 仅带逗号做「段首枚举」时计连接词；「最后一轮」里的「最后」不算
ENUM_ADVERBS = re.compile(r"(首先|其次|最后|另外|同时)[，,]")
CUSTOMER_SERVICE = [
    "抱歉", "请稍候", "您的", "我们将", "未能", "顺利完成", "操作失败",
    "感谢您的", "如有疑问", "敬请", "温馨提示",
]
PROMO = [
    "全新", "重磅", "震撼", "极致", "沉浸", "打造", "赋能", "无缝", "一站式",
    "颠覆", "匠心", "诚意之作", "不容错过", "沉浸式", "史诗级", "视听盛宴",
]
EXPLAIN = [
    "正如你所见", "如你所知", "我们已经", "你已经知道", "众所周知", "相信你",
    "你会发现", "值得注意的是", "需要指出的是",
]
EMPTY_EVAL = [
    "令人难忘", "深受喜爱", "广受好评", "别具一格", "独具匠心", "美轮美奂",
    "氛围感", "高级感", "很有质感", "沉浸感",
]
CORRELATIVE = [
    r"不是.{1,14}而是",
    r"既.{1,10}又",
    r"一边.{1,10}一边",
    r"越是.{1,10}越是",
    r"不仅.{1,14}还",
]
HIGH_IDIOMS = [
    "匠心独运", "别具一格", "独具匠心", "别出心裁", "精益求精", "无可挑剔",
    "令人难忘", "美轮美奂", "栩栩如生", "跃然纸上", "身临其境", "一览无余",
    "目不暇接", "琳琅满目", "应有尽有", "前所未有", "无处不在", "回味无穷",
    "垂涎欲滴", "宾至如归", "温馨舒适", "沉浸其中", "流连忘返", "叹为观止",
]

META_COPY_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (
        re.compile(r"(?:按下?|使用|通过)\s*(?:WASD|方向键|空格键|鼠标左键|左键点击)", re.I),
        "零元指令铁律：剔除按键说明书废话，改用场景内实物与视觉示能引导",
    ),
    (
        re.compile(r"(?:点击下方按钮|点击按钮继续|请点击此处)"),
        "零元指令铁律：删掉『点击按钮』保姆式提示",
    ),
    (
        re.compile(r"(?:永久加点|买牌钱|构筑流派|核心循环测试)"),
        "自报家门调试腔：必须转译为世界观内的实物名称",
    ),
]

PLATFORM_BANNED: Dict[str, List[Tuple[str, str]]] = {
    "generic": [],
    "taptap": [
        ("B站", "TapTap 商店物料禁止残留跨平台导流词"),
        ("B 站", "TapTap 商店物料禁止残留跨平台导流词"),
        ("bilibili", "TapTap 商店物料禁止残留 bilibili 平台词"),
        ("Bilibili Toy", "TapTap 商店物料禁止残留他站专属容器名"),
    ],
    "miniapp": [
        ("加QQ群", "小程序/互动容器包内禁止硬塞站外私域导流词"),
        ("加微信", "小程序/互动容器包内禁止硬塞站外私域导流词"),
    ],
}

LEN_BUDGET = {
    "button": 6,
    "nav": 6,
    "label": 8,
    "badge": 12,
    "choice": 20,
    "toast": 40,
    "ui": 40,
    "tutorial": 60,
    "item": 60,
    "notice": 60,
    "dialogue": 80,
    "shop": 80,
    "narration": 120,
    "prose_node": 120,
    "markdown": 260,
    "ending": 400,
}

UI_NO_PERIOD_TYPES = {"button", "nav", "label", "badge", "choice"}
PROSE_CADENCE_TYPES = {
    "dialogue", "narration", "prose_node", "tutorial", "item", "shop", "ending", "ui",
}
CORE_STRIP_RE = re.compile(r"[\s「」『』“”\"'（）()【】\[\]《》〈〉·—…，、；：？！,.!?:;]")
PLACEHOLDER = re.compile(r"(\{[^{}]{0,24}\}|%[sdif]|\{\{[^{}]{0,24}\}\}|\$\w+|<\/?[a-zA-Z][^>]{0,40}>)")


def _core_char_len(s: str) -> int:
    s_clean = PLACEHOLDER.sub("X", s)
    return len(CORE_STRIP_RE.sub("", s_clean))


def scan_item(it: Dict, platform: str = "generic") -> List[Tuple[str, str, str, str]]:
    """返回 [(rule_id, 级别, 证据, 建议)]"""
    hits: List[Tuple[str, str, str, str]] = []
    text = it.get("text", "").strip()
    t = it.get("type", "ui")
    n = len(text)
    if not n:
        return hits

    # G01 长度预算
    budget = LEN_BUDGET.get(t, 40)
    if n > budget:
        hits.append(("G01", "P1", f"{n} 字 > {t} 预算 {budget} 字", "按类型拆句或删冗余解释，死守单屏零字墙"))

    # G02 连接词密度
    cc = sum(text.count(w) for w in CONNECTIVES) + len(ENUM_ADVERBS.findall(text))
    if cc and (cc >= 2 or (n <= 40 and cc >= 1)):
        found = [w for w in CONNECTIVES if w in text] + ENUM_ADVERBS.findall(text)
        hits.append(("G02", "P1" if cc >= 2 else "P2", f"连接词 {cc} 个: " + ",".join(found), "删连接词，靠动作语序承接"))

    # G03 客服腔
    cs = [w for w in CUSTOMER_SERVICE if w in text]
    if cs:
        hits.append(("G03", "P1", "客服腔: " + ",".join(cs), "改成「发生了什么 + 下一步」"))

    # G04 宣传腔
    pr = [w for w in PROMO if w in text]
    if pr:
        hits.append(("G04", "P1", "宣传腔: " + ",".join(pr), "换成玩家可核对的具体机制、数字或事实"))

    # G05 解释已知信息
    ex = [w for w in EXPLAIN if w in text]
    if ex:
        hits.append(("G05", "P2", "解释已知: " + ",".join(ex), "删掉，让画面或行动自己说话"))

    # G06 空评价
    ev = [w for w in EMPTY_EVAL if w in text]
    if ev:
        hits.append(("G06", "P2", "无事实评价: " + ",".join(ev), "换成一个具体物件或动作细节"))

    # G07 对仗/关联句式
    cor = [p for p in CORRELATIVE if re.search(p, text)]
    if cor:
        hits.append(("G07", "P2", f"关联句式 {len(cor)} 处", "避免『不是…而是…』AI 高频对仗，直陈事实"))

    # G08 套话四字格
    idm = [w for w in HIGH_IDIOMS if w in text]
    if idm:
        hits.append((
            "G08",
            "P2" if len(idm) >= 2 or n < 30 else "P3",
            "套话四字格: " + ",".join(idm),
            "换成具体动作或物件，不用空泛评价词",
        ))

    # G09 标点滥用
    if text.count("——") >= 2 or (text.count("—") >= 2 and n < 60):
        hits.append(("G09", "P2", f"破折号 {text.count('—')} 个", "换逗号或句号"))
    if text.count("！") + text.count("!") >= 2:
        hits.append(("G09", "P2", "感叹号 ≥2", "一条提示最多一个感叹号"))
    if text.count("…") >= 3:
        hits.append(("G09", "P3", "省略号 ≥3", "一屏最多一处"))

    # G10 「的」结构密度
    if n >= 12:
        adj = len(re.findall(r"[\u4e00-\u9fa5]的", text))
        if adj >= max(3, n // 12):
            hits.append(("G10", "P2", f"「的」结构 {adj} 处（修饰词偏密）", "删修饰词，落到动词与名词"))

    # G11 连续空格 / 标点连用
    if re.search(r"[ \t]{2,}", text):
        hits.append(("G11", "P3", "连续空格", "清掉多余空格"))
    if re.search(r"[，。！？；：]{2,}", text):
        hits.append(("G11", "P3", "中文标点连用", "只留一个标点"))

    # G12 中英混排装饰
    if t != "markdown" and re.search(r"[\u4e00-\u9fa5]\s?[A-Za-z]{2,}", text) and not PLACEHOLDER.search(text):
        hits.append(("G12", "P3", "中文句里夹英文词", "除非世界观或专名如此，否则改中文"))

    # G13 占位符保护登记
    ph = PLACEHOLDER.findall(text)
    if ph:
        hits.append(("G13", "INFO", "占位符: " + " ".join(ph[:6]), "改写时必须原样保留"))

    # G14 跨平台泄漏词
    for bad_word, reason in PLATFORM_BANNED.get(platform, []):
        if bad_word.lower() in text.lower():
            hits.append(("G14", "P0", f"命中平台红线词: {bad_word}", reason))

    # G15 去 AI 味最高原则 —— 拦截油腻伪口语脏话 & 生猛比喻堆砌
    greasy_slang = [w for w in ("他妈的", "妈的", "老子", "牛逼", "操蛋", "狗日的", "瞎几把", "吊打") if w in text]
    if len(greasy_slang) >= 2 or (len(greasy_slang) >= 1 and n <= 40):
        hits.append((
            "G15",
            "P1",
            "油腻伪口语脏话: " + ",".join(greasy_slang),
            "去 AI 味不是把句子弄脏，是把句子弄实：改写现场、物理动作与责任边界",
        ))
    similes = re.findall(
        r"(?:(?<![摄录图画肖偶雕石])像|仿佛|宛如|好似|犹如)"
        r"[^，。！？；\n]{0,16}"
        r"(?:一样|一般|似的|般|一把[\u4e00-\u9fa5]{1,4}|一记[\u4e00-\u9fa5]{1,4}|一道[\u4e00-\u9fa5]{1,4})",
        text,
    )
    if len(similes) >= 2:
        hits.append(("G15", "P1", f"单条堆砌比喻 ({len(similes)} 处)", "删生猛比喻堆砌，直写具体物理动作与后果"))

    # G16 反「句号癌」与 UI 尾句号门禁
    if t in UI_NO_PERIOD_TYPES and re.search(r"。[\s」』”\"）)\]]*$", text):
        hits.append(("G16", "P1", f"UI 短签 ({t}) 末尾残留句号『。』", "清除按钮/选项/徽章末尾句号"))

    if t in PROSE_CADENCE_TYPES:
        for para in [p.strip() for p in text.splitlines() if p.strip()]:
            p_count = para.count("。")
            if len(para) <= 120 and p_count >= 3:
                hits.append((
                    "G16",
                    "P1",
                    f"单段 {len(para)} 字连打 {p_count} 个句号（句号癌）",
                    "单段 <=120 字最多 2 个句号，中间气口改逗号",
                ))
                break
            parts = para.split("。")
            for idx in range(len(parts) - 1):
                clause = parts[idx].strip()
                nxt = re.sub(r"[」』”\"）)\]\s]", "", parts[idx + 1])
                if nxt:
                    clen = _core_char_len(clause)
                    if 0 < clen < 8:
                        hits.append((
                            "G16",
                            "P1",
                            f"短碎句仅 {clen} 字即打句号断气 (『{clause}。』)",
                            "合并进后句或改逗号，根治 AI 碎电报句",
                        ))
                        break

    # G17 零元指令守卫（Zero Meta-Copy）
    if t != "markdown":
        for pat, fix_msg in META_COPY_PATTERNS:
            m = pat.search(text)
            if m:
                hits.append(("G17", "P1", f"元指令/自报家门废话: 『{m.group(0)}』", fix_msg))
                break

    return hits


def parse_markdown_lines(md_path: Path) -> List[Dict]:
    items: List[Dict] = []
    in_fence = False
    for idx, raw in enumerate(md_path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not s:
            continue
        if s.startswith("#") or s.startswith("---") or s.startswith("|---") or s.startswith("*注："):
            continue
        clean = re.sub(r"^[-*+]\s+", "", s)
        clean = re.sub(r"^\d+\.\s+", "", clean)
        clean = re.sub(r"\*\*([^*]+)\*\*", r"\1", clean)
        clean = re.sub(r"`[^`]+`", "", clean).strip()
        if len(clean) >= 4:
            items.append({"id": f"L{idx}", "type": "markdown", "text": clean})
    return items


def main() -> int:
    ap = argparse.ArgumentParser(description="游戏文案与商店介绍确定性去 AI 味扫描器 v0.3 (G01–G17)")
    ap.add_argument("--file", default="", help="纯文本文件（一行一条玩家可见文案）")
    ap.add_argument("--markdown", default="", help="Markdown 商店介绍或设定文档（自动跳过代码块与标题）")
    ap.add_argument("--json", default="", help="JSON 数组 [{'id','type','text'}]")
    ap.add_argument("--type", default="ui", help="默认文案类型（button/choice/dialogue/narration 等）")
    ap.add_argument("--platform", default="generic", choices=sorted(PLATFORM_BANNED.keys()), help="平台红线词表")
    ap.add_argument("--out", default="", help="JSON 报告路径（默认 <输入文件>.copy_scan.json；传 - 则不落盘）")
    ap.add_argument("--fail-on-p0", action="store_true", help="命中 P0 时返回退出码 1")
    ap.add_argument("--fail-on-p1", action="store_true", help="命中 P0 或 P1（字墙/句号癌/元指令/伪口语/客服宣传腔）时返回退出码 1")
    args = ap.parse_args()

    items: List[Dict] = []
    src_file = ""
    if args.json:
        src_file = args.json
        items = json.loads(Path(args.json).read_text(encoding="utf-8-sig"))
        for i, it in enumerate(items):
            it.setdefault("id", f"item{i}")
            it.setdefault("type", args.type)
    elif args.markdown:
        src_file = args.markdown
        items = parse_markdown_lines(Path(args.markdown))
    elif args.file:
        src_file = args.file
        lines = Path(args.file).read_text(encoding="utf-8-sig", errors="replace").splitlines()
        for i, l in enumerate(lines, 1):
            if not l.strip() or l.lstrip().startswith("#"):
                continue
            items.append({"id": f"L{i}", "type": args.type, "text": l.strip()})
    else:
        print("[copy_scan] 需要 --file、--markdown 或 --json", file=sys.stderr)
        return 2

    lvl_count = {"P0": 0, "P1": 0, "P2": 0, "P3": 0, "INFO": 0}
    rule_count: Dict[str, int] = {}
    flagged_items = []
    for it in items:
        hits = scan_item(it, platform=args.platform)
        if hits:
            flagged_items.append({
                "id": it["id"],
                "type": it.get("type"),
                "text": it["text"],
                "hits": [{"rule": h[0], "level": h[1], "evidence": h[2], "fix": h[3]} for h in hits],
            })
            for h in hits:
                lvl_count[h[1]] = lvl_count.get(h[1], 0) + 1
                if h[1] != "INFO":
                    rule_count[h[0]] = rule_count.get(h[0], 0) + 1

    real_flagged = sum(1 for x in flagged_items if any(h["level"] != "INFO" for h in x["hits"]))
    report = {
        "source": src_file,
        "platform": args.platform,
        "items": flagged_items,
        "summary": {
            "total": len(items),
            "flagged": real_flagged,
            "by_level": lvl_count,
            "by_rule": rule_count,
        },
    }

    print(
        f"[copy_scan] items={len(items)} flagged={real_flagged} "
        f"P0={lvl_count['P0']} P1={lvl_count['P1']} P2={lvl_count['P2']} P3={lvl_count['P3']}"
    )
    for rid, c in sorted(rule_count.items(), key=lambda x: -x[1]):
        print(f"  {rid}: {c}")

    if args.out != "-":
        out_path = args.out or (src_file + ".copy_scan.json")
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[copy_scan] report: {out_path}")

    if args.fail_on_p1 and (lvl_count["P0"] + lvl_count["P1"]) > 0:
        return 1
    if args.fail_on_p0 and lvl_count["P0"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
