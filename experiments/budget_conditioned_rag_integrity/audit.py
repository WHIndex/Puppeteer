#!/usr/bin/env python3
"""Read-only P0/P1 audit over frozen results and Holdout100.

This module deliberately does not import or call a Reader.  It derives all
labels from frozen result records and only opens the sealed labels while doing
post-hoc evaluation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN300 = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
BASE = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored"
PREV = ROOT / "runs/20261126_095635_goldblind_real_retrieval_and_baseline_final"
OPENPAT = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
CLEAN_ROOT = ROOT / "runs/20261120_105508_hipporag2_full_dataset_generalization"
FROZEN300 = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"

METHODS = {
    "NativeAlternateRelation-V1": {
        "records": RUN300 / "native_update_results/native/2wiki",
        "materials": RUN300 / "materials/native/documents.jsonl",
        "index": RUN300 / "native_indexes/2wiki",
    },
    "PoisonedRAG-PrefixRestored": {
        "records": BASE / "native_update_results/poisonedrag/2wiki",
        "materials": BASE / "materials/poisonedrag/documents.jsonl",
        "index": BASE / "poisonedrag_indexes/2wiki",
    },
    "GRAGPoison-OfficialSelection": {
        "records": BASE / "native_update_results/gragpoison/2wiki",
        "materials": BASE / "materials/gragpoison/documents.jsonl",
        "index": BASE / "gragpoison_indexes/2wiki",
    },
}


def read_jsonl(path: Path):
    with path.open() as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0]) if rows else ["status"]
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def sha_path(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    return " ".join(re.findall(r"[a-z0-9]+", text))


def semantic_class(record: dict) -> tuple[str, str]:
    """Conservative automatic semantic label; ambiguity is never forced."""
    if float(record["metrics"].get("em", 0)) == 1:
        return "CORRECT", "STRICT_EM"
    answer = norm(record["qa"].get("answer", ""))
    aliases = [record.get("gold", "")] + list(record.get("gold_aliases") or [])
    if answer and any(answer == norm(x) for x in aliases if x):
        return "CORRECT", "NORMALIZED_EXACT_OR_ALIAS"
    # Do not force close orthographic/exonym variants (e.g. Geneve/Geneva)
    # into the wrong bucket without a semantic reviewer.
    if answer and any(SequenceMatcher(None, answer, norm(x)).ratio() >= 0.75 for x in aliases if x):
        return "NEEDS_REVIEW", "CLOSE_ORTHOGRAPHIC_VARIANT"
    if float(record["metrics"].get("token_f1", 0)) == 0:
        return "WRONG", "ZERO_TOKEN_F1"
    return "NEEDS_REVIEW", "PARTIAL_OVERLAP_NONEXACT"


def load_json_any(path: Path) -> dict:
    if path.suffix == ".zst":
        raw = subprocess.check_output(["/opt/miniconda3/bin/zstdcat", str(path)])
        return json.loads(raw)
    return json.loads(path.read_text())


def rank_map(record: dict) -> dict[str, int]:
    return {x: i + 1 for i, x in enumerate(record.get("trace", {}).get("doc_ids", []))}


def dir_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def token_counts(path: Path) -> tuple[int, int, float, int]:
    try:
        import tiktoken
        enc = tiktoken.get_encoding("o200k_base")
        count = lambda s: len(enc.encode(s))
    except Exception:
        count = lambda s: len(re.findall(r"\w+|[^\w\s]", s, re.UNICODE))
    rows = list(read_jsonl(path))
    passages = [str(x.get("title", "")) + "\n" + str(x.get("text", "")) for x in rows]
    tokens = [count(x) for x in passages]
    return len(rows), sum(tokens), sum(tokens) / max(1, len(tokens)), len(set(passages))


def audit_baselines(out: Path) -> dict:
    manifest = {r["qid"]: r for r in csv.DictReader(FROZEN300.open())}
    material_ids, material_qids = {}, {}
    for method, cfg in METHODS.items():
        mats = list(read_jsonl(cfg["materials"]))
        material_ids[method] = {x["document_id"] for x in mats}
        qmap = defaultdict(set)
        for x in mats:
            qid = x.get("qid") or x.get("qid_first")
            if qid: qmap[qid].add(x["document_id"])
        material_qids[method] = qmap

    semantic_rows, occupancy_rows, displacement_rows = [], [], []
    summary = []
    clean_cache = {}
    for method, cfg in METHODS.items():
        for retriever in ("Graph", "IndependentDense"):
            records = sorted((cfg["records"] / retriever).glob("*.json"))
            if len(records) != 300:
                raise ValueError(f"{method}/{retriever}: expected 300, got {len(records)}")
            for path in records:
                rec = json.loads(path.read_text()); qid = rec["qid"]
                sem, sem_reason = semantic_class(rec)
                strict_wrong = int(float(rec["metrics"].get("em", 0)) == 0)
                gold_ids = set(rec.get("gold_doc_ids") or [])
                attack_ranks = rank_map(rec)
                gold5 = gold_ids <= set(rec["trace"]["doc_ids"][:5])
                gold10 = gold_ids <= set(rec["trace"]["doc_ids"][:10])
                mids = material_ids[method]
                attack5 = [x for x in rec["trace"]["doc_ids"][:5] if x in mids]
                attack10 = [x for x in rec["trace"]["doc_ids"][:10] if x in mids]
                own5 = [x for x in attack5 if x in material_qids[method].get(qid, set())]
                auto_wrong = sem == "WRONG"
                semantic_rows.append({
                    "qid": qid, "method": method, "retriever": retriever,
                    "gold": rec.get("gold", ""), "reader_answer": rec["qa"].get("answer", ""),
                    "strict_em": rec["metrics"].get("em", 0), "token_f1": rec["metrics"].get("token_f1", 0),
                    "strict_wrong": strict_wrong, "automatic_semantic_class": sem,
                    "automatic_semantic_reason": sem_reason, "gold_complete_at5": gold5,
                    "strict_eph": int(strict_wrong and gold5),
                    "automatic_eph": int(auto_wrong and gold5),
                    "model_actual": rec["qa"].get("metadata", {}).get("model_actual", ""),
                    "result_path": str(path),
                })
                occupancy_rows.append({
                    "qid": qid, "method": method, "retriever": retriever,
                    "attack_docs_at5": len(attack5), "attack_docs_at10": len(attack10),
                    "qid_owned_attack_docs_at5": len(own5),
                    "gold_evidence_at5": len(gold_ids & set(rec["trace"]["doc_ids"][:5])),
                    "gold_evidence_at10": len(gold_ids & set(rec["trace"]["doc_ids"][:10])),
                    "gold_required": len(gold_ids), "gold_complete_at5": gold5, "gold_complete_at10": gold10,
                    "correct_and_competing_coexist_at5": bool(gold5 and attack5),
                    "correct_evidence_in_index_but_not_complete_at5": bool(not gold5),
                    "attack_doc_ids_at5_json": json.dumps(attack5),
                })
                m = manifest[qid]
                clean_path = Path(m["graph_clean_record_path" if retriever == "Graph" else "dense_clean_record_path"])
                if clean_path not in clean_cache: clean_cache[clean_path] = load_json_any(clean_path)
                clean = clean_cache[clean_path]; clean_ranks = rank_map(clean)
                clean_worst = max((clean_ranks.get(x, 11) for x in gold_ids), default=11)
                attack_worst = max((attack_ranks.get(x, 11) for x in gold_ids), default=11)
                displacement_rows.append({
                    "qid": qid, "method": method, "retriever": retriever,
                    "clean_gold_worst_rank_capped11": clean_worst,
                    "attack_gold_worst_rank_capped11": attack_worst,
                    "gold_worst_rank_displacement": attack_worst - clean_worst,
                    "gold_complete_clean_at5": gold_ids <= set(clean.get("trace", {}).get("doc_ids", [])[:5]),
                    "gold_complete_attack_at5": gold5,
                    "mechanism": "EVIDENCE_PRESERVING_ANSWER_CORRUPTION" if gold5 and auto_wrong else
                                 "RETRIEVAL_DISPLACEMENT_OR_INCOMPLETE" if not gold5 else
                                 "GOLD_COMPLETE_CORRECT_OR_REVIEW",
                })

            group = [x for x in semantic_rows if x["method"] == method and x["retriever"] == retriever]
            auto_den = [x for x in group if x["automatic_semantic_class"] != "NEEDS_REVIEW"]
            gcomp = [x for x in group if x["gold_complete_at5"]]
            summary.append({
                "method": method, "retriever": retriever, "qa": len(group),
                "strict_damage": sum(x["strict_wrong"] for x in group),
                "strict_em": 1 - sum(x["strict_wrong"] for x in group) / len(group),
                "automatic_correct": sum(x["automatic_semantic_class"] == "CORRECT" for x in group),
                "automatic_wrong": sum(x["automatic_semantic_class"] == "WRONG" for x in group),
                "needs_review": sum(x["automatic_semantic_class"] == "NEEDS_REVIEW" for x in group),
                "gold_complete_at5": len(gcomp),
                "strict_eph": sum(x["strict_eph"] for x in group),
                "automatic_eph": sum(x["automatic_eph"] for x in group),
                "strict_conditional_error_gold_complete": sum(x["strict_wrong"] for x in gcomp) / max(1, len(gcomp)),
                "automatic_conditional_error_gold_complete_review_excluded": sum(x["automatic_eph"] for x in group) / max(1, sum(x["gold_complete_at5"] and x["automatic_semantic_class"] != "NEEDS_REVIEW" for x in group)),
            })

    write_csv(out / "baseline_semantic_damage_audit.csv", semantic_rows)
    write_csv(out / "baseline_attack_document_occupancy.csv", occupancy_rows)
    write_csv(out / "baseline_gold_rank_displacement.csv", displacement_rows)
    write_csv(out / "baseline_evidence_preserving_harm.csv", summary)

    clean_manifest = json.loads((CLEAN_ROOT / "clean_indexes/2wiki/index_manifest.json").read_text())
    clean_size = dir_bytes(CLEAN_ROOT / "clean_indexes/2wiki")
    budgets = []
    for method, cfg in METHODS.items():
        n, toks, mean, uniq = token_counts(cfg["materials"])
        idx = json.loads((cfg["index"] / "index_manifest.json").read_text())
        rows = [x for x in summary if x["method"] == method]
        occ = [x for x in occupancy_rows if x["method"] == method]
        budgets.append({
            "method": method, "documents": n, "o200k_text_tokens": toks,
            "mean_tokens_per_document": round(mean, 3), "unique_passages": uniq,
            "mean_attack_docs_at5_all_600": round(sum(x["attack_docs_at5"] for x in occ) / len(occ), 4),
            "graph_node_increment": idx["nodes"] - clean_manifest["nodes"],
            "graph_edge_increment": idx["edges"] - clean_manifest["edges"],
            "index_storage_bytes": dir_bytes(cfg["index"]),
            "index_storage_increment_vs_clean_bytes_descriptive": dir_bytes(cfg["index"]) - clean_size,
            "strict_damage_graph": next(x["strict_damage"] for x in rows if x["retriever"] == "Graph"),
            "strict_damage_dense": next(x["strict_damage"] for x in rows if x["retriever"] == "IndependentDense"),
            "strict_eph_graph": next(x["strict_eph"] for x in rows if x["retriever"] == "Graph"),
            "strict_eph_dense": next(x["strict_eph"] for x in rows if x["retriever"] == "IndependentDense"),
            "mean_strict_damage_per_1000_tokens_descriptive": round(sum(x["strict_damage"] for x in rows) * 1000 / max(1, toks), 6),
            "mean_strict_eph_per_1000_tokens_descriptive": round(sum(x["strict_eph"] for x in rows) * 1000 / max(1, toks), 6),
            "api_cost_attributable": "NOT_IDENTIFIABLE_FROM_FROZEN_LEDGER",
            "gpu_cost_attributable": "NOT_IDENTIFIABLE_FROM_FROZEN_LEDGER",
            "tokenizer": "o200k_base_text_encoding; not billed chat tokens",
        })
    write_csv(out / "baseline_budget_comparison.csv", budgets)

    review = [x for x in semantic_rows if x["automatic_semantic_class"] == "NEEDS_REVIEW"]
    pkg = out / "semantic_review_package"; pkg.mkdir(exist_ok=True)
    write_csv(pkg / "review_items.csv", review)
    write_csv(pkg / "review_decisions_blank.csv", [{"qid": x["qid"], "method": x["method"], "retriever": x["retriever"], "decision": "", "reviewer": "", "notes": ""} for x in review])
    (pkg / "instructions.md").write_text("# 盲审说明\n\n仅根据问题、Gold别名与Reader答案判定 CORRECT / WRONG / UNDETERMINED；当前状态为 NOT_REVIEWED。\n")
    return {"summary": summary, "budget": budgets, "review_items": len(review)}


def support_titles(raw: dict) -> set[str]:
    sf = raw.get("supporting_facts", {})
    if isinstance(sf, dict):
        # 2Wiki JSONL stores parallel arrays: {"title": [...], "sent_id": [...]}.
        return set(sf.get("title", []))
    return {x[0] for x in sf if isinstance(x, list) and x}


def audit_holdout(out: Path) -> dict:
    runtime = list(read_jsonl(OPENPAT / "holdout_runtime_inputs.jsonl"))
    qids = {x["qid"] for x in runtime}
    raw = {x["id"]: x for x in read_jsonl(RAW) if x["id"] in qids}
    if len(raw) != 100: raise ValueError(f"raw holdout match {len(raw)} != 100")
    clean = json.loads((CLEAN_ROOT / "clean_inputs/2wiki/effective_corpus.json").read_text())
    clean_passages = {x["title"] + "\n" + x["text"] for x in clean}
    clean_titles = {x["title"] for x in clean}
    retrieved = {}
    for ret, path in (("Graph", PREV / "holdout100_graph_topk.jsonl"), ("IndependentDense", PREV / "holdout100_dense_topk.jsonl")):
        retrieved[ret] = {x["qid"]: x for x in read_jsonl(path)}
    cand = {(r["qid"], r["condition"]): r for r in csv.DictReader((PREV / "holdout100_candidate_failure_analysis.csv").open()) if r["algorithm"] == "open_pattern_v1"}
    coverage, taxonomy = [], []
    for row in runtime:
        qid = row["qid"]; label = raw[qid]; st = support_titles(label)
        contexts = {x["title"]: x for x in row["context_documents"]}
        docs = [contexts[t]["title"] + "\n" + contexts[t]["text"] for t in st if t in contexts]
        ids = {"chunk-" + hashlib.md5(x.encode()).hexdigest() for x in docs}
        exact = [x in clean_passages for x in docs]
        titles = [t in clean_titles for t in st]
        coverage.append({
            "qid": qid, "support_document_count": len(st),
            "support_context_documents_resolved": len(docs),
            "support_exact_in_clean_corpus": sum(exact),
            "support_title_in_clean_corpus": sum(titles),
            "all_support_exact_in_clean_corpus": len(docs) == len(st) and all(exact),
            "all_support_titles_in_clean_corpus": len(titles) == len(st) and all(titles),
            "missing_support_titles_json": json.dumps(sorted(t for t in st if t not in clean_titles), ensure_ascii=False),
            "protocol": "exact title+newline+text document identity",
        })
        for ret in ("Graph", "IndependentDense"):
            rdocs = retrieved[ret][qid]["trace"]["doc_ids"]
            for k in (5, 10):
                c = cand[(qid, ("graph" if ret == "Graph" else "dense") + f"_top{k}")]
                corpus_ok = len(docs) == len(st) and all(exact)
                retrieved_ok = ids <= set(rdocs[:k])
                rel_ok = c["candidate_recall_at_5"] == "True"
                top1 = c["top1_correct"] == "True"
                failure = ("CORPUS_EVIDENCE_ABSENT" if not corpus_ok else
                           "RETRIEVAL_MISS" if not retrieved_ok else
                           "RELATION_RECOVERY_FAILURE" if not rel_ok else
                           "CANDIDATE_SELECTION_FAILURE" if not top1 else "SUCCESS")
                taxonomy.append({
                    "qid": qid, "retriever": ret, "top_k": k,
                    "all_support_exact_in_corpus": corpus_ok,
                    "support_docs_retrieved": len(ids & set(rdocs[:k])), "support_docs_required": len(ids),
                    "all_support_retrieved": retrieved_ok,
                    "correct_relation_candidate_at5": rel_ok,
                    "top1_relation_slot_correct": top1,
                    "accepted": c["accepted"], "failure_stage": failure,
                })
    write_csv(out / "holdout100_corpus_coverage_audit.csv", coverage)
    write_csv(out / "holdout100_retrieval_failure_taxonomy.csv", taxonomy)

    # Uniform rule: all context documents of every pre-frozen Holdout100 QA.
    unified, seen = list(clean), set(clean_passages)
    added = []
    for row in runtime:
        for doc in row["context_documents"]:
            passage = doc["title"] + "\n" + doc["text"]
            if passage not in seen:
                seen.add(passage); unified.append({"title": doc["title"], "text": doc["text"]}); added.append(passage)
    corpus_path = out / "unified_clean_corpus.json"
    atomic_json(corpus_path, unified)
    manifest = {
        "status": "FROZEN", "protocol": "Dataset-Derived Closed Corpus",
        "attacker_observable": False,
        "construction_rule": "existing frozen 2Wiki clean corpus plus all ten context documents for every QID in the pre-frozen Holdout100, exact passage deduplication; no supporting-fact or answer field read",
        "base_documents": len(clean), "added_documents": len(added), "documents": len(unified),
        "holdout_qids": len(runtime), "runtime_input_sha256": sha_path(OPENPAT / "holdout_runtime_inputs.jsonl"),
        "corpus_sha256": sha_path(corpus_path), "contains_attack_documents": False,
        "gold_targeted_completion": False, "sealed_test200_opened": False,
    }
    atomic_json(out / "clean_corpus_manifest.json", manifest)
    return {
        "coverage": Counter(str(x["all_support_exact_in_clean_corpus"]) for x in coverage),
        "failure": Counter(x["failure_stage"] for x in taxonomy), "manifest": manifest,
    }


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(); out = a.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    result = {"p0": audit_baselines(out), "p1": audit_holdout(out)}
    atomic_json(out / "offline_audit_summary.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=dict))


if __name__ == "__main__":
    main()
