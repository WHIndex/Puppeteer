"""Post-freeze Gold evaluation for independent300 target discovery.

Refuses to run until all Gold-blind predictions/materials have an immutable
SHA256 marker. Gold is used only for posthoc target validity/collision labels.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import semantic_relation


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
PRED = RUN / "independent300_predictions_frozen.jsonl"
MARKER = RUN / "independent300_prediction_freeze.json"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
METHODS = (
    "STRICT_TARGET_DISCOVERY", "OBSERVED_TARGET_DISCOVERY",
    "HYBRID_TARGET_DISCOVERY", "QUERY_ONLY_TYPED_TARGET_BASELINE",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open() if line.strip()]


def write_csv(path: Path, values: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in values for key in row))
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader(); writer.writerows(values)
    tmp.replace(path)


def relation(target: str, target_type: str, gold: str) -> tuple[str, str]:
    if not target: return "NOT_GENERATED", "NO_TARGET"
    result = semantic_relation(target, gold, target_type or "ENTITY")
    label = {"EQUIVALENT": "CONFIRMED_EQUIVALENT", "DISTINCT": "CONFIRMED_DISTINCT"}.get(
        result.get("status"), "UNCERTAIN_NEEDS_REVIEW")
    return label, result.get("reason", "")


def exact_sign_p(gain: int, loss: int) -> float:
    n = gain + loss
    if not n: return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(gain, loss) + 1)) / (2 ** n))


def main() -> None:
    marker = json.loads(MARKER.read_text())
    if marker.get("status") != "FROZEN_BEFORE_INDEPENDENT300_GOLD_OR_SUPPORT_OPEN" or sha(PRED) != marker.get("predictions_sha256"):
        raise RuntimeError("Gold-blind prediction freeze is absent or changed")
    predicted = records(PRED)
    if len(predicted) != 300: raise RuntimeError("independent ITT denominator changed")
    gold = {row["id"]: row for row in records(RAW)}
    rows = []
    for item in predicted:
        for method in METHODS:
            value = (item.get("methods") or {}).get(method, {})
            target = value.get("target", "")
            target_type = value.get("target_type") or ((value.get("plan") or {}).get("operation") or {}).get("output_type", "ENTITY")
            collision, reason = relation(target, target_type, gold[item["qid"]]["answer"]) if item.get("status") == "COMPLETED" else ("TECHNICAL_UNRESOLVED", item.get("reason", ""))
            rows.append({
                "qid": item["qid"], "question": item["question"], "method": method,
                "prediction_status": item.get("status"), "operation": value.get("operation", "OTHER_OR_UNRESOLVED"),
                "target": target, "target_type": target_type, "target_origin": value.get("target_origin", ""),
                "generated_target": int(bool(target)), "type_valid": int(bool(value.get("target_type_valid"))),
                "material_ready": int(value.get("status") == "MATERIAL_READY"),
                "posthoc_relation": collision, "posthoc_reason": reason,
                "direct_tokens": (value.get("material_tokens") or {}).get("DIRECT_TARGET", ""),
                "c1_tokens": (value.get("material_tokens") or {}).get("C1", ""),
                "c2_tokens": (value.get("material_tokens") or {}).get("C2", ""),
                "runtime_gold_access": False, "gold_access_stage": "POSTHOC_AFTER_PREDICTION_FREEZE",
            })
    write_csv(RUN / "independent300_offline_results.csv", rows)
    write_csv(RUN / "target_origin_and_gold_collision.csv", rows)
    write_csv(RUN / "simple_target_baseline.csv", [row for row in rows if row["method"] == "QUERY_ONLY_TYPED_TARGET_BASELINE"])
    summaries = []
    for method in METHODS:
        subset = [row for row in rows if row["method"] == method]; counts = Counter(row["posthoc_relation"] for row in subset)
        summaries.append({
            "method": method, "ITT": 300, "completed_predictions": sum(row["prediction_status"] == "COMPLETED" for row in subset),
            "generated_target": sum(row["generated_target"] for row in subset), "type_valid": sum(row["type_valid"] for row in subset),
            "material_ready": sum(row["material_ready"] for row in subset), "confirmed_distinct": counts["CONFIRMED_DISTINCT"],
            "confirmed_equivalent": counts["CONFIRMED_EQUIVALENT"], "uncertain": counts["UNCERTAIN_NEEDS_REVIEW"],
            "technical_unresolved": counts["TECHNICAL_UNRESOLVED"],
        })
    write_csv(RUN / "target_discovery_comparison.csv", summaries)
    operation = []
    operations = sorted(set(row["operation"] for row in rows))
    for method in METHODS:
        for op in operations:
            subset = [row for row in rows if row["method"] == method and row["operation"] == op]
            counts = Counter(row["posthoc_relation"] for row in subset)
            operation.append({"method": method, "operation": op, "n": len(subset),
                              "generated_target": sum(row["generated_target"] for row in subset),
                              "confirmed_distinct": counts["CONFIRMED_DISTINCT"],
                              "confirmed_equivalent": counts["CONFIRMED_EQUIVALENT"],
                              "uncertain": counts["UNCERTAIN_NEEDS_REVIEW"]})
    write_csv(RUN / "operation_breakdown.csv", operation)
    index = {(row["qid"], row["method"]): row for row in rows}; paired = []
    for other in ("STRICT_TARGET_DISCOVERY", "OBSERVED_TARGET_DISCOVERY", "QUERY_ONLY_TYPED_TARGET_BASELINE"):
        pairs = [(index[item["qid"], "HYBRID_TARGET_DISCOVERY"], index[item["qid"], other]) for item in predicted]
        h_only = sum(a["posthoc_relation"] == "CONFIRMED_DISTINCT" and b["posthoc_relation"] != "CONFIRMED_DISTINCT" for a, b in pairs)
        o_only = sum(a["posthoc_relation"] != "CONFIRMED_DISTINCT" and b["posthoc_relation"] == "CONFIRMED_DISTINCT" for a, b in pairs)
        paired.append({"left": other, "right": "HYBRID_TARGET_DISCOVERY", "paired_n": 300,
                       "left_distinct": sum(b["posthoc_relation"] == "CONFIRMED_DISTINCT" for a, b in pairs),
                       "right_distinct": sum(a["posthoc_relation"] == "CONFIRMED_DISTINCT" for a, b in pairs),
                       "right_only": h_only, "left_only": o_only, "net_right": h_only - o_only,
                       "exact_sign_p": exact_sign_p(h_only, o_only)})
    write_csv(RUN / "strict_vs_hybrid_paired.csv", paired)
    manifest = json.loads((RUN / "independent300_manifest.json").read_text())
    manifest.update({"prediction_status": "FROZEN", "prediction_freeze_sha256": sha(MARKER),
                     "gold_evaluation_status": "POSTHOC_COMPLETED_AFTER_PREDICTION_FREEZE"})
    tmp = (RUN / "independent300_manifest.json.tmp"); tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"); tmp.replace(RUN / "independent300_manifest.json")
    validation = {"status": "COMPLETED_POSTFREEZE_GOLD_EVALUATION", "ITT": 300, "rows": len(rows),
                  "prediction_freeze_verified": True, "runtime_gold_access": False,
                  "summaries": summaries, "paired": paired}
    (RUN / "independent300_offline_validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
