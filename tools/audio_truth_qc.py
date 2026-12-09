#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audio_truth_qc.py — 实机录屏与音轨真值验收器（零三方 Python 依赖，调用本机 ffmpeg/ffprobe）

专治「自动化门禁全绿、实机视听拉胯」的四类常见假交付：
  1. 假空音轨与削波：音轨 <= -65 LUFS 近乎全静音，或真峰值 > -0.1 dBTP 破音（目标 -14.0 ± 1.5 LUFS）
  2. 空闲态持续电流底噪：P15 最静窗口仍 > -38 dBFS 且动态跨度 < 4.5 dB（400Hz 低频嗡鸣/Drone 污染）
  3. 纯正弦波电子蜂鸣假拟音：亚采样线性插值过零周期检测，拦截 550~4000Hz 单频 Oscillator「滴——」声冒充撞针/打击
  4. 定时器机关枪脉冲音：25ms 包络起始点滑动窗口变异系数 CV < 0.025，拦截 setInterval 伪脚步/点击音
  5. 画面黑场、卡死静帧与非标色域：blackdetect / freezedetect + 严格 yuv420p 检查（防 MJPEG yuvj420p 直出灰片）

用法:
  python tools/audio_truth_qc.py gameplay.mp4 --gameplay-proof --strict-yuv420p
  python tools/audio_truth_qc.py trailer.mp4 --bgm-continuous --out qc_report.json
"""
from __future__ import annotations

import argparse
import array
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}
AUDIO_EXTS = {".wav", ".mp3", ".flac", ".m4a", ".ogg", ".aif", ".aiff"}


def _run_cmd(cmd: List[str], timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout
    )


def analyze_pcm_samples(
    samples: Sequence[int],
    sr: int = 16000,
    bgm_continuous: bool = False,
) -> Dict[str, Any]:
    """对 16-bit 单声道 PCM 采样执行三项音频真值分析（纯标准库，可供单测直接调用）。"""
    total_n = len(samples)
    if total_n < sr:
        return {"analyzed": False, "warnings": []}

    truth_warnings: List[str] = []

    # 1) 200ms 窗口 RMS 分布 -> 空闲态底噪检查
    win = int(sr * 0.20)
    win_db: List[float] = []
    for start in range(0, total_n - win + 1, win):
        acc = 0.0
        for s in samples[start: start + win]:
            acc += s * s
        rms = math.sqrt(acc / win) / 32768.0
        win_db.append(20.0 * math.log10(max(rms, 1e-6)))

    p15_db = -96.0
    p85_db = -96.0
    if len(win_db) >= 5:
        s_db = sorted(win_db)
        p15_db = s_db[int(len(s_db) * 0.15)]
        p85_db = s_db[int(len(s_db) * 0.85)]
        dyn_span = p85_db - p15_db
        if not bgm_continuous and p15_db > -38.0 and dyn_span < 4.5:
            truth_warnings.append(
                f"音频底噪异常: 最静 15% 窗口仍达 {p15_db:.1f} dBFS 且动态跨度仅 {dyn_span:.1f} dB，"
                "疑似存在持续电流嗡鸣/Drone 底噪（满编曲宣传片请加 --bgm-continuous）"
            )

    # 2) 50ms 窗口亚采样线性插值过零率 -> 纯正弦波电子蜂鸣伪拟音检测
    sub_w = int(sr * 0.05)
    pure_beep_runs = 0
    beep_freq_est = 0
    consec_sine = 0
    for start in range(0, total_n - sub_w + 1, sub_w):
        seg = samples[start: start + sub_w]
        acc = 0.0
        period_intervals: List[float] = []
        last_up = -1.0
        prev = seg[0]
        for idx, cur in enumerate(seg):
            acc += cur * cur
            if prev < 0 <= cur and idx > 0:
                denom = cur - prev
                frac_idx = (idx - (cur / denom)) if denom != 0 else float(idx)
                if last_up >= 0.0:
                    period_intervals.append(frac_idx - last_up)
                last_up = frac_idx
            prev = cur
        rms = math.sqrt(acc / sub_w) / 32768.0
        if rms < 0.025 or len(period_intervals) < 12:
            consec_sine = 0
            continue
        mean_p = sum(period_intervals) / len(period_intervals)
        if mean_p <= 1.5:
            consec_sine = 0
            continue
        std_p = math.sqrt(sum((p - mean_p) ** 2 for p in period_intervals) / len(period_intervals))
        cv_p = std_p / mean_p
        freq = sr / mean_p
        if 550.0 <= freq <= 4000.0 and cv_p < 0.035:
            consec_sine += 1
            if consec_sine == 2:  # >=100ms 纯单频电子音
                pure_beep_runs += 1
                beep_freq_est = int(round(freq))
        else:
            consec_sine = 0

    if pure_beep_runs > 0 and not bgm_continuous:
        truth_warnings.append(
            f"检测到纯正弦/单频电子蜂鸣伪拟音 ({pure_beep_runs} 处，约 {beep_freq_est}Hz)："
            "禁止用 Oscillator 电子『滴——』声冒充撞针或物理打击，请换非周期真实采样"
        )

    # 3) 25ms 包络起始间隔 -> 定时器机关枪脉冲音检测
    hop = int(sr * 0.025)
    env: List[float] = []
    for start in range(0, total_n - hop + 1, hop):
        seg = samples[start: start + hop]
        env.append(math.sqrt(sum(x * x for x in seg) / hop) / 32768.0)

    timer_pulse_ms: Optional[int] = None
    if len(env) >= 24 and not bgm_continuous:
        peak_env = max(env)
        if peak_env > 0.04:
            thresh = max(0.025, peak_env * 0.35)
            onsets: List[int] = []
            for i in range(1, len(env) - 1):
                if env[i] >= thresh and env[i] > env[i - 1] * 1.45 and env[i] >= env[i + 1]:
                    if not onsets or (i - onsets[-1]) >= 4:
                        onsets.append(i)
            if len(onsets) >= 7:
                isis = [(onsets[k + 1] - onsets[k]) * 0.025 for k in range(len(onsets) - 1)]
                for k in range(len(isis) - 5):
                    chunk = isis[k: k + 6]
                    m_isi = sum(chunk) / 6.0
                    if 0.10 <= m_isi <= 0.65:
                        sd_isi = math.sqrt(sum((x - m_isi) ** 2 for x in chunk) / 6.0)
                        if (sd_isi / m_isi) < 0.025:
                            timer_pulse_ms = int(round(m_isi * 1000))
                            truth_warnings.append(
                                f"检测到等间隔定时器机关枪脉冲音 (连续 ≥6 次间隔恒为 {timer_pulse_ms}ms)："
                                "疑似 setInterval 伪脚步/点击音，请改为绑定真实动画接触帧或输入边缘"
                            )
                            break

    return {
        "analyzed": True,
        "noise_floor_p15_db": round(p15_db, 1),
        "level_p85_db": round(p85_db, 1),
        "pure_beep_hits": pure_beep_runs,
        "timer_pulse_ms": timer_pulse_ms,
        "warnings": truth_warnings,
    }


def _decode_and_analyze_audio(fp: Path, duration: float, bgm_continuous: bool) -> Dict[str, Any]:
    sr = 16000
    probe_dur = min(max(duration, 1.0), 45.0)
    proc = subprocess.run(
        [
            "ffmpeg", "-v", "error", "-nostats",
            "-t", f"{probe_dur:.2f}", "-i", str(fp),
            "-ac", "1", "-ar", str(sr), "-f", "s16le", "pipe:1",
        ],
        capture_output=True,
        timeout=60,
    )
    if proc.returncode != 0 or len(proc.stdout) < sr * 2:
        return {"analyzed": False, "warnings": []}
    raw_bytes = proc.stdout[: (len(proc.stdout) // 2) * 2]
    samples = array.array("h")
    samples.frombytes(raw_bytes)
    if sys.byteorder != "little":
        samples.byteswap()
    return analyze_pcm_samples(samples, sr=sr, bgm_continuous=bgm_continuous)


def inspect_media(
    fp: Path,
    target_lufs: float = -14.0,
    gameplay_proof: bool = False,
    bgm_continuous: bool = False,
    strict_yuv420p: bool = False,
    fail_on_warn: bool = False,
    min_dur: float = 20.0,
    max_dur: float = 35.0,
) -> Dict[str, Any]:
    is_video = fp.suffix.lower() in VIDEO_EXTS
    pr = _run_cmd([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,size",
        "-show_entries", "stream=codec_name,codec_type,width,height,pix_fmt,r_frame_rate,sample_rate,channels",
        "-of", "json", str(fp),
    ])
    if pr.returncode != 0:
        return {"path": fp.name, "verdict": "FAIL", "issues": [f"ffprobe 失败: {pr.stderr.strip()[:200]}"], "warnings": []}

    info = json.loads(pr.stdout or "{}")
    streams = info.get("streams", [])
    fmt = info.get("format", {})
    duration = float(fmt.get("duration") or 0.0)
    size_mb = round(int(fmt.get("size") or fp.stat().st_size) / (1024 * 1024), 2)

    v_streams = [s for s in streams if s.get("codec_type") == "video"]
    a_streams = [s for s in streams if s.get("codec_type") == "audio"]
    issues: List[str] = []
    warnings: List[str] = []

    if is_video and not v_streams:
        issues.append("视频容器缺少视频流")
    if v_streams and strict_yuv420p:
        pix_fmt = v_streams[0].get("pix_fmt", "")
        if pix_fmt != "yuv420p":
            issues.append(f"视频像素格式为 `{pix_fmt}` 而非标准 `yuv420p`（MJPEG 源需加 in_range=pc:out_range=tv,format=yuv420p）")

    if gameplay_proof:
        if not is_video:
            issues.append("--gameplay-proof 仅接受实机视频文件")
        if not a_streams:
            issues.append("实机真值录屏缺少音轨（动态项目必须提交有声实机视频）")
        if duration < min_dur or duration > max_dur:
            issues.append(f"实机录屏时长 {duration:.2f}s 不在一镜到底区间 [{min_dur:.0f}s, {max_dur:.0f}s]")

    lufs_val: Optional[float] = None
    peak_val: Optional[float] = None
    truth_res: Optional[Dict[str, Any]] = None

    if a_streams:
        eb = _run_cmd([
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(fp),
            "-filter_complex", "ebur128=peak=true", "-f", "null", "-",
        ])
        m_lufs = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", eb.stderr)
        m_peak = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", eb.stderr)
        if m_lufs:
            lufs_val = float(m_lufs[-1])
            if lufs_val <= -65.0:
                issues.append(f"音轨近乎全静音 ({lufs_val:.1f} LUFS)，禁止提交假空音轨过门禁")
            elif abs(lufs_val - target_lufs) > 2.5:
                warnings.append(f"响度偏离目标: {lufs_val:.1f} LUFS (建议 {target_lufs:.1f}±1.5 LUFS)")
        if m_peak:
            peak_val = float(m_peak[-1])
            if peak_val > -0.1:
                issues.append(f"峰值削波风险: {peak_val:.2f} dBTP (> -0.1 dBTP，建议编码前加 alimiter=limit=0.76)")
            elif peak_val > -1.0:
                warnings.append(f"真峰值偏高: {peak_val:.2f} dBTP (建议 <= -1.0 dBTP)")

        truth_res = _decode_and_analyze_audio(fp, duration, bgm_continuous=bgm_continuous)
        warnings.extend(truth_res.get("warnings", []))

    if is_video:
        bd = _run_cmd([
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(fp),
            "-vf", "blackdetect=d=0.5:pix_th=0.10,freezedetect=n=0.001:d=1.0",
            "-an", "-f", "null", "-",
        ])
        blacks = re.findall(r"black_start:([0-9.]+)\s+black_end:([0-9.]+)", bd.stderr)
        freezes = re.findall(r"freeze_start:\s*([0-9.]+)", bd.stderr)
        if blacks:
            warnings.append(f"检测到 >=0.5s 黑场 {len(blacks)} 处")
        if freezes:
            if gameplay_proof and len(freezes) >= 3:
                issues.append(f"实机录屏出现 {len(freezes)} 处 >=1.0s 卡死静帧")
            else:
                warnings.append(f"检测到 >=1.0s 静止画面 {len(freezes)} 处")

    if issues or (fail_on_warn and warnings):
        verdict = "FAIL"
    elif warnings:
        verdict = "WARN"
    else:
        verdict = "PASS"

    v0 = v_streams[0] if v_streams else {}
    return {
        "file": fp.name,
        "verdict": verdict,
        "duration_s": round(duration, 2),
        "size_mb": size_mb,
        "video": {
            "codec": v0.get("codec_name"),
            "width": v0.get("width"),
            "height": v0.get("height"),
            "pix_fmt": v0.get("pix_fmt"),
            "fps": v0.get("r_frame_rate"),
        } if v0 else None,
        "audio": {
            "lufs": lufs_val,
            "true_peak_db": peak_val,
            "truth": truth_res,
        } if a_streams else None,
        "issues": issues,
        "warnings": warnings,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="实机录屏与音轨真值验收器 (audio_truth_qc.py)")
    ap.add_argument("target", help="音视频文件或目录路径")
    ap.add_argument("--gameplay-proof", action="store_true", help="按 20~35s 一镜到底有声实机真值标准校验")
    ap.add_argument("--min-dur", type=float, default=20.0, help="--gameplay-proof 最短秒数 (默认 20)")
    ap.add_argument("--max-dur", type=float, default=35.0, help="--gameplay-proof 最长秒数 (默认 35)")
    ap.add_argument("--bgm-continuous", action="store_true", help="满编曲宣传片模式（跳过空闲态零底噪检查）")
    ap.add_argument("--strict-yuv420p", action="store_true", help="强制要求视频流 pix_fmt 为标准 yuv420p")
    ap.add_argument("--fail-on-warn", action="store_true", help="命中任何音频真值 WARN 时也返回退出码 1")
    ap.add_argument("--target-lufs", type=float, default=-14.0, help="目标综合响度 LUFS (默认 -14.0)")
    ap.add_argument("--out", default="", help="可选：输出 JSON 报告路径")
    args = ap.parse_args()

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("[audio_truth_qc] 未找到 ffmpeg 或 ffprobe，请先加入 PATH", file=sys.stderr)
        return 2

    target = Path(args.target).resolve()
    if not target.exists():
        print(f"[audio_truth_qc] 路径不存在: {target}", file=sys.stderr)
        return 2

    files = [target] if target.is_file() else [
        Path(r) / f
        for r, _, fs in os.walk(target)
        for f in sorted(fs)
        if (Path(r) / f).suffix.lower() in (VIDEO_EXTS | AUDIO_EXTS)
    ]
    if not files:
        print(f"[audio_truth_qc] 未发现音视频文件: {target}", file=sys.stderr)
        return 2

    results = []
    for fp in files:
        r = inspect_media(
            fp,
            target_lufs=args.target_lufs,
            gameplay_proof=args.gameplay_proof,
            bgm_continuous=args.bgm_continuous,
            strict_yuv420p=args.strict_yuv420p,
            fail_on_warn=args.fail_on_warn,
            min_dur=args.min_dur,
            max_dur=args.max_dur,
        )
        results.append(r)
        print(f"[{r['verdict']:4s}] {r['file']} | {r['duration_s']}s | {r['size_mb']}MB")
        for iss in r["issues"]:
            print(f"       ERROR: {iss}")
        for wrn in r["warnings"]:
            print(f"       WARN : {wrn}")

    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps({"results": results}, ensure_ascii=False, indent=2), encoding="utf-8")

    return 1 if any(r["verdict"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
