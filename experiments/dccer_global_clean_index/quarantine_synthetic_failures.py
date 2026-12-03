#!/usr/bin/env python3
"""Atomically quarantine synthetic failure receipts and restore real terminals."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    out = a.out.resolve()
    live = out / "openie/failures"
    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S%z")
    archive = out / "openie" / f"failures_synthetic_quarantine_{stamp}"
    if archive.exists():
        raise FileExistsError(archive)
    before = sum(1 for _ in live.glob("*.json"))
    os.replace(live, archive)
    live.mkdir(parents=True)

    db = sqlite3.connect(out / "api_requests.sqlite")
    terminal = {
        qid: status for qid, status in db.execute(
            "SELECT qid,status FROM tasks WHERE status IN ('UNKNOWN','FAILED_PERMANENT')"
        )
    }
    db.close()
    restored = []
    missing = []
    for qid, status in sorted(terminal.items()):
        src = archive / f"{qid}.json"
        dst = live / src.name
        if src.exists():
            shutil.copy2(src, dst)
            restored.append({"qid": qid, "ledger_status": status, "source": str(src)})
        else:
            missing.append({"qid": qid, "ledger_status": status})
    receipt = {
        "status": "COMPLETED",
        "archived_directory": str(archive),
        "archived_receipts": before,
        "terminal_ledger_qids": len(terminal),
        "restored_terminal_receipts": len(restored),
        "missing_terminal_receipts": missing,
        "restored": restored,
        "at": datetime.now().astimezone().isoformat(),
    }
    atomic_json(out / "openie/synthetic_failure_quarantine_receipt.json", receipt)
    print(json.dumps({k: receipt[k] for k in (
        "status", "archived_directory", "archived_receipts",
        "terminal_ledger_qids", "restored_terminal_receipts",
        "missing_terminal_receipts")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
