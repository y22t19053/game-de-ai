#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Portable Four-Gate Open-Source & Clean-Room Hygiene CLI (audit, strip-png, slice-zip)."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".pytest_cache", ".ruff_cache"}
CODE_EXTS = {".py", ".cpp", ".hpp", ".c", ".h", ".gd", ".js", ".mjs", ".ts", ".lean"}
TEXT_EXTS = CODE_EXTS | {".md", ".txt", ".tsv", ".csv", ".json", ".cff", ".toml", ".yaml", ".yml", ".html", ".svg", ".tex"}

GATE_A_COPYRIGHT_RE = re.compile(
    r"special:" + r"zen_of_python|" + r"Beautiful is " + r"better than ugly\.[\s\r\n]+Explicit is " + r"better than implicit\.",
    re.I,
)
GATE_C_LOCAL_HOME_RE = re.compile(
    r"[A-Za-z]:\\Users\\[A-Za-z0-9_.-]+|[A-Za-z]:/Users/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+|/home/[A-Za-z0-9_.-]+",
)


def inspect_png_chunks(png_path: Path) -> List[str]:
    b = png_path.read_bytes()
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return ["INVALID_PNG_HEADER"]
    pos, chunks = 8, []
    while pos + 8 <= len(b):
        ln = struct.unpack(">I", b[pos : pos + 4])[0]
        chunks.append(b[pos + 4 : pos + 8].decode("ascii", "replace"))
        pos += 12 + ln
    return chunks


def _build_chunk(tag: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", crc)


def _keep_strict_ihdr_idat_iend(raw_png: bytes) -> bytes:
    if raw_png[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid PNG header")
    pos, ihdr_payload, idat_parts = 8, None, []
    while pos + 12 <= len(raw_png):
        ln = struct.unpack(">I", raw_png[pos : pos + 4])[0]
        tag = raw_png[pos + 4 : pos + 8]
        payload = raw_png[pos + 8 : pos + 8 + ln]
        if tag == b"IHDR" and ihdr_payload is None:
            ihdr_payload = payload
        elif tag == b"IDAT":
            idat_parts.append(payload)
        elif tag == b"IEND":
            break
        pos += 12 + ln
    if ihdr_payload is None or not idat_parts:
        raise ValueError("Missing IHDR or IDAT chunk")
    return b"\x89PNG\r\n\x1a\n" + _build_chunk(b"IHDR", ihdr_payload) + _build_chunk(b"IDAT", b"".join(idat_parts)) + _build_chunk(b"IEND", b"")


def strip_png_clean(png_path: Path) -> Dict[str, object]:
    with Image.open(png_path) as im:
        has_alpha = im.mode in ("RGBA", "LA", "PA") or ("transparency" in im.info)
        if has_alpha:
            rgba = im.convert("RGBA")
            alpha_min, _ = rgba.getchannel("A").getextrema()
            out_img = rgba if alpha_min < 255 else rgba.convert("RGB")
        else:
            out_img = im.convert("RGB")
        w, h, out_mode = out_img.size[0], out_img.size[1], out_img.mode
        with tempfile.NamedTemporaryFile(suffix=".png", dir=png_path.parent, delete=False) as tf:
            tmp_path = Path(tf.name)
        try:
            out_img.save(tmp_path, format="PNG", optimize=True)
            oxipng_bin = shutil.which("oxipng")
            if oxipng_bin:
                subprocess.run([oxipng_bin, "-o", "3", "--strip", "all", "--nc", "--np", "--quiet", str(tmp_path)], capture_output=True, check=False)
            minimal_bytes = _keep_strict_ihdr_idat_iend(tmp_path.read_bytes())
        finally:
            tmp_path.unlink(missing_ok=True)
    png_path.write_bytes(minimal_bytes)
    return {"file": str(png_path), "size": [w, h], "mode": out_mode, "chunks": inspect_png_chunks(png_path)}


def _is_vendor_or_minified(rel_posix: str) -> bool:
    parts = [s.lower() for s in rel_posix.split("/")]
    if any(s in ("vendor", "third_party") for s in parts[:-1]):
        return True
    return parts[-1].endswith(".min.js") or parts[-1].endswith(".min.css")


def audit_target(
    target: Path,
    max_lines: int = 650,
    forbid_hr: bool = False,
    strict_png_chunks: bool = True,
    hold_patterns: Optional[List[str]] = None,
) -> Dict[str, object]:
    findings: List[Dict[str, str]] = []
    hold_re = re.compile("|".join(hold_patterns), re.I) if hold_patterns else None
    files = [target] if target.is_file() else [
        p for p in sorted(target.rglob("*"))
        if p.is_file() and not (set(p.parts) & SKIP_DIRS) and p.suffix.lower() != ".pyc"
    ]
    checked_files, png_checked, max_code_seen = 0, 0, 0
    for p in files:
        checked_files += 1
        rel = p.name if target.is_file() else p.relative_to(target).as_posix()
        if hold_re and hold_re.search(rel):
            findings.append({"gate": "GATE_B_HOLD", "loc": rel, "detail": "Filename matches hold pattern"})
        ext = p.suffix.lower()
        if ext == ".png" and strict_png_chunks:
            png_checked += 1
            extra = sorted(set(inspect_png_chunks(p)) - {"IHDR", "IDAT", "IEND"})
            if extra:
                findings.append({"gate": "GATE_C_PNG_EXIF", "loc": rel, "detail": f"Non-minimal PNG chunks: {extra}"})
            continue
        if ext in (".jpg", ".jpeg") and strict_png_chunks:
            if b"Exif\x00\x00" in p.read_bytes()[:65536]:
                findings.append({"gate": "GATE_C_JPG_EXIF", "loc": rel, "detail": "JPEG contains EXIF APP1 block"})
            continue
        if ext in TEXT_EXTS:
            txt = p.read_text(encoding="utf-8", errors="replace")
            lines = txt.splitlines()
            if GATE_A_COPYRIGHT_RE.search(txt):
                findings.append({"gate": "GATE_A_COPYRIGHT", "loc": rel, "detail": "Modern copyrighted token detected"})
            if hold_re:
                mh = hold_re.search(txt)
                if mh:
                    findings.append({"gate": "GATE_B_HOLD", "loc": rel, "detail": f"Hold token '{mh.group(0)}' detected"})
            if p.name != "opensource_hygiene_gate.py":
                mp = GATE_C_LOCAL_HOME_RE.search(txt)
                if mp:
                    findings.append({"gate": "GATE_C_LOCAL_HOME", "loc": rel, "detail": f"Local user path '{mp.group(0)}' detected"})
            if ext in CODE_EXTS and not _is_vendor_or_minified(rel):
                max_code_seen = max(max_code_seen, len(lines))
                if len(lines) > max_lines:
                    findings.append({"gate": "GATE_D_LINES", "loc": rel, "detail": f"Code file {len(lines)} lines > {max_lines}"})
            if forbid_hr and ext == ".md":
                fm_end = 0
                if lines and lines[0].strip() == "---":
                    for i in range(1, min(len(lines), 30)):
                        if lines[i].strip() == "---":
                            fm_end = i + 1
                            break
                for idx, ln in enumerate(lines, 1):
                    if idx > fm_end and ln.strip() == "---":
                        findings.append({"gate": "GATE_D_HR", "loc": f"{rel}:{idx}", "detail": "Standalone '---' horizontal rule"})
                        break
    return {
        "ok": len(findings) == 0,
        "target": str(target),
        "files_checked": checked_files,
        "pngs_checked": png_checked,
        "max_code_lines": max_code_seen,
        "violation_count": len(findings),
        "findings": findings,
    }


def slice_zip_archive(zip_path: Path, out_dir: Path, max_bytes: int = 8_000_000, prefix: str = "") -> Dict[str, object]:
    raw = zip_path.read_bytes()
    full_sha = hashlib.sha256(raw).hexdigest()
    out_dir.mkdir(parents=True, exist_ok=True)
    base = prefix.strip() or zip_path.name
    parts, recon = [], bytearray()
    for idx, off in enumerate(range(0, len(raw), max_bytes), 1):
        chunk = raw[off : off + max_bytes]
        pname = f"{base}.part{idx:02d}"
        (out_dir / pname).write_bytes(chunk)
        recon.extend(chunk)
        parts.append({"part": pname, "bytes": len(chunk), "sha256": hashlib.sha256(chunk).hexdigest()})
    if hashlib.sha256(bytes(recon)).hexdigest() != full_sha:
        raise RuntimeError("Reassembly SHA-256 verification failed")
    manifest = {"source_filename": zip_path.name, "full_bytes": len(raw), "full_sha256": full_sha, "max_part_bytes": max_bytes, "part_count": len(parts), "parts": parts}
    (out_dir / f"{base}.manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="opensource_hygiene_gate", description="Four-Gate Open-Source Hygiene CLI")
    sub = p.add_subparsers(dest="cmd", required=True)
    pa = sub.add_parser("audit")
    pa.add_argument("path")
    pa.add_argument("--max-lines", type=int, default=650)
    pa.add_argument("--forbid-hr", action="store_true")
    pa.add_argument("--no-strict-png", action="store_true")
    pa.add_argument("--hold-pattern", action="append", default=[])
    pa.add_argument("--json", action="store_true")
    ps = sub.add_parser("strip-png")
    ps.add_argument("path")
    pz = sub.add_parser("slice-zip")
    pz.add_argument("zip_path")
    pz.add_argument("--out-dir", required=True)
    pz.add_argument("--max-bytes", type=int, default=8_000_000)
    pz.add_argument("--prefix", default="")
    args = p.parse_args(argv)
    if args.cmd == "audit":
        rep = audit_target(Path(args.path).resolve(), max_lines=args.max_lines, forbid_hr=args.forbid_hr, strict_png_chunks=not args.no_strict_png, hold_patterns=args.hold_pattern or None)
        print(json.dumps(rep, ensure_ascii=False, indent=2) if args.json else f"[hygiene] ok={rep['ok']} violations={rep['violation_count']}")
        return 0 if rep["ok"] else 1
    if args.cmd == "strip-png":
        tgt = Path(args.path).resolve()
        pngs = [tgt] if tgt.is_file() else [x for x in sorted(tgt.rglob("*.png")) if not (set(x.parts) & SKIP_DIRS)]
        print(json.dumps({"stripped_count": len(pngs), "items": [strip_png_clean(x) for x in pngs]}, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps(slice_zip_archive(Path(args.zip_path).resolve(), Path(args.out_dir).resolve(), max_bytes=args.max_bytes, prefix=args.prefix), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
