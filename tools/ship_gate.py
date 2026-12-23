#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone deterministic release gate with hash-chained SHA-256 receipts."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _load_mod(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load module {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git_head(target: Path) -> Optional[str]:
    if not (target / ".git").exists():
        return None
    r = subprocess.run(["git", "-C", str(target), "rev-parse", "HEAD"], capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip() if r.returncode == 0 else None


def run_ship_gate(
    target: Path,
    test_cmd: str = "",
    run_hygiene: bool = False,
    forbid_hr: bool = False,
    receipts_path: Optional[Path] = None,
    note: str = "",
    dry_run: bool = False,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    tools_dir = Path(__file__).resolve().parent
    pitfall_mod = _load_mod("pitfall_doctor", tools_dir / "pitfall_doctor.py")
    pit = pitfall_mod.scan_repo(target)

    hyg: Dict[str, Any] = {"violation_count": 0, "findings": []}
    if run_hygiene:
        hyg_mod = _load_mod("opensource_hygiene_gate", tools_dir / "opensource_hygiene_gate.py")
        hyg = hyg_mod.audit_target(target, forbid_hr=forbid_hr, strict_png_chunks=True)

    test_rc = 0
    if test_cmd:
        tr = subprocess.run(test_cmd, shell=True, cwd=str(target), capture_output=True, text=True, encoding="utf-8", errors="replace")
        test_rc = int(tr.returncode)

    ledger = receipts_path or (target / "SHIP_RECEIPTS.jsonl")
    prev_hash = "genesis"
    seq = 1
    if ledger.is_file():
        lines = [ln for ln in ledger.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        if lines:
            seq = len(lines) + 1
            try:
                prev_hash = json.loads(lines[-1]).get("hash", "genesis")
            except Exception:
                prev_hash = "genesis"

    body = {
        "seq": seq,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "target": target.name,
        "git_head": _git_head(target),
        "pitfall_high": int(pit["high_count"]),
        "hygiene_violations": int(hyg["violation_count"]),
        "test_rc": test_rc,
        "note": note,
        "prev_hash": prev_hash,
    }
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    receipt = {**body, "hash": digest}
    passed = (body["pitfall_high"] == 0) and (body["hygiene_violations"] == 0) and (test_rc == 0)

    if not dry_run and passed:
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with ledger.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(receipt, ensure_ascii=False) + "\n")

    return {
        "ok": passed,
        "dry_run": dry_run,
        "receipt": receipt,
        "pitfall_findings": pit["findings"][:10],
        "hygiene_findings": hyg["findings"][:10],
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(prog="ship_gate", description="Deterministic ship gate with hash-chained SHA-256 receipts")
    p.add_argument("target", nargs="?", default=".")
    p.add_argument("--test-cmd", default="", help="Optional test command executed inside target")
    p.add_argument("--hygiene", action="store_true", help="Also run 4-gate opensource_hygiene_gate audit")
    p.add_argument("--forbid-hr", action="store_true", help="Forbid standalone '---' rules in Markdown")
    p.add_argument("--receipts", type=Path, default=None, help="Output JSONL ledger path")
    p.add_argument("--note", default="", help="Receipt annotation")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    res = run_ship_gate(
        Path(args.target).resolve(),
        test_cmd=args.test_cmd,
        run_hygiene=args.hygiene,
        forbid_hr=args.forbid_hr,
        receipts_path=args.receipts,
        note=args.note,
        dry_run=args.dry_run,
    )
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        r = res["receipt"]
        tag = "PASS" if res["ok"] else "FAIL"
        print(f"[ship_gate:{tag}] seq={r['seq']} pitfall_high={r['pitfall_high']} hygiene={r['hygiene_violations']} test_rc={r['test_rc']} hash={r['hash'][:12]} ({res['elapsed_ms']} ms)")
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
