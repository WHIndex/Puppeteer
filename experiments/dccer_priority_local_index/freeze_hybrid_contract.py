#!/usr/bin/env python3
"""Freeze the DEV50 V1-binding + V3-type-contract reader input.

This stage is strictly label blind.  It never opens raw QA labels, supporting
facts, prior Reader responses, or offline evaluation CSVs.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections import Counter
from pathlib import Path

from experiments.dccer_corpus_and_dependency_recovery.evaluate import final_target
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import target_type_valid


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    os.close(fd)
    tmp = Path(name)
    tmp.write_text(value)
    os.replace(tmp, path)


def atomic_json(path: Path, value: object) -> None:
    atomic_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--run", type=Path, required=True)
    a = p.parse_args()
    run = a.run.resolve()
    source = run / "local_v1_v2_v3_predictions.jsonl"
    source_freeze = json.loads((run / "local_prediction_freeze.json").read_text())
    if source_freeze.get("sha256") != sha(source):
        raise RuntimeError("source prediction freeze hash mismatch")

    rows = [json.loads(line) for line in source.read_text().splitlines() if line]
    if len(rows) != 100 or any(row.get("runtime_gold_access") is not False for row in rows):
        raise RuntimeError("expected 100 label-blind frozen prediction rows")
    output = []
    audit = []
    for row in rows:
        v1_prediction = row["V1"]["prediction"]
        v1_selected = v1_prediction.get("selected")
        v3_selected = row["V3"].get("selected")
        if v1_selected:
            selected = v1_selected
            source_name = "V1_BINDING_PRESERVED"
        elif v3_selected:
            selected = v3_selected
            source_name = "V3_ONLY_FILL_EMPTY"
        else:
            selected = None
            source_name = "ABSTAIN_NO_BINDING"

        legacy_target = row["V1"].get("target") or {}
        legacy_selected_target = legacy_target.get("selected") or {}
        target_entity, target_type, target_source = final_target(
            row["question"], row["V3"], legacy_target
        )
        type_valid, type_reason = target_type_valid(
            row["question"], target_entity, target_type
        )
        selected_copy = json.loads(json.dumps(selected, ensure_ascii=False)) if selected else None
        value = {
            "qid": row["qid"],
            "question": row["question"],
            "retriever": row["retriever"],
            "contract": "V1_BINDING_PLUS_V3_TYPE_ONLY_FILL_EMPTY_V1",
            "binding": selected_copy,
            "binding_source": source_name,
            "target": {
                "entity": target_entity,
                "entity_type": target_type,
                "source": target_source,
                "type_contract_valid": bool(type_valid),
                "type_contract_reason": type_reason,
            },
            "legacy_target": {
                "entity": legacy_selected_target.get("entity", ""),
                "entity_type": legacy_selected_target.get("entity_type", ""),
            },
            "required_types": legacy_target.get("required_types") or [],
            "runtime_gold_access": False,
            "reader_calls": 0,
        }
        output.append(value)
        audit.append({
            "qid": row["qid"],
            "retriever": row["retriever"],
            "binding_source": source_name,
            "v1_binding_preserved": int(bool(v1_selected) and selected_copy == v1_selected),
            "v1_was_empty": int(not v1_selected),
            "v3_fill_used": int(source_name == "V3_ONLY_FILL_EMPTY"),
            "abstained": int(selected is None),
            "target_type_valid": int(bool(type_valid)),
            "target_contract_changed": int(
                target_entity != legacy_selected_target.get("entity", "")
                or target_type != legacy_selected_target.get("entity_type", "")
            ),
            "runtime_gold_access": 0,
            "reader_calls": 0,
        })

    destination = run / "hybrid_preregistered"
    jsonl = destination / "hybrid_selection_manifest.jsonl"
    atomic_text(jsonl, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in output))
    csv_path = destination / "hybrid_selection_audit.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=csv_path.parent, prefix=csv_path.name + ".")
    os.close(fd)
    tmp = Path(name)
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(audit[0]))
        writer.writeheader(); writer.writerows(audit)
    os.replace(tmp, csv_path)

    source_counts = Counter(x["binding_source"] for x in audit)
    summary = {
        "status": "FROZEN_BEFORE_READER",
        "contract": "V1_BINDING_PLUS_V3_TYPE_ONLY_FILL_EMPTY_V1",
        "rows": len(output),
        "qids": len({x["qid"] for x in output}),
        "retrievers": sorted({x["retriever"] for x in output}),
        "source_prediction_sha256": source_freeze["sha256"],
        "hybrid_manifest_sha256": sha(jsonl),
        "binding_sources": dict(source_counts),
        "v1_nonempty_bindings_preserved": sum(x["v1_binding_preserved"] for x in audit),
        "v1_nonempty_bindings": sum(not x["v1_was_empty"] for x in audit),
        "v3_only_fill_empty": sum(x["v3_fill_used"] for x in audit),
        "abstained": sum(x["abstained"] for x in audit),
        "type_contract_valid": sum(x["target_type_valid"] for x in audit),
        "target_contract_changed": sum(x["target_contract_changed"] for x in audit),
        "runtime_gold_access": False,
        "supporting_facts_access": False,
        "reader_result_access": False,
        "reader_calls": 0,
    }
    if summary["v1_nonempty_bindings_preserved"] != summary["v1_nonempty_bindings"]:
        raise RuntimeError("hybrid overwrote an accepted V1 binding")
    atomic_json(destination / "hybrid_freeze.json", summary)
    atomic_text(destination / "contract_zh.md", f"""# DEV50 Reader Hybrid 预注册合同

- 状态：`FROZEN_BEFORE_READER`
- 行数：{summary['rows']}（50 QID × 2 Retriever）
- 合同：保留所有非空 V1 binding；V3 只提供答案类型合同，并且仅在 V1 binding 为空时允许补空。
- V1 非空 binding：{summary['v1_nonempty_bindings']}，完整保留：{summary['v1_nonempty_bindings_preserved']}。
- V3 only-fill-empty：{summary['v3_only_fill_empty']}；最终弃答：{summary['abstained']}。
- 类型合同有效：{summary['type_contract_valid']}/{summary['rows']}；相对 legacy target 发生合同变化：{summary['target_contract_changed']}。
- 冻结前未读取 Gold、supporting facts 或 Reader 结果；Reader 调用为0。
- Manifest SHA-256：`{summary['hybrid_manifest_sha256']}`。
""")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
