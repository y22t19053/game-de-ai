#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pitfall_doctor.py — 跨引擎工程防翻车与巨石文件静态体检器（零三方依赖）

沉淀自 20+ 款 Godot 4 / Three.js WebGL / 2D Canvas / H5 独立游戏复盘：
  1. 模块化与防死循环：业务源码 >650 行预警 (WARN)，>1000 行巨石红牌 (HIGH)
  2. 反假舞台与抓屏污染：
     - 拦截 WebGLRenderer / getContext('webgl') 在 catch 中静默退回 Canvas2D 假舞台
     - 拦截脚本调用 ffmpeg -f gdigrab / ddagrab 抓前台桌面全屏
     - 预警手搓大量 sin/cos 骨骼欧拉角循环（应优先走真实动捕/骨骼资产）
  3. Godot 4 导出与物理高频暗坑：
     - [autoload] 命中 export_presets.cfg 的 exclude_filter（正式包启动秒崩）
     - 无 .godot/global_script_class_cache.cfg 时裸引全局 class_name 未 preload
     - BoxShape3D 地面厚度 <= 0.12m 引发高速下落 Y 轴隧穿
     - deck_clamp 边距 <= LINE_REACH 引发读档首帧秒跳关
     - Web 导出动态创建 LineEdit 引发移动端 H5 软键盘锁死视口
  4. H5 / 小程序容器门禁：
     - 入口 index.html >= 1MB、残留外部 http(s):// CDN、缺 viewport、引用不存在的本地资产

用法:
  python tools/pitfall_doctor.py <repo_path>
  python tools/pitfall_doctor.py <repo_path> --json --fail-on-high
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import pathlib
import re
import sys
from typing import Dict, List

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKIP_DIRS = {
    ".git", ".godot", "node_modules", ".agents", "__pycache__",
    "builds", "build", "dist", "release", "vendor", "third_party",
    ".tmp", "_tmp", "_audit", "_history", "venv", ".venv",
}

BIZ_CODE_EXTS = {".gd", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".css"}
DATA_OR_TEST_SKIP_SUBSTR = (
    ".test.", ".spec.", ".bench.", ".verify.", ".min.",
    "lexicon", "questions.", "cases-data.", "storylines.",
)


def _parse_godot_autoloads(proj_txt: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    in_auto = False
    for ln in proj_txt.splitlines():
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            in_auto = s.lower() == "[autoload]"
            continue
        if in_auto and "=" in s and not s.startswith(";"):
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip().strip('"').lstrip("*")
    return out


def _parse_export_excludes(exp_txt: str) -> List[str]:
    excludes: List[str] = []
    for m in re.finditer(r'^exclude_filter="([^"]*)"', exp_txt, flags=re.M):
        for pat in m.group(1).split(","):
            p = pat.strip()
            if p:
                excludes.append(p)
    return excludes


def _scan_thin_colliders_tscn(tscn_path: pathlib.Path, repo: pathlib.Path) -> List[Dict]:
    hits: List[Dict] = []
    txt = tscn_path.read_text(encoding="utf-8", errors="replace")
    for m in re.finditer(r'\[sub_resource\s+type="BoxShape3D"[^\]]*\](.*?)(?=\n\[|\Z)', txt, flags=re.S):
        sz = re.search(
            r"size\s*=\s*Vector3\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)\s*\)",
            m.group(1),
        )
        if sz:
            wx, hy, wz = float(sz.group(1)), float(sz.group(2)), float(sz.group(3))
            if wx >= 4.0 and wz >= 4.0 and 0.0 < hy <= 0.12:
                line_no = txt[: m.start()].count("\n") + 1
                hits.append({
                    "severity": "WARN",
                    "code": "GODOT_THIN_FLOOR_COLLIDER",
                    "loc": f"{tscn_path.relative_to(repo).as_posix()}:{line_no}",
                    "msg": f"BoxShape3D 地面尺寸 ({wx}x{hy}x{wz}) 厚度仅 {hy}m (<=0.12m)，高速击飞/下落易发生 Y 轴隧穿。",
                })
    return hits


def _scan_thin_colliders_gd(gd_path: pathlib.Path, repo: pathlib.Path) -> List[Dict]:
    hits: List[Dict] = []
    lines = gd_path.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, ln in enumerate(lines):
        if "BoxShape3D" in ln:
            window = "\n".join(lines[max(0, i - 2): min(len(lines), i + 6)])
            sz = re.search(
                r"\.size\s*=\s*Vector3\(\s*([0-9.]+)\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)\s*\)",
                window,
            )
            if sz:
                wx, hy, wz = float(sz.group(1)), float(sz.group(2)), float(sz.group(3))
                if wx >= 4.0 and wz >= 4.0 and 0.0 < hy <= 0.12:
                    hits.append({
                        "severity": "WARN",
                        "code": "GODOT_THIN_FLOOR_COLLIDER",
                        "loc": f"{gd_path.relative_to(repo).as_posix()}:{i + 1}",
                        "msg": f"代码中 BoxShape3D 尺寸 ({wx}x{hy}x{wz}) 厚度仅 {hy}m (<=0.12m)，建议加厚至 >=0.24m。",
                    })
    return hits


def _is_biz_source_candidate(rel_posix: str, fn_low: str) -> bool:
    parts_low = [p.lower() for p in rel_posix.split("/")]
    if any(seg in ("tests", "test", "vendor", "third_party", "addons", "story", "data") for seg in parts_low[:-1]):
        return False
    if any(tok in fn_low for tok in DATA_OR_TEST_SKIP_SUBSTR):
        return False
    return True


def scan_repo(repo: pathlib.Path) -> Dict:
    findings: List[Dict] = []
    if not repo.exists():
        raise FileNotFoundError(f"Repo not found: {repo}")

    godot_roots: List[pathlib.Path] = []
    if (repo / "project.godot").exists():
        godot_roots.append(repo)
    for sub in sorted(repo.iterdir()):
        if sub.is_dir() and sub.name not in SKIP_DIRS and (sub / "project.godot").exists():
            godot_roots.append(sub)

    for gr in godot_roots:
        proj_txt = (gr / "project.godot").read_text(encoding="utf-8", errors="replace")
        cache_exists = (gr / ".godot/global_script_class_cache.cfg").exists()
        autoloads = _parse_godot_autoloads(proj_txt)

        gd_files = [p for p in sorted(gr.rglob("*.gd")) if not (set(p.parts) & SKIP_DIRS)]
        tscn_files = [p for p in sorted(gr.rglob("*.tscn")) if not (set(p.parts) & SKIP_DIRS)]

        exp_cfg = gr / "export_presets.cfg"
        has_web_export = False
        if exp_cfg.exists():
            exp_txt = exp_cfg.read_text(encoding="utf-8", errors="replace")
            has_web_export = 'platform="Web"' in exp_txt
            if autoloads:
                excludes = _parse_export_excludes(exp_txt)
                for auto_name, res_path in autoloads.items():
                    rel_res = res_path.replace("res://", "")
                    matched_pat = next((pat for pat in excludes if fnmatch.fnmatch(rel_res, pat)), None)
                    if matched_pat:
                        findings.append({
                            "severity": "HIGH",
                            "code": "GODOT_AUTOLOAD_EXCLUDE_CRASH",
                            "loc": (gr / "project.godot").relative_to(repo).as_posix(),
                            "msg": f"Autoload `{auto_name}` ({res_path}) 命中了 export_presets.cfg 排除规则 `{matched_pat}`，导出包启动必报 File not found 崩溃。",
                        })

        declared_classes: Dict[str, str] = {}
        for gp in gd_files:
            txt = gp.read_text(encoding="utf-8", errors="replace")
            m = re.search(r"^\s*class_name\s+([A-Za-z_][A-Za-z0-9_]*)", txt, flags=re.M)
            if m:
                declared_classes[m.group(1)] = gp.relative_to(repo).as_posix()

        if declared_classes and not cache_exists:
            cls_alt = "|".join(re.escape(c) for c in declared_classes)
            type_re = re.compile(rf":\s*({cls_alt})\b")
            for gp in gd_files:
                txt = gp.read_text(encoding="utf-8", errors="replace")
                for idx, ln in enumerate(txt.splitlines(), 1):
                    hit = type_re.search(ln)
                    if hit and f"const {hit.group(1)}" not in txt and f"class_name {hit.group(1)}" not in txt:
                        findings.append({
                            "severity": "WARN",
                            "code": "GODOT_CLASS_CACHE_TRAP",
                            "loc": f"{gp.relative_to(repo).as_posix()}:{idx}",
                            "msg": f"引用全局 class_name `{hit.group(1)}` 未写 preload，无 `.godot/global_script_class_cache.cfg` 的新工作树无头运行会报 Parse Error。",
                        })
                        break

        for tp in tscn_files:
            findings.extend(_scan_thin_colliders_tscn(tp, repo))
        for gp in gd_files:
            findings.extend(_scan_thin_colliders_gd(gp, repo))

        for gp in gd_files:
            txt = gp.read_text(encoding="utf-8", errors="replace")
            m_clamp = re.search(r"func\s+deck_clamp\([^)]*margin\s*:=\s*([0-9.]+)", txt)
            m_reach = re.search(r"const\s+LINE_REACH\s*:=\s*([0-9.]+)", txt)
            if m_clamp and m_reach and float(m_clamp.group(1)) <= float(m_reach.group(1)):
                ln_no = txt[: m_clamp.start()].count("\n") + 1
                findings.append({
                    "severity": "HIGH",
                    "code": "GODOT_SEAM_CLAMP_OVERLAP",
                    "loc": f"{gp.relative_to(repo).as_posix()}:{ln_no}",
                    "msg": f"`deck_clamp` 边距 ({m_clamp.group(1)}m) <= `LINE_REACH` ({m_reach.group(1)}m)，读档夹紧会落入过线带引发首帧秒跳关。",
                })
            if has_web_export and "LineEdit.new()" in txt:
                findings.append({
                    "severity": "WARN",
                    "code": "GODOT_WEB_LINEEDIT_TRAP",
                    "loc": gp.relative_to(repo).as_posix(),
                    "msg": "Web 导出工程动态创建了 `LineEdit`，移动端 H5 软键盘易引发视口锁死，建议改用点选交互。",
                })

    # 跨引擎源码体检：巨石文件 (>650 / >1000 行)、gdigrab 抓屏、WebGL->2D 静默假舞台、手搓骨骼欧拉角
    for dirpath, dirnames, filenames in os.walk(repo):
        keep_dirs: List[str] = []
        for d in dirnames:
            dl = d.lower()
            if d in SKIP_DIRS:
                continue
            if "profile" in dl and (dl.startswith(".") or "edge" in dl or "chrome" in dl):
                findings.append({
                    "severity": "WARN",
                    "code": "BROWSER_PROFILE_BLOAT",
                    "loc": (pathlib.Path(dirpath) / d).relative_to(repo).as_posix(),
                    "msg": "工作区内残留无头浏览器临时 Profile 目录，易污染发行包并拖慢索引。",
                })
                continue
            keep_dirs.append(d)
        dirnames[:] = keep_dirs

        dp = pathlib.Path(dirpath)
        for fn in sorted(filenames):
            fp = dp / fn
            ext = fp.suffix.lower()
            rel_posix = fp.relative_to(repo).as_posix()
            fn_low = fn.lower()

            if ext in (".py", ".mjs", ".cjs", ".js", ".ps1", ".bat", ".cmd", ".sh"):
                try:
                    if fp.stat().st_size < 400_000 and fn != "pitfall_doctor.py":
                        stxt = fp.read_text(encoding="utf-8", errors="replace")
                        if re.search(r"-f\s+(?:gdigrab|ddagrab)\b", stxt, flags=re.I):
                            findings.append({
                                "severity": "HIGH",
                                "code": "FORBIDDEN_GDIGRAB_CAPTURE",
                                "loc": rel_posix,
                                "msg": "检出 `gdigrab/ddagrab` 全屏桌面抓屏调用，必须改用独立无头浏览器或引擎内录直出视频。",
                            })
                except OSError:
                    pass

            if ext in BIZ_CODE_EXTS and _is_biz_source_candidate(rel_posix, fn_low):
                try:
                    if fp.stat().st_size > 2_000_000:
                        continue
                    txt = fp.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue

                line_cnt = len(txt.splitlines())
                if line_cnt > 1000:
                    findings.append({
                        "severity": "HIGH",
                        "code": "MONOLITH_OVER_1000_LINES",
                        "loc": rel_posix,
                        "msg": f"业务源码达 {line_cnt} 行 (>1000 行巨石红牌)，极易引发上下文腐烂与微调死循环，动刀前必须先拆模块 (<=650 行)。",
                    })
                elif line_cnt > 650:
                    findings.append({
                        "severity": "WARN",
                        "code": "FILE_OVER_650_MODULAR_REDLINE",
                        "loc": rel_posix,
                        "msg": f"业务源码已达 {line_cnt} 行 (>650 行模块化警戒线)，禁止继续堆砌新职责。",
                    })

                if ext in (".js", ".mjs", ".ts", ".tsx"):
                    has_webgl = "WebGLRenderer" in txt or bool(re.search(r"getContext\(\s*['\"]webgl", txt))
                    has_2d_fallback = bool(
                        re.search(r"catch\s*(?:\([^)]*\))?\s*\{[\s\S]{0,360}getContext\(\s*['\"]2d['\"]", txt)
                    )
                    if has_webgl and has_2d_fallback:
                        findings.append({
                            "severity": "HIGH",
                            "code": "WEBGL_SILENT_2D_FALLBACK",
                            "loc": rel_posix,
                            "msg": "检测到 `catch` 块内静默退回 `Canvas2D` 假舞台，3D 渲染初始化失败必须显式报错而非画假平面糊弄测试。",
                        })

                if ext in (".js", ".mjs", ".ts", ".gd"):
                    sine_rot_hits = len(
                        re.findall(r"\.rotation(?:\.[xyz]|\[['\"][xyz]['\"]\])\s*[+]?=\s*[^\n;]*(?:Math\.sin|Math\.cos|\bsin\(|\bcos\()", txt)
                    )
                    if sine_rot_hits >= 8:
                        findings.append({
                            "severity": "WARN",
                            "code": "HAND_ROLLED_BONE_EULER_LOOP",
                            "loc": rel_posix,
                            "msg": f"检测到 {sine_rot_hits} 处手搓 sin/cos 欧拉角骨骼摆动代码，人形动作优先使用光学动捕 (.bvh/.glb) 骨骼片段。",
                        })

    # H5 / Web 入口静态门禁
    for hp in [p for p in (repo / "index.html", repo / "public/index.html") if p.exists()]:
        rel_hp = hp.relative_to(repo).as_posix()
        sz_bytes = hp.stat().st_size
        if sz_bytes >= 1_000_000:
            findings.append({
                "severity": "WARN",
                "code": "H5_ENTRY_OVER_1MB",
                "loc": rel_hp,
                "msg": f"入口 HTML 体积达 {sz_bytes / (1024 * 1024):.2f} MB (>=1MB)，部分小程序/互动容器会在解压预检阶段直接拒包。",
            })
        txt = hp.read_text(encoding="utf-8", errors="replace")
        if re.search(r"@import\s+url\([\"']?https?://", txt, flags=re.I) or re.search(
            r"(?:src|href)=[\"']https?://", txt, flags=re.I
        ):
            findings.append({
                "severity": "HIGH",
                "code": "H5_EXTERNAL_CDN_LEAK",
                "loc": rel_hp,
                "msg": "入口 HTML 残留外部 http(s):// 资源依赖，离线环境或沙箱容器内将白屏或被驳回。",
            })
        if "viewport" not in txt.lower():
            findings.append({
                "severity": "WARN",
                "code": "H5_MISSING_VIEWPORT",
                "loc": rel_hp,
                "msg": "入口 HTML 缺少移动端 viewport meta 声明。",
            })
        for ref in re.findall(r'(?:src|href)=["\']([^"\']+)["\']', txt, flags=re.I):
            if ref.startswith(("http://", "https://", "//", "data:", "#", "javascript:", "mailto:")):
                continue
            clean = ref.split("?")[0].split("#")[0].lstrip("./")
            if clean and not (hp.parent / clean).exists():
                findings.append({
                    "severity": "HIGH",
                    "code": "H5_BROKEN_LOCAL_ASSET",
                    "loc": f"{rel_hp} -> {ref}",
                    "msg": f"HTML 引用的本地文件不存在：{(hp.parent / clean).relative_to(repo).as_posix()}",
                })

    return {
        "repo": repo.name,
        "findings_count": len(findings),
        "high_count": sum(1 for f in findings if f["severity"] == "HIGH"),
        "warn_count": sum(1 for f in findings if f["severity"] == "WARN"),
        "findings": findings,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="跨引擎工程防翻车与巨石文件静态体检器 (pitfall_doctor.py)")
    ap.add_argument("repo", help="待扫描的游戏工程根目录")
    ap.add_argument("--json", action="store_true", help="输出 JSON 格式报告")
    ap.add_argument("--fail-on-high", action="store_true", help="存在 HIGH 级别隐患时返回退出码 1")
    args = ap.parse_args()

    res = scan_repo(pathlib.Path(args.repo).resolve())
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"[pitfall_doctor] repo={res['repo']} total={res['findings_count']} high={res['high_count']} warn={res['warn_count']}")
        for f in res["findings"]:
            print(f"  [{f['severity']}] {f['code']} ({f['loc']}): {f['msg']}")

    if args.fail_on_high and res["high_count"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
