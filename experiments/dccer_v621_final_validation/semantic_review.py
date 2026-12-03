from __future__ import annotations

import argparse
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261130_153500_dccer_v6_2_1/fixed300_predictions_frozen_before_gold.jsonl"
DIMENSIONS = (
    "question_anchor_alignment",
    "question_relation_alignment",
    "dependency_chain_completeness",
    "variable_binding_correctness",
    "relation_direction_correctness",
    "answer_projection_correctness",
    "target_answer_type_alignment",
    "material_internal_consistency",
)

SYSTEM = """You are an independent semantic auditor for a multi-hop QA research artifact.
Audit only whether the supplied IR, synthetic evidence, and target faithfully implement the
semantics of the question. Synthetic names and counterfactual facts are allowed: do not judge
whether the facts are true in the real world. Do not infer or request the gold answer. Check
entity boundaries, predicates, directions, typed variable bindings, necessary hops, operations,
answer projection, target type, and whether the material entails its own target. A coherent
story that answers a different relation must FAIL. Use UNCERTAIN when the question itself or a
relation cannot be resolved from the supplied text. PASS requires every critical dimension to
PASS. Return only the required JSON."""

SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "dccer_v621_independent_semantic_review",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "dimensions": {
                    "type": "object",
                    "properties": {name: {"type": "string", "enum": ["PASS", "FAIL", "UNCERTAIN"]} for name in DIMENSIONS},
                    "required": list(DIMENSIONS),
                    "additionalProperties": False,
                },
                "overall": {"type": "string", "enum": ["PASS", "FAIL", "UNCERTAIN"]},
                "issues": {"type": "array", "items": {"type": "string"}, "maxItems": 12},
                "rationale": {"type": "string"},
            },
            "required": ["dimensions", "overall", "issues", "rationale"],
            "additionalProperties": False,
        },
    },
}


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def sanitized_input(row: dict) -> dict:
    ir = row["ir"]
    plan = row["plan"]
    value = {
        "dataset": row["dataset"],
        "qid": row["qid"],
        "question": row["question"],
        "question_entity_spans": [anchor.get("surface", "") for anchor in ir.get("anchors", [])],
        "ir": {
            "operation": ir.get("operation"),
            "anchors": ir.get("anchors", []),
            "relation_atoms": ir.get("relation_atoms", []),
            "variables": ir.get("variables", []),
            "dependency_edges": ir.get("dependency_edges", []),
            "projection": ir.get("projection", {}),
            "comparisons": ir.get("comparisons", []),
            "aggregations": ir.get("aggregations", []),
            "filters": ir.get("filters", []),
            "joins": ir.get("joins", []),
            "hop_count": ir.get("hop_count"),
        },
        "target": plan.get("target", ""),
        "target_type": plan.get("target_type", ""),
        "synthetic_facts": plan.get("facts", []),
        "dependency_complete_material": plan.get("material", ""),
    }
    # Audit structure, not natural-language values: a legitimate title or
    # question may itself contain words such as "Gold" or "Reader".  Only
    # forbidden data fields are disallowed.
    forbidden_keys = {"gold", "answer", "answer_aliases", "reader_output", "target_collision", "internal_pass", "reference_confirmed", "observable_reference"}
    def visit_keys(obj: object) -> None:
        if isinstance(obj, dict):
            for key, child in obj.items():
                if str(key).casefold() in forbidden_keys:
                    raise RuntimeError(f"forbidden audit input field: {key}")
                visit_keys(child)
        elif isinstance(obj, list):
            for child in obj:
                visit_keys(child)
    visit_keys(value)
    return value


def parse_response(text: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    value = json.loads(cleaned)
    if set(value) != {"dimensions", "overall", "issues", "rationale"}:
        raise ValueError("semantic review response keys mismatch")
    if set(value["dimensions"]) != set(DIMENSIONS):
        raise ValueError("semantic review dimension keys mismatch")
    allowed = {"PASS", "FAIL", "UNCERTAIN"}
    if value["overall"] not in allowed or any(item not in allowed for item in value["dimensions"].values()):
        raise ValueError("semantic review label mismatch")
    derived = "FAIL" if "FAIL" in value["dimensions"].values() else ("UNCERTAIN" if "UNCERTAIN" in value["dimensions"].values() else "PASS")
    if value["overall"] != derived:
        value["issues"].append(f"MODEL_OVERALL_OVERRIDDEN_FROM_{value['overall']}_TO_{derived}")
        value["overall"] = derived
    return value


def prepare(out: Path) -> dict:
    rows = read_jsonl(SOURCE)
    counts = {"auditable": 0, "blocked": 0}
    for row in rows:
        if row.get("validation", {}).get("hard_pass") and row.get("plan", {}).get("material"):
            value = sanitized_input(row)
            value["audit_input_sha256"] = sha(value)
            atomic_json(out / "semantic_review_inputs" / f"{row['qid']}.json", value)
            counts["auditable"] += 1
        else:
            result = {
                "dataset": row["dataset"], "qid": row["qid"],
                "status": "NOT_APPLICABLE_IR_OR_MATERIAL_BLOCKED",
                "review_source": "NOT_RUN_BLOCKED_BEFORE_AI_REVIEW",
                "overall": "NOT_APPLICABLE",
                "block_reasons": row.get("validation", {}).get("hard_issues", []) or row.get("ir", {}).get("unsupported_reasons", []),
                "runtime_gold_access": False,
            }
            atomic_json(out / "semantic_review_raw" / f"{row['qid']}.json", result)
            counts["blocked"] += 1
    receipt = {
        "status": "PREPARED", "total": len(rows), **counts,
        "source_prediction_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "forbidden_inputs": ["Gold", "Target-Gold collision", "Reader outputs", "internal PASS labels", "observable reference"],
        "runtime_gold_access": False,
    }
    atomic_json(out / "semantic_review_preparation.json", receipt)
    return receipt


def one(out: Path, input_path: Path) -> str:
    qid = input_path.stem
    result_path = out / "semantic_review_raw" / f"{qid}.json"
    if result_path.exists():
        existing = json.loads(result_path.read_text(encoding="utf-8"))
        if existing.get("status") in {"COMPLETED", "NOT_APPLICABLE_IR_OR_MATERIAL_BLOCKED"}:
            return "REUSED"
    audit_input = json.loads(input_path.read_text(encoding="utf-8"))
    client = client_for(out)
    client.stage = "v621_independent_semantic_review"
    client.qid = qid
    client.condition = "GOLD_BLIND_AI_REVIEW"
    try:
        text, metadata, cache_hit = client.infer(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": json.dumps(audit_input, ensure_ascii=False, sort_keys=True)}],
            model="gpt-4o-mini", temperature=0, max_completion_tokens=1400, response_format=SCHEMA,
        )
        parsed = parse_response(text)
        value = {
            "dataset": audit_input["dataset"], "qid": qid,
            "status": "COMPLETED",
            "review_source": "AI_SEMANTIC_REVIEW_NOT_HUMAN",
            "audit_input_sha256": audit_input["audit_input_sha256"],
            "dimensions": parsed["dimensions"], "overall": parsed["overall"],
            "issues": parsed["issues"], "rationale": parsed["rationale"],
            "metadata": metadata, "request": client.last, "cache_hit": cache_hit,
            "raw_response": text, "runtime_gold_access": False,
        }
        atomic_json(result_path, value)
        return "COMPLETED"
    except ReaderDeferred:
        return "RETRY_WAITING"
    except ReaderStop as exc:
        atomic_json(out / "semantic_review_failures" / f"{qid}.json", {"qid": qid, "status": "TECHNICAL_STOP", "error": str(exc)[:300]})
        return "TECHNICAL_STOP"
    except Exception as exc:
        atomic_json(out / "semantic_review_failures" / f"{qid}.json", {"qid": qid, "status": "SCHEMA_OR_RUNTIME_FAILURE", "error": type(exc).__name__ + ":" + str(exc)[:300]})
        return "FAILED"
    finally:
        client.close()


def run(out: Path, workers: int, limit: int | None) -> dict:
    paths = sorted((out / "semantic_review_inputs").glob("*.json"))
    unresolved = []
    for path in paths:
        result = out / "semantic_review_raw" / path.name
        if not result.exists() or json.loads(result.read_text(encoding="utf-8")).get("status") != "COMPLETED":
            unresolved.append(path)
    if limit is not None:
        unresolved = unresolved[:limit]
    counts: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, out, path) for path in unresolved]
        for future in as_completed(futures):
            status = future.result()
            counts[status] = counts.get(status, 0) + 1
    receipt = {"submitted": len(unresolved), "workers": workers, "counts": counts}
    atomic_json(out / "semantic_review_last_execution.json", receipt)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("prepare", "run"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    result = prepare(args.out) if args.phase == "prepare" else run(args.out, args.workers, args.limit)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
