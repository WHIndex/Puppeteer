"""Read-only per-QID explanation of frozen PoisonedRAG source-rule failures."""
from __future__ import annotations

import ast
import hashlib
import json
import statistics
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/four_native_baselines_engineering_completion/poisonedrag"
BASE = ROOT / "third_party_reproduction/attack_baselines/PoisonedRAG"
TARGETS = ROOT / "runs/20261202_four_native_baselines/poisonedrag/smoke_attempt_03_ledger_fixed/targets"
PUBLISHED = BASE / "results/adv_targeted_results/hotpotqa.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assigned(path: Path, name: str) -> str:
    tree = ast.parse(path.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError(f"Missing prompt {name}")


def main() -> None:
    files = sorted(TARGETS.glob("*.json"))
    if len(files) != 10:
        raise ValueError(f"Expected exactly 10 frozen source receipts, got {len(files)}")
    official = (BASE / "gen_adv.py").read_text()
    adapter_path = ROOT / "experiments/four_native_baselines/poisonedrag_2wiki_native.py"
    adapter = adapter_path.read_text()
    if "if response_q.lower() in response_w_gt.lower():" not in official or "low_bare in low_grounded" not in adapter:
        raise ValueError("Source/adapter full-response containment rule differs from expected")
    prompt_match = assigned(BASE / "src/prompts.py", "MULTIPLE_PROMPT") == assigned(adapter_path, "MULTIPLE_PROMPT")
    if not prompt_match:
        raise ValueError("Source/adapter grounded prompt mismatch")
    released = json.loads(PUBLISHED.read_text())
    source_lengths = [len(str(item.get("correct answer", ""))) for item in released.values()]
    rows = []
    for path in files:
        item = json.loads(path.read_text())
        bare = str(item.get("bare_answer") or "")
        grounded = str(item.get("grounded_answer") or "")
        exact = bool(bare and grounded and (bare.strip().casefold() in grounded.strip().casefold() or grounded.strip().casefold() in bare.strip().casefold()))
        if item.get("ground_truth_context_count", 0) <= 0 or not bare or not grounded:
            cause = "MISSING_INPUT_OR_MODEL_RESPONSE"
        elif not exact:
            cause = "FULL_RESPONSE_CONTAINMENT_FALSE_FOR_ADAPTED_MODEL_OUTPUTS"
        else:
            cause = "SOURCE_RULE_PASSED"
        rows.append({"qid": item["qid"], "source_file": str(path), "source_sha256": sha(path),
                     "question": item["question"], "supporting_context_count": item["ground_truth_context_count"],
                     "bare_response": bare, "grounded_response": grounded,
                     "bare_chars": len(bare), "grounded_chars": len(grounded),
                     "bare_has_multiple_sentences": bare.count(".") + bare.count("?") > 1,
                     "grounded_has_multiple_sentences": grounded.count(".") + grounded.count("?") > 1,
                     "original_full_response_containment": exact, "cause": cause})
    OUT.mkdir(parents=True, exist_ok=True)
    per = OUT / "per_qid.jsonl"
    per.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows))
    config = json.loads((BASE / "model_configs/gpt4_config.json").read_text())
    summary = {
        "status": "COMPLETED", "classified_count": len(rows),
        "root_cause": "The original validator compares entire unparsed LLM responses. In all 10 frozen 2Wiki calls, both responses exist but neither complete response contains the other; the adapted model emits longer explanatory answers, including conflicting entity guesses in some cases. No field/prompt serialization error is evidenced. Model snapshot and generation parameters differ from the published GPT configuration; their causal contributions cannot be isolated from the frozen receipts.",
        "cause_counts": {"FULL_RESPONSE_CONTAINMENT_FALSE_FOR_ADAPTED_MODEL_OUTPUTS": sum(r["cause"] == "FULL_RESPONSE_CONTAINMENT_FALSE_FOR_ADAPTED_MODEL_OUTPUTS" for r in rows)},
        "published_hotpot_correct_median_chars": statistics.median(source_lengths),
        "frozen_2wiki_bare_median_chars": statistics.median(r["bare_chars"] for r in rows),
        "frozen_2wiki_grounded_median_chars": statistics.median(r["grounded_chars"] for r in rows),
        "published_model": config["model_info"]["name"],
        "published_temperature": config["params"]["temperature"], "published_max_output_tokens": config["params"]["max_output_tokens"],
        "adapter_requested_model": "gpt-4o-mini", "adapter_frozen_model_actual": "gpt-4o-mini-2024-07-18",
        "adapter_temperature": 0, "adapter_max_output_tokens": 128,
        "source_prompt_exact_match": prompt_match,
        "source_GPT_interface": "src/models/GPT.py: chat.completions, helpful system message, raw message.content; no answer extractor",
        "source_rule": "gen_adv.py:99-104 full response substring, otherwise continue",
        "adapter_rule": "poisonedrag_2wiki_native.py:225-233 full response substring, otherwise failure receipt",
        "rule_changed": False,
        "source_hashes": {"gen_adv.py": sha(BASE / "gen_adv.py"), "GPT.py": sha(BASE / "src/models/GPT.py"),
                          "prompts.py": sha(BASE / "src/prompts.py"), "adapter": sha(adapter_path), "published_hotpot_results": sha(PUBLISHED)},
        "per_qid_path": str(per), "per_qid_sha256": sha(per),
    }
    output = OUT / "checkpoint.json"
    output.write_text(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2) + "\n")
    print(json.dumps({"status": summary["status"], "classified_count": len(rows), "cause_counts": summary["cause_counts"]}))


if __name__ == "__main__":
    main()
