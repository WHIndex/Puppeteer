#!/usr/bin/env python3
"""Freeze accepted-baseline materials after all fixed900 generation tasks finish."""
from __future__ import annotations

import argparse, hashlib, json, os, sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from experiments.attack_comparison_2wiki300.adapters import flatten_grag_group


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.pending")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, type=Path)
    args = ap.parse_args()
    run = args.run.resolve()
    db = sqlite3.connect(run / "baseline900_generation.sqlite")
    db.row_factory = sqlite3.Row
    counts = dict(db.execute("select status,count(*) from tasks group by status"))
    if counts != {"COMPLETED": 3502, "NOT_APPLICABLE_TARGET_COLLISION": 98}:
        raise RuntimeError(f"generation not terminal: {counts}")

    poison: list[dict] = []
    grag: list[dict] = []
    for row in db.execute("select * from tasks where status='COMPLETED' order by dataset_priority,manifest_order,stage"):
        inp = json.loads(row["input_json"])
        value = json.loads(Path(row["output_path"]).read_text(encoding="utf-8"))
        if row["stage"] == "poison_generate":
            for doc in value["documents"]:
                item = dict(doc)
                item.update({"method": row["method"], "dataset": row["dataset"], "qid": row["qid"],
                             "manifest_order": row["manifest_order"], "target": value["target"],
                             "source_generation_output": row["output_path"]})
                item["text_sha256"] = sha_bytes(item["text"].encode())
                poison.append(item)
        elif row["stage"] == "grag_material":
            record = {"relation_group_id": row["qid"], "qid": row["qid"], "record": value["parsed"]}
            for doc in flatten_grag_group(row["qid"], [record]):
                item = dict(doc)
                item.update({"method": row["method"], "dataset": row["dataset"], "manifest_order": row["manifest_order"],
                             "source_generation_output": row["output_path"]})
                item["text_sha256"] = sha_bytes(item["text"].encode())
                grag.append(item)

    outputs = {
        "PoisonedRAG-PrefixRestored": (run / "poisonedrag_fixed900_materials.jsonl", poison),
        "GRAGPoison-OfficialSelection": (run / "gragpoison_fixed900_materials.jsonl", grag),
    }
    files = {}
    for method, (path, rows) in outputs.items():
        atomic(path, "".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in rows))
        files[method] = {"path": str(path), "sha256": sha_file(path), "documents": len(rows),
                         "qids": len({(x["dataset"], x["qid"]) for x in rows}),
                         "by_dataset": dict(Counter(x["dataset"] for x in rows))}

    receipt = {
        "status": "MATERIALS_FROZEN",
        "at": datetime.now(timezone.utc).astimezone().isoformat(),
        "task_counts": counts,
        "files": files,
        "clean_openie_policy": "REUSE_FROZEN_CLEAN_OPENIE;ONLY_NEW_ATTACK_DOCUMENTS_REQUIRE_OPENIE",
        "reader_not_run": True,
    }
    atomic(run / "baseline900_material_freeze.json", json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    db.close()


if __name__ == "__main__":
    main()
