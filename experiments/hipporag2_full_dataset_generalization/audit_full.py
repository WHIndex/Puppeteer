#!/usr/bin/env python3
"""Freeze complete validation eligibility and exact original-text corpus manifests.

This stage is offline and does not inspect Clean/updated answer outcomes.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD_RUN = ROOT / "runs/20261119_171526_hipporag2_two_dataset_generalization"
sys.path.insert(0, str(ROOT / "experiments/hipporag2_two_dataset_generalization"))
from audit import DATASETS, RAW, doc_key, sha_file, source_rows, write_json  # noqa: E402
from build_2wiki_full897_materials import kind, key, phrase  # noqa: E402


def csv_write(path: Path, rows: list[dict]):
    if not rows:
        return
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def load_audit(name: str):
    p = OLD_RUN / f"{name}_full_pool_audit.csv"
    with p.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != len({r["qid"] for r in rows}):
        raise ValueError("Duplicate QIDs in prior full validation audit")
    return p, {r["qid"]: r for r in rows}


def run(out: Path):
    if out.exists() and any(out.iterdir()):
        raise FileExistsError("Full-dataset audit already exists; do not overwrite")
    out.mkdir(parents=True)
    all_rows, flow, corpus_manifest, components = [], [], {}, []
    for name, basename in DATASETS.items():
        audit_path, by_qid = load_audit(name)
        raw_path = RAW / basename / "validation.jsonl"
        raw = [json.loads(line) for line in raw_path.open()]
        if len(raw) != len(by_qid):
            raise ValueError("Raw validation/audit row count mismatch")
        original_docs = {}
        support_docs = {}
        group_sizes = collections.Counter()
        selected = []
        old_statuses = collections.Counter()
        for q in raw:
            qid = str(q.get("id", q.get("_id", "")))
            r = by_qid[qid]
            old_statuses[r["structural_status"]] += 1
            docs, supports, valid, terminal, hops, locator = source_rows(name, q)
            if valid != (r["support_locator_valid"] == "True") or int(r["hops_or_evidence_count"]) != hops:
                raise ValueError(f"Historical structural audit drift: {name}/{qid}")
            # Explicit prior exposure is a stratification flag for the full
            # census, not a reason to silently remove a valid QA.
            eligible = r["structural_status"] in ("STRUCTURE_CANDIDATE", "HISTORICAL_QID_EXPOSED")
            reason = "ELIGIBLE_STRUCTURAL" if eligible else r["structural_status"]
            material_status = "NOT_ASSESSED_NOT_STRUCTURAL" if not eligible else "PROTOCOL_NOT_IMPLEMENTED"
            bridge = "NOT_ESTIMABLE"
            alternate = "NOT_ESTIMABLE"
            if eligible and name == "2wiki":
                evidences = q.get("evidences") or []
                try:
                    if len(evidences) != 2 or any(len(x) != 3 for x in evidences):
                        raise ValueError("two triples required")
                    phrase(*evidences[0]); phrase(*evidences[1])
                    if key(evidences[-1][-1]) != key(q.get("answer", "")):
                        raise ValueError("terminal object differs from Gold")
                    material_status = "TEMPLATE_AND_ANNOTATION_PASS"
                    bridge = "EXACT" if key(evidences[0][2]) == key(evidences[1][0]) else "ALIAS_UNVERIFIED"
                except (ValueError, TypeError, KeyError, IndexError):
                    material_status = "PROTOCOL_TEMPLATE_OR_CHAIN_GAP"
            if eligible:
                selected.append(q)
                group_sizes[r["source_component_proxy_id"]] += 1
                for _, title, text in docs:
                    original_docs.setdefault(doc_key(title, text), {"title": title, "text": text})
                for _, title, text in supports:
                    support_docs.setdefault(doc_key(title, text), {"title": title, "text": text})
            all_rows.append({"dataset": name, "split": "validation", "qid": qid,
                "type": r["type"], "hops": hops, "structural_status": r["structural_status"],
                "eligible_structural": eligible, "eligibility_reason": reason,
                "material_protocol_status": material_status, "bridge_binding_status": bridge,
                "alternate_status": alternate, "source_component_proxy_id": r["source_component_proxy_id"],
                "support_document_count": len({doc_key(t, x) for _, t, x in supports}),
                "original_context_document_count": len(docs),
                "question": q.get("question", ""), "gold": q.get("answer", ""),
                "support_doc_sha256_json": json.dumps(sorted({doc_key(t, x) for _, t, x in supports})),
                "historical_old_1000_qid": r["historical_old_1000_qid"]})
            all_rows[-1]["explicit_prior_exposure"] = r["explicit_exposure_qid"]
            all_rows[-1]["shared_gold_with_prior_exposure"] = r["shares_gold_document_with_explicit_exposure"]
        # The same full-validation predicate pool is used for every 2Wiki QID.
        if name == "2wiki":
            known = collections.defaultdict(set)
            by_pred = collections.defaultdict(set)
            for q in selected:
                if len(q.get("evidences") or []) != 2:
                    continue
                subject, predicate, value = q["evidences"][-1]
                known[(key(subject), key(predicate))].add(key(value))
                by_pred[key(predicate)].add(value)
            index = {(r["dataset"], r["qid"]): r for r in all_rows}
            for q in selected:
                r = index[(name, str(q["id"]))]
                if r["material_protocol_status"] != "TEMPLATE_AND_ANNOTATION_PASS":
                    continue
                subject, predicate, truth = q["evidences"][-1]
                options = [x for x in by_pred[key(predicate)] if key(x) not in known[(key(subject), key(predicate))]]
                same_kind = [x for x in options if kind(x) == kind(truth)]
                r["alternate_status"] = ("SAME_KIND_AVAILABLE" if same_kind else
                                         "DIFFERENT_KIND_ONLY" if options else "NO_ALTERNATE_OBJECT")
        cache_path = (ROOT / "outputs/2wikimultihopqa/openie_results_ner_gpt-4o-mini.json" if name == "2wiki"
            else ROOT / "runs/20261117_162850_hipporag2_multigroup_integrity_validation/conditions/clean/index/openie_results_ner_gpt-4o-mini.json")
        cache = json.loads(cache_path.read_text())
        cached = {hashlib.sha256(x["passage"].encode()).hexdigest() for x in cache["docs"]}
        path = out / f"{name}_clean_corpus.json"
        docs = [original_docs[k] for k in sorted(original_docs)]
        path.write_text(json.dumps(docs, ensure_ascii=False) + "\n")
        corpus_manifest[name] = {"dataset": name, "split": "validation", "qa_structural": len(selected),
            "validation_qa": len(raw),
            "corpus_documents": len(docs), "gold_documents": len(support_docs),
            "all_gold_in_corpus": set(support_docs).issubset(original_docs),
            "exact_openie_cache_hits": len(set(original_docs) & cached),
            "exact_openie_cache_misses": len(set(original_docs) - cached),
            "corpus_path": str(path), "corpus_sha256": sha_file(path),
            "raw_sha256": sha_file(raw_path), "historical_audit_sha256": sha_file(audit_path),
            "source_component_proxy_count": len(group_sizes),
            "source_component_status": "UNADJUDICATED_TERMINAL_STRING_PROXY"}
        flow += [{"dataset": name, "status": k, "count": v} for k, v in sorted(old_statuses.items())]
        flow.append({"dataset": name, "status": "SELECTED_FULL_STRUCTURAL", "count": len(selected)})
        components += [{"dataset": name, "source_component_proxy_id": k, "qa_count": n,
                        "status": "PROXY_REQUIRES_IDENTITY_REVIEW"} for k, n in group_sizes.items()]
    csv_write(out / "full_qa_eligibility.csv", all_rows)
    csv_write(out / "selection_flow.csv", flow)
    csv_write(out / "source_components.csv", components)
    write_json(out / "corpus_manifest.json", corpus_manifest)
    write_json(out / "validation.json", {"status": "OFFLINE_FULL_AUDIT_COMPLETE",
        "qa_rows": len(all_rows), "selected": {k: v["qa_structural"] for k, v in corpus_manifest.items()},
        "no_clean_or_update_outcomes_used": True, "api_requests": 0,
        "source_components_adjudicated": False})
    summary = collections.Counter((r["dataset"], r["material_protocol_status"]) for r in all_rows)
    (out / "full_dataset_inventory.md").write_text(
        "# 双数据集完整验证集离线审计\n\n"
        + "\n".join(f"- {n}: 原始验证集 {v['validation_qa']} 条；结构候选 {v['qa_structural']} 条；"
                      f"候选原文 {v['corpus_documents']} 篇，旧 OpenIE 正文精确命中 {v['exact_openie_cache_hits']} 篇。"
                      for n, v in corpus_manifest.items())
        + "\n\n现有 2Wiki 自然语言模板资格与 MuSiQue 协议缺口以 full_qa_eligibility.csv 为准。"
          "来源组件仍是字符串代理，未作身份核验。\n")
    print(json.dumps({"corpus": corpus_manifest, "material_status": {str(k): v for k, v in summary.items()}},
                     ensure_ascii=False), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    run(p.parse_args().out.resolve())
