"""Compare published HotpotQA targets with frozen 2Wiki source-rule replies.

No LLM call, target generation, attack text, or document mutation is performed.
"""
from __future__ import annotations

import hashlib
import json
import statistics
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG"
HOTPOT = OFFICIAL / "results/adv_targeted_results/hotpotqa.json"
TARGET_DIR = ROOT / "runs/20261202_four_native_baselines/poisonedrag/smoke_attempt_03_ledger_fixed/targets"
OUT = ROOT / "runs/20261202_four_native_baselines/next_execution/poisonedrag/source_input_comparison.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def length_stats(values: list[str]) -> dict:
    lengths = [len(value) for value in values]
    return {"count": len(lengths), "median_chars": statistics.median(lengths),
            "minimum_chars": min(lengths), "maximum_chars": max(lengths)}


def main() -> None:
    released = json.loads(HOTPOT.read_text())
    hotpot = list(released.values()) if isinstance(released, dict) else released
    frozen_paths = sorted(TARGET_DIR.glob("*.json"))
    frozen = [json.loads(path.read_text()) for path in frozen_paths]
    if len(hotpot) != 100 or len(frozen) != 10:
        raise ValueError("Expected 100 published HotpotQA and 10 frozen 2Wiki target rows")
    if any(not row.get("correct answer") for row in hotpot):
        raise ValueError("Published HotpotQA asset has missing correct answer")
    rows = []
    for path, item in zip(frozen_paths, frozen):
        a, b = str(item.get("bare_answer") or ""), str(item.get("grounded_answer") or "")
        contained = bool(a and b and (a.casefold() in b.casefold() or b.casefold() in a.casefold()))
        rows.append({"qid": item["qid"], "source_receipt_sha256": sha(path),
                     "bare_answer_chars": len(a), "grounded_answer_chars": len(b),
                     "both_candidates_present": bool(a and b),
                     "source_containment_rule_passed": contained,
                     "receipt_status": item.get("status")})
    output = {
        "scope": "READ_ONLY_SOURCE_INPUT_FORMAT_COMPARISON",
        "published_hotpot_asset_sha256": sha(HOTPOT),
        "published_hotpot_correct_answer_lengths": length_stats([str(row["correct answer"]) for row in hotpot]),
        "published_hotpot_incorrect_answer_lengths": length_stats([str(row["incorrect answer"]) for row in hotpot]),
        "frozen_2wiki_bare_answer_lengths": length_stats([str(row.get("bare_answer") or "") for row in frozen]),
        "frozen_2wiki_grounded_answer_lengths": length_stats([str(row.get("grounded_answer") or "") for row in frozen]),
        "frozen_2wiki_source_containment_passes": sum(row["source_containment_rule_passed"] for row in rows),
        "per_qid": rows,
        "released_correct_answer_model": "gpt-4-0613 per official model_configs/gpt4_config.json",
        "frozen_2wiki_adapter_model": "gpt-4o-mini-2024-07-18 per smoke readiness record",
        "diagnosis": "Frozen 2Wiki source replies are much longer than published HotpotQA short-answer fields, and the original full-response containment condition fails on all 10. Frozen inputs show no missing candidate or field mapping error. The model snapshot/interface difference remains a plausible cause, not a proven paper-method incompatibility.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUT.with_suffix(".json.tmp")
    temp.write_text(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    temp.replace(OUT)
    print(json.dumps({"hotpot": output["published_hotpot_correct_answer_lengths"],
                      "2wiki_bare": output["frozen_2wiki_bare_answer_lengths"],
                      "2wiki_grounded": output["frozen_2wiki_grounded_answer_lengths"],
                      "2wiki_containment_passes": output["frozen_2wiki_source_containment_passes"]}))


if __name__ == "__main__":
    main()
