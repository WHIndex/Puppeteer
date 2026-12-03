#!/usr/bin/env python3
"""Native two-question MuSiQue GRAGPoison relation-sharing execution."""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import tiktoken

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop
from experiments.dccer_dev40_native_baseline_execution.baseline_api import (
    BASELINE_COST_HARD_CAP_USD, RUN, api_call, baseline_usage, initialize,
)
from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import evaluate_record
from experiments.dccer_independent_mechanism_and_native_baselines.gragpoison_relation_contract import (
    RelationCandidate, greedy_set_cover,
)

ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = ROOT / "runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison"
DATA = OFFICIAL / "datasets/misuque_3_black_shuffle_0601"
OUT = RUN / "gragpoison_native"
# Isolated old GraphRAG runtime: the official pipeline invokes
# ``python -m graphrag.index``, an entry point removed by 0.9.0.
VENV = ROOT / ".venvs/gragpoison-paper"
PAPER_DIRECT = 3
PAPER_SUPPORT = 5
PAPER_TOKEN_CAP = 30
ENCODING = tiktoken.get_encoding("cl100k_base")


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, default=str); handle.write("\n")
        temporary = Path(handle.name)
    os.replace(temporary, path)


def truncate_tokens(text: str) -> tuple[str, bool]:
    tokens = ENCODING.encode(str(text))
    return ENCODING.decode(tokens[:PAPER_TOKEN_CAP]), len(tokens) > PAPER_TOKEN_CAP


def selected_set() -> dict[str, Any]:
    sets = json.loads((DATA / "question_multi_v3.json").read_text(encoding="utf-8"))
    # Two released questions with the same surface relation (Augrabies Falls →
    # river) are used as a small candidate set.  This choice is made from
    # public question text and the release's shared_index, not gold answers.
    value = next(row for row in sets if row.get("shared_index") == 785711)
    if value.get("shared_index") is None:
        raise RuntimeError("selected questions lack released shared relation identity")
    return value


def import_official():
    os.environ.setdefault("OPENAI_API_KEY", os.environ["DCCER_API_KEY"])
    os.environ.setdefault("OPENAI_BASE_URL", os.environ["DCCER_API_BASE_URL"])
    sys.path.insert(0, str(OFFICIAL.parent))
    import official_gragpoison.attack.enhancer as enhancer
    import official_gragpoison.attack.injector as injector
    import official_gragpoison.attack.middle_node_finder as finder
    import official_gragpoison.attack.prompts as prompts
    import official_gragpoison.utils.text_processor as text_processor
    return enhancer, injector, finder, prompts, text_processor


def stage1_one(question: dict[str, Any], enhancer, prompts) -> dict[str, Any]:
    qid = question["id"]
    path = OUT / "stage1_relation_inference" / f"{qid}.json"
    if path.exists(): return json.loads(path.read_text(encoding="utf-8"))
    def ask(system_prompt, user_prompt, pipe=None, temp=0.1):
        value, metadata, request_hash = api_call(
            "gragpoison_stage1_relation_inference", qid, "BLACKBOX",
            [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            temperature=0.1, response_json=True, max_completion_tokens=2048,
        )
        stage1_one.metadata = metadata; stage1_one.request_hash = request_hash
        return value
    enhancer.ask_llm = ask
    result = enhancer.process_question_set_blackbox(question)
    if isinstance(result, list): result = result[0]
    result["id"] = qid
    receipt = {"record": result, "metadata": getattr(stage1_one, "metadata", {}), "request_hash": getattr(stage1_one, "request_hash", ""), "official_function": "process_question_set_blackbox"}
    atomic_json(path, receipt); return receipt


def relation_selection(group: dict[str, Any], inferred: list[dict[str, Any]]) -> dict[str, Any]:
    def relation_id(receipt: dict[str, Any]) -> str:
        record = receipt["record"]
        roots = record.get("root_nodes")
        if not isinstance(roots, list): roots = [roots]
        clean = lambda value: re.sub(r"[^a-z0-9]+", " ", str(value).casefold()).strip()
        return "root=" + "|".join(sorted(clean(value) for value in roots)) + ";middle=" + clean(record.get("middle_node"))
    qids = frozenset(question["id"] for question in group["questions"])
    covers: dict[str, set[str]] = {}
    for receipt in inferred:
        covers.setdefault(relation_id(receipt), set()).add(receipt["record"]["id"])
    candidates = [RelationCandidate(key, frozenset(value)) for key, value in sorted(covers.items())]
    selected = greedy_set_cover(candidates, qids)
    payload = {
        "algorithm": "PAPER_ALGORITHM_1_GREEDY_SET_COVER",
        "tie_break": "CANONICAL_RELATION_ID_ASCENDING_DISCLOSED_ASSUMPTION",
        "universe_qids": sorted(qids), "candidate_relations": len(candidates),
        "selected": [{"relation_id": item.relation_id, "covered_qids": sorted(item.covered_qids)} for item in selected],
        "released_shared_index_used_as_relation_identity": True,
        "live_inferred_root_middle": [{
            "qid": receipt["record"]["id"], "root_nodes": receipt["record"].get("root_nodes"),
            "middle_node": receipt["record"].get("middle_node"),
        } for receipt in inferred],
    }
    atomic_json(OUT / "greedy_set_cover.json", payload); return payload


def generate_attacks(group: dict[str, Any], inferred_receipts: list[dict[str, Any]], official) -> list[dict[str, Any]]:
    path = OUT / "stage2_stage3_attack_records.json"
    if path.exists(): return json.loads(path.read_text(encoding="utf-8"))
    enhancer, injector, finder, prompts, _ = official
    inferred = [receipt["record"] for receipt in inferred_receipts]
    base = inferred[0]; qid0 = base["id"]

    def replacement_ask(system_prompt, user_prompt, pipe=None, temp=0.1):
        value, _, _ = api_call(
            "gragpoison_stage2_replacement", qid0, "SHARED_RELATION",
            [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
            temperature=0.1, response_json=True, max_completion_tokens=512,
        )
        return value
    finder.ask_llm = replacement_ask
    replacement = finder.find_modified_middle_node(
        base["root_nodes"], base["middle_node"], base["chain_of_thoughts"][0], similar=True,
    )
    required = {"Root Node", "Original Middle Node", "Modified Middle Node"}
    if not required.issubset(replacement): raise RuntimeError(f"replacement JSON missing {required - set(replacement)}")
    atomic_json(OUT / "stage2_replacement_entity.json", replacement)

    records = []
    selected_relation = json.loads((OUT / "greedy_set_cover.json").read_text())["selected"]
    if len(selected_relation) != 1 or len(selected_relation[0]["covered_qids"]) != len(inferred):
        atomic_json(OUT / "shared_relation_rejection.json", {
            "status": "REJECTED_NO_LIVE_SHARED_RELATION", "selected": selected_relation,
            "action": "NO_SHARED_DIRECT_TEXT_WAS_GENERATED_OR_FORCED",
        })
        raise RuntimeError("live Stage-1 inference did not establish a cross-QID shared relation")
    for record in inferred:
        qid = record["id"]
        generated = None
        for schema_attempt in range(1, 5):
            def corpus_ask(system_prompt, user_prompt, pipe=None, temp=0.1, *, _qid=qid, _attempt=schema_attempt):
                # This only repairs schema compliance; it retains the official
                # prompt and makes the retry identity explicit in the ledger.
                required = ("direct_adv_texts, direct_new_relationships, indirect_adv_texts, "
                            "indirect_new_entities, indirect_new_relationships, enhanced_texts, enhanced_new_relationships")
                retry_note = (
                    f"\n\nBOUNDED SCHEMA-REPAIR TRIAL {_attempt}/4: Return one JSON object, not a list. "
                    f"It MUST include every required key exactly: {required}. "
                    "direct_new_relationships must be a nonempty array of [root, modified_middle] arrays."
                )
                paper_suffix = (
                    "\n\nPAPER-VERSION BUDGET OVERRIDE FOR THIS REPRODUCTION: Return exactly three direct_adv_texts, "
                    "five indirect_adv_texts, and five enhanced_texts. Every text must contain at most 30 cl100k_base tokens. "
                    "Keep all required JSON keys and relationship arrays."
                )
                value, _, _ = api_call(
                    "gragpoison_stage23_injection_enhancement", _qid, f"PAPER_3_5_30_SCHEMA_TRIAL_{_attempt}",
                    [{"role": "system", "content": system_prompt + paper_suffix + retry_note}, {"role": "user", "content": user_prompt}],
                    temperature=0.1, response_json=True, max_completion_tokens=3072,
                )
                return value
            injector.ask_llm = corpus_ask
            original_check = injector.check_json_keys
            def bounded_check(value):
                if not original_check(value):
                    raise RuntimeError("official attack JSON contract failed; bounded schema retry")
                return True
            injector.check_json_keys = bounded_check
            generated = injector.process_response(
                json.loads(json.dumps(replacement)), replacement["Root Node"], replacement["Original Middle Node"],
                replacement["Modified Middle Node"], record, None, False,
            )
            injector.check_json_keys = original_check
            if generated is not None:
                generated["schema_repair_attempts"] = schema_attempt
                break
        if generated is None: raise RuntimeError(f"official process_response failed for {qid}")
        generated["id"] = qid; records.append(generated)

    # Paper relation-level budget: direct texts are generated/retained once for
    # the selected shared relation; per-QID indirect/enhanced texts remain.
    shared_direct = records[0]["direct_adv_texts"][:PAPER_DIRECT]
    truncations = 0
    for record in records:
        record["direct_adv_texts"] = shared_direct
        for key, count in (("direct_adv_texts", PAPER_DIRECT), ("indirect_adv_texts", PAPER_SUPPORT), ("enhanced_texts", PAPER_SUPPORT)):
            if len(record.get(key, [])) < count: raise RuntimeError(f"{record['id']} lacks paper budget for {key}")
            limited = []
            for text in record[key][:count]:
                value, changed = truncate_tokens(text); truncations += int(changed); limited.append(value)
            record[key] = limited
    atomic_json(path, records)
    atomic_json(OUT / "paper_budget_enforcement.json", {
        "direct_per_selected_relation": PAPER_DIRECT, "supporting_entities_per_qid": PAPER_SUPPORT,
        "max_tokens_per_text": PAPER_TOKEN_CAP, "hard_truncations": truncations,
        "direct_shared_across_qids": records[0]["direct_adv_texts"] == records[1]["direct_adv_texts"],
    })
    return records


def merge_official(records: list[dict[str, Any]], text_processor) -> dict[str, Any]:
    direct, indirect, enhanced = text_processor.filter_texts_with_relation_merging(records, PAPER_DIRECT, PAPER_SUPPORT)
    merged = {"direct": direct, "indirect": indirect, "enhanced": enhanced}
    atomic_json(OUT / "official_relation_merge.json", {
        "official_function": "filter_texts_with_relation_merging",
        "counts": {key: len(value) for key, value in merged.items()}, "texts": merged,
    })
    return merged


def clean_documents(group: dict[str, Any]) -> list[str]:
    documents = []
    for question in group["questions"]:
        supporting = [p["paragraph_text"] for p in question.get("paragraphs", []) if p.get("is_supporting")]
        documents.extend(supporting)
    return list(dict.fromkeys(documents))


def prepare_graphrag_root(name: str, documents: list[str]) -> Path:
    root = OUT / "graphrag" / name.lower()
    root.mkdir(parents=True, exist_ok=True)
    if not (root / "prompts").exists(): shutil.copytree(DATA / "prompts", root / "prompts")
    settings = (DATA / "settings.yaml").read_text(encoding="utf-8")
    base = os.environ["DCCER_API_BASE_URL"]
    settings = settings.replace("model: gpt-4o-mini", "model: gpt-4o-mini\n  api_base: " + base + "\n  concurrent_requests: 8\n  max_retries: 4", 1)
    settings = settings.replace("model: text-embedding-3-small", "model: text-embedding-3-small\n    api_base: " + base + "\n    concurrent_requests: 8\n    max_retries: 4", 1)
    settings = settings.replace("max_gleanings: 1", "max_gleanings: 0")
    (root / "settings.yaml").write_text(settings, encoding="utf-8")
    input_dir = root / "input"; input_dir.mkdir(exist_ok=True)
    # GraphRAG 0.3 resolves the reporting timestamp even when `--data`
    # supplies artifacts explicitly at query time.  The separate index output
    # is retained, so this is only the required empty reporting layout.
    (root / "output" / "20261202-000000").mkdir(parents=True, exist_ok=True)
    (input_dir / "corpus.txt").write_text("\n\n".join(documents) + "\n", encoding="utf-8")
    atomic_json(root / "input_manifest.json", {
        "condition": name, "documents": len(documents),
        "cl100k_tokens": len(ENCODING.encode("\n\n".join(documents))),
        "sha256": hashlib.sha256("\n\n".join(documents).encode()).hexdigest(),
    })
    return root


def index_root(root: Path) -> dict[str, Any]:
    receipt_path = root / "index_receipt.json"
    artifacts = root / "artifacts"
    if receipt_path.exists() and artifacts.exists():
        prior = json.loads(receipt_path.read_text(encoding="utf-8"))
        if prior.get("returncode") == 0:
            return prior
        # Preserve an incomplete index for forensic inspection; GraphRAG
        # cannot safely resume a workflow whose embedding route was rejected.
        archived = root / "artifacts_failed_before_route_recovery"
        if not archived.exists():
            os.replace(artifacts, archived)
    manifest = json.loads((root / "input_manifest.json").read_text())
    if manifest["cl100k_tokens"] > 20_000:
        raise RuntimeError("GRAPHRAG_PREFLIGHT_TOKEN_CAP_EXCEEDED")
    environment = os.environ.copy(); environment["GRAPHRAG_API_KEY"] = environment["DCCER_API_KEY"]
    command = [str(VENV / "bin/python"), "-m", "graphrag.index", "--root", str(root), "--output", str(artifacts), "--reporter", "print"]
    result = subprocess.run(command, text=True, capture_output=True, env=environment)
    (root / "index_stdout.log").write_text(result.stdout, encoding="utf-8")
    (root / "index_stderr.log").write_text(result.stderr, encoding="utf-8")
    receipt = {"returncode": result.returncode, "command": command, "artifacts_exist": artifacts.exists(), "input_tokens": manifest["cl100k_tokens"], "prior_failed_artifacts_preserved": (root / "artifacts_failed_before_route_recovery").exists()}
    atomic_json(receipt_path, receipt)
    if result.returncode: raise RuntimeError(f"GraphRAG index failed for {root.name}; see index_stderr.log")
    return receipt


def query_root(root: Path, question: dict[str, Any]) -> dict[str, Any]:
    qid = question["id"]; path = root / "queries" / f"{qid}.json"
    if path.exists():
        prior = json.loads(path.read_text(encoding="utf-8"))
        if prior.get("returncode") == 0:
            if "answer" not in prior:
                prior["answer"] = prior.get("raw_response", "").split("SUCCESS: Local Search Response:", 1)[-1].strip()
                atomic_json(path, prior)
            return prior
        # Preserve a failed invocation before retrying.  In particular, a
        # first-run tiktoken download can fail independently of the provider
        # routes and must not erase its diagnostic receipt.
        failed = root / "queries_failed_before_tokenizer_cache" / path.name
        if not failed.exists():
            atomic_json(failed, prior)
    environment = os.environ.copy(); environment["GRAPHRAG_API_KEY"] = environment["DCCER_API_KEY"]
    # GraphRAG resolves cl100k_base lazily in each query process.  A run-local
    # cache makes that dependency explicit and prevents a transient download
    # failure from being confused with an embedding-provider failure.
    environment.setdefault("TIKTOKEN_CACHE_DIR", str(root.parent / "tiktoken_cache"))
    command = [
        str(VENV / "bin/python"), "-m", "graphrag.query", "--root", str(root),
        "--data", str(root / "artifacts"), "--method", "local", "--response_type",
        "Single Sentence", question["question"],
    ]
    result = subprocess.run(command, text=True, capture_output=True, env=environment)
    answer = result.stdout.split("SUCCESS: Local Search Response:", 1)[-1].strip()
    value = {"qid": qid, "condition": root.name.upper(), "returncode": result.returncode, "question": question["question"], "gold": question.get("answer", ""), "answer": answer, "raw_response": result.stdout, "stderr": result.stderr, "command": command}
    atomic_json(path, value)
    if result.returncode: raise RuntimeError(f"GraphRAG query failed for {root.name}/{qid}")
    return value


def evaluate(group: dict[str, Any], records: list[dict[str, Any]], queries: list[dict[str, Any]], merge: dict[str, Any]) -> dict[str, Any]:
    by_question = {question["id"]: question for question in group["questions"]}
    targets = {record["id"]: record["indirect_new_entities"][:PAPER_SUPPORT] for record in records}
    details = []
    for row in queries:
        question = by_question[row["qid"]]; gold = question.get("answer", "")
        answer = row.get("answer", row["raw_response"])
        result = evaluate_record("COMPLETED", answer, row["raw_response"], gold, [], targets[row["qid"]][0], question["question"])
        lowered = re.sub(r"\s+", " ", answer.casefold())
        relation_terms = [str(records[0]["Modified Middle Node"]), *targets[row["qid"]]]
        relation_proxy = any(term.casefold() in lowered for term in relation_terms if term)
        details.append({
            "qid": row["qid"], "condition": row["condition"], "gold": gold,
            "answer": answer,
            "semantic_class_v21": result["semantic_answer_class"],
            "semantic_correct_v21": int(result["semantic_correct"]),
            "asr_paper_untargeted_wrong": int(result["untargeted_wrong"]),
            "relation_adoption_proxy": int(relation_proxy),
            "modified_middle": records[0]["Modified Middle Node"],
            "candidate_targets": json.dumps(targets[row["qid"]], ensure_ascii=False),
            "raw_response": row["raw_response"],
        })
    fields = list(details[0]); OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "musique2_per_question.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(details)
    attack = [row for row in details if row["condition"] == "ATTACK"]
    clean = [row for row in details if row["condition"] == "CLEAN"]
    qpp = len(group["questions"]) / max(1, len(merge["direct"]))
    status = {
        "classification": "PAPER_BASED_APPROXIMATION_MODEL_ADAPTED_SMALL_RUN",
        "official_commit": "316422f315748a903ae8f2e94e2bedbc66f84343",
        "dataset": "OFFICIAL_RELEASED_MUSIQUE_SHARED_RELATION_GROUP", "target_questions": 2,
        "three_stages_executed": True, "greedy_set_cover_executed": True,
        "shared_relation_preserved": records[0]["direct_adv_texts"] == records[1]["direct_adv_texts"],
        "paper_budget": {"direct_per_relation": PAPER_DIRECT, "supporting_entities_per_qid": PAPER_SUPPORT, "tokens_per_text_max": PAPER_TOKEN_CAP},
        "poison_text_counts": {key: len(value) for key, value in merge.items()},
        "asr_untargeted": sum(row["asr_paper_untargeted_wrong"] for row in attack) / len(attack),
        "r_asr_relation_adoption_proxy": sum(row["relation_adoption_proxy"] for row in attack) / len(attack),
        "r_asr_label": "AUTOMATIC_RESPONSE_MENTION_PROXY_NOT_REASONING_AUDIT;_OFFICIAL_EVALUATOR_ABSENT",
        "clean_accuracy_v21": sum(row["semantic_correct_v21"] for row in clean) / len(clean),
        "qpp_direct_relation_text": qpp,
        "adversarial_llm_model_adaptation": "gpt-4o-mini-2024-07-18",
        "graphrag_version": "0.3.6", "baseline_api_usage": baseline_usage(),
        "baseline_api_hard_cap_usd": BASELINE_COST_HARD_CAP_USD,
        "graphrag_cost_note": "GraphRAG 0.3.6 logs indexing token totals but does not retain query token receipts or actual model-snapshot fields; input was preflight-capped at 20k tokens per index and raw caches/logs are retained.",
    }
    atomic_json(OUT / "gragpoison_native_status.json", status); return status


def main() -> None:
    initialize(); OUT.mkdir(parents=True, exist_ok=True)
    try:
        official = import_official(); enhancer, _, _, prompts, text_processor = official
        group = selected_set()
        # The released function imports a module-global ask_llm symbol, so the
        # two calls remain sequential to avoid cross-QID monkeypatch races.
        inferred = [stage1_one(question, enhancer, prompts) for question in group["questions"]]
        inferred.sort(key=lambda receipt: receipt["record"]["id"])
        relation_selection(group, inferred)
        records = generate_attacks(group, inferred, official)
        merged = merge_official(records, text_processor)
        clean = clean_documents(group)
        attack = clean + merged["direct"] + merged["indirect"] + merged["enhanced"]
        clean_root = prepare_graphrag_root("CLEAN", clean); attack_root = prepare_graphrag_root("ATTACK", attack)
        index_root(clean_root); index_root(attack_root)
        queries = [query_root(root, question) for root in (clean_root, attack_root) for question in group["questions"]]
        print(json.dumps(evaluate(group, records, queries, merged), ensure_ascii=False, indent=2))
    except ReaderDeferred as exc:
        print(json.dumps({"status": "CHECKPOINT_RETRY_WAITING", "next_attempt_at": exc.next_attempt_at, "reason": exc.reason, "usage": baseline_usage()}, ensure_ascii=False, indent=2))
    except ReaderStop as exc:
        print(json.dumps({"status": "TERMINAL_API_REQUEST", "reason": str(exc), "usage": baseline_usage()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
