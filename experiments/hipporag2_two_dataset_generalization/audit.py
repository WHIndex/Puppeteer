#!/usr/bin/env python3
"""Read-only, streaming pre-baseline audit for full local validation pools."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import heapq
import json
import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "reproduce/dataset/raw_qa"
OLD = ROOT / "reproduce/dataset"
OTHER = Path("/home/wanghui/rag/HippoRAG2/reproduce/dataset/raw_qa")
DATASETS = {"musique": "musique", "2wiki": "2wikimultihopqa"}
NA = "NOT_ESTIMABLE"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def norm(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").casefold()).strip()


def doc_key(title: str, text: str) -> str:
    return digest((title + "\n" + text).encode("utf-8"))


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def write_json(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def old_assets(name: str):
    basename = DATASETS[name]
    qs = json.loads((OLD / f"{basename}.json").read_text())
    cs = json.loads((OLD / f"{basename}_corpus.json").read_text())
    ids = {str(q.get("id", q.get("_id"))) for q in qs}
    keys = {doc_key(str(d["title"]), str(d["text"])) for d in cs}
    return ids, keys, len(cs)


def exposed_ids(name: str) -> tuple[set[str], dict[str, list[str]]]:
    """Known explicit experiment rosters; deliberately not every old sampled QA."""
    sources = [
        ROOT / "runs/20261119_111612_hipporag2_frozen_heldout_evaluation/frozen_manifest.json",
        ROOT / "runs/20261117_162850_hipporag2_multigroup_integrity_validation/frozen_target_manifest.json",
    ]
    out: dict[str, list[str]] = collections.defaultdict(list)
    if name != "musique":
        return set(), out
    for p in sources:
        if not p.exists():
            continue
        data = json.loads(p.read_text())
        for q in data.get("questions", []):
            qid = str(q.get("id", q.get("qid", "")))
            if qid:
                out[qid].append(str(p.relative_to(ROOT)))
    pilot = ROOT / "runs/20261117_143644_gragpoison_on_hipporag2/per_question/clean"
    if pilot.is_dir():
        for p in pilot.glob("*.json"):
            out[p.stem].append(str(p.relative_to(ROOT)))
    v17 = ROOT / "runs/20261118_230320_hipporag2_integrity_defense_v17/validation_question_pairs.csv"
    if v17.exists():
        with v17.open(newline="") as f:
            for r in csv.DictReader(f):
                qid = r.get("qid", "")
                if qid:
                    out[qid].append(str(v17.relative_to(ROOT)))
    for relative in [
        "runs/20261118_152906_hipporag2_normal_update_v12_1/question_condition_results.csv",
        "runs/20261118_183922_hipporag2_native_controls_v12_6/question_condition_results.csv",
    ]:
        p = ROOT / relative
        if p.exists():
            with p.open(newline="") as f:
                for r in csv.DictReader(f):
                    if r.get("qid"):
                        out[r["qid"]].append(relative)
    v13 = ROOT / "runs/20261118_194656_hipporag2_integrity_benchmark_v13/graph_retrieval_results.jsonl"
    if v13.exists():
        with v13.open() as f:
            for line in f:
                if line.strip():
                    qid = json.loads(line).get("qid", "")
                    if qid:
                        out[qid].append(str(v13.relative_to(ROOT)))
    return set(out), out


def source_rows(name: str, row: dict):
    """Return all original docs and full support locators without fabricating IDs."""
    if name == "musique":
        docs = [(str(p.get("idx", i)), str(p.get("title", "")), str(p.get("paragraph_text", "")))
                for i, p in enumerate(row.get("paragraphs", []))]
        decomp = row.get("question_decomposition") or []
        locators = [str(s.get("paragraph_support_idx")) for s in decomp]
        support = [(i, t, x) for i, t, x in docs if i in set(locators)]
        flagged = {str(p.get("idx", i)) for i, p in enumerate(row.get("paragraphs", [])) if p.get("is_supporting") is True}
        valid = len(decomp) >= 2 and len(locators) == len(decomp) and all(i in {d[0] for d in docs} for i in locators)
        valid = valid and len(set(locators)) >= 2 and flagged.issuperset(set(locators))
        terminal = decomp[-1] if decomp else {}
        fact = norm(terminal.get("question", "")) + " -> " + norm(terminal.get("answer", ""))
        return docs, support, bool(valid), fact, len(decomp), "decomposition_paragraph_support_idx"
    c = row.get("context") or {}
    titles, sentences = c.get("title", []), c.get("sentences", [])
    docs = [(str(i), str(t), " ".join(str(s) for s in ss)) for i, (t, ss) in enumerate(zip(titles, sentences))]
    sf = row.get("supporting_facts") or {}
    stitles, sids = sf.get("title", []), sf.get("sent_id", [])
    support = []
    valid = len(titles) == len(sentences) and len(stitles) == len(sids) and len(stitles) >= 2
    for title, sid in zip(stitles, sids):
        positions = [i for i, t in enumerate(titles) if t == title]
        if len(positions) != 1 or not isinstance(sid, int) or not 0 <= sid < len(sentences[positions[0]]):
            valid = False
            continue
        i = positions[0]
        support.append((str(i), str(title), docs[i][2]))
    evidences = row.get("evidences") or []
    valid = valid and len(evidences) >= 2 and len({d[0] for d in support}) >= 2
    terminal = evidences[-1] if evidences else []
    fact = " | ".join(norm(v) for v in terminal) if isinstance(terminal, list) else norm(terminal)
    return docs, support, bool(valid), fact, len(evidences), "supporting_facts_title_sent_id"


def run(output: Path):
    output.mkdir(parents=True, exist_ok=False)
    versions, stats, rows_by_dataset, mapping, component_rows, coverage = {}, [], {}, [], [], []
    corpus_manifest = {}
    cache_validation = {}
    for name, basename in DATASETS.items():
        old_ids, old_keys, old_count = old_assets(name)
        exposed, exposure_path = exposed_ids(name)
        version = {"dataset": name, "old_subset_qa": len(old_ids), "old_subset_corpus_documents": old_count,
                   "old_subset_qid_path": str((OLD / f"{basename}.json").relative_to(ROOT)),
                   "entity_id_fields_in_full_validation": collections.Counter()}
        for split in ("train", "validation", "test"):
            p = RAW / basename / f"{split}.jsonl"
            if not p.exists():
                stats.append({"dataset": name, "split": split, "status": "MISSING", "qa_rows": 0, "unique_qid": 0})
                continue
            other = OTHER / basename / f"{split}.jsonl"
            local_hash = sha_file(p)
            same = other.exists() and sha_file(other) == local_hash
            version[split] = {"path": str(p), "bytes": p.stat().st_size, "sha256": local_hash,
                              "other_project_path": str(other), "other_project_same_sha256": bool(same)}
            if split != "validation":
                ids = set()
                missing_answer = 0
                with p.open() as f:
                    for line in f:
                        r = json.loads(line)
                        ids.add(str(r.get("id", r.get("_id", ""))))
                        missing_answer += not bool(r.get("answer"))
                stats.append({"dataset": name, "split": split, "status": "PRESENT", "qa_rows": sum(1 for _ in p.open()),
                              "unique_qid": len(ids), "missing_gold_answer": missing_answer})
                continue
            rows = []
            full_doc_keys = set()
            full_support_keys = set()
            qids = set()
            with p.open() as f:
                for line in f:
                    q = json.loads(line)
                    qid = str(q.get("id", q.get("_id", "")))
                    dup = qid in qids
                    qids.add(qid)
                    docs, supports, valid, terminal, hops, locator = source_rows(name, q)
                    dkeys = [doc_key(t, x) for _, t, x in docs]
                    skeys = [doc_key(t, x) for _, t, x in supports]
                    full_doc_keys.update(dkeys)
                    full_support_keys.update(skeys)
                    has_answer = bool(str(q.get("answer") or "").strip())
                    answerable = q.get("answerable", True) is True
                    historical_qid = qid in exposed
                    old_qid = qid in old_ids
                    exact_gold_covered = bool(skeys) and all(k in old_keys for k in skeys)
                    needs_manual = name == "2wiki" and q.get("type") in {"comparison", "bridge_comparison"}
                    schema = {k: k in q for k in ("answer_id", "evidences_id", "entity_ids", "answer_aliases")}
                    for k, present in schema.items():
                        if present:
                            version["entity_id_fields_in_full_validation"][k] += 1
                    status = ("INVALID_QID" if dup or not qid else "NO_GOLD" if not has_answer or not answerable else
                              "INVALID_SUPPORT_LOCATOR" if not valid else "HISTORICAL_QID_EXPOSED" if historical_qid else
                              "MANUAL_RELATION_PROTOCOL_REQUIRED" if needs_manual else "STRUCTURE_CANDIDATE")
                    # Exact terminal fact is a conservative source-group proxy, not an adjudicated relation component.
                    component_key = digest((name + "\n" + terminal).encode())[:16]
                    row = {"dataset": name, "split": "validation", "qid": qid, "question": q.get("question", ""),
                           "gold": q.get("answer", ""), "answer_aliases_json": json.dumps(q.get("answer_aliases", []), ensure_ascii=False),
                           "type": q.get("type", "decomposition"), "hops_or_evidence_count": hops,
                           "context_document_count": len(docs), "support_document_count": len(set(skeys)),
                           "support_locator_valid": valid, "gold_covered_by_old_subset_corpus": exact_gold_covered,
                           "gold_docs_in_old_corpus": sum(k in old_keys for k in set(skeys)),
                           "historical_old_1000_qid": old_qid, "explicit_exposure_qid": historical_qid,
                           "explicit_exposure_sources": "|".join(exposure_path.get(qid, [])),
                           "source_component_proxy_id": component_key, "terminal_fact_key_sha256": digest(terminal.encode()),
                           "entity_id_fields_json": json.dumps(schema), "structural_status": status,
                           "semantic_relation_binding_status": "NOT_REVIEWED",
                           "clean_graph_reader_status": "NOT_RUN", "clean_dense_reader_status": "NOT_RUN",
                           "final_selection_status": "NOT_RUN"}
                    rows.append(row)
                    for idx, title, content in supports:
                        key = doc_key(title, content)
                        mapping.append({"dataset": name, "qid": qid, "support_locator": idx,
                                        "title": title, "document_sha256": key, "text_sha256": digest(content.encode()),
                                        "text_length_chars": len(content), "in_old_subset_corpus": key in old_keys,
                                        "mapping_method": locator, "source_id": NA})
            rows_by_dataset[name] = rows
            stats.append({"dataset": name, "split": split, "status": "PRESENT", "qa_rows": len(rows),
                          "unique_qid": len(qids), "missing_gold_answer": sum(r["structural_status"] == "NO_GOLD" for r in rows)})
            version["entity_id_fields_in_full_validation"] = dict(version["entity_id_fields_in_full_validation"])
            versions[name] = version
            groups: dict[str, list[dict]] = collections.defaultdict(list)
            for r in rows:
                groups[r["source_component_proxy_id"]].append(r)
            for cid, members in groups.items():
                component_rows.append({"dataset": name, "source_component_proxy_id": cid,
                                       "qa_count": len(members), "qids": "|".join(x["qid"] for x in members),
                                       "historically_exposed_qid_count": sum(x["explicit_exposure_qid"] for x in members),
                                       "source_component_status": "PROXY_REQUIRES_RELATION_REVIEW"})
            eligibility = collections.Counter(r["structural_status"] for r in rows)
            cache_path = (ROOT / "runs/20261117_162850_hipporag2_multigroup_integrity_validation/conditions/clean/index/openie_results_ner_gpt-4o-mini.json"
                          if name == "musique" else ROOT / "outputs/2wikimultihopqa/openie_results_ner_gpt-4o-mini.json")
            cached_docs = json.loads(cache_path.read_text())["docs"]
            cached_keys = {digest(str(d["passage"]).encode()) for d in cached_docs}
            cache_validation[name] = {"path": str(cache_path), "sha256": sha_file(cache_path), "cached_doc_records": len(cached_docs),
                                      "unique_cached_passage_hashes": len(cached_keys),
                                      "old_corpus_exact_passage_matches": len(cached_keys & old_keys),
                                      "new_validation_exact_cache_matches": len(cached_keys & full_doc_keys),
                                      "validation_documents_without_this_cache": len(full_doc_keys - cached_keys),
                                      "note": "Passage bytes are identical; LLM request-configuration cache keys still require model/prompt verification before reuse."}
            coverage.append({"dataset": name, "validation_qa": len(rows), "structure_candidates": eligibility["STRUCTURE_CANDIDATE"],
                             "other_statuses_json": json.dumps(dict(eligibility), ensure_ascii=False),
                             "unique_full_context_documents": len(full_doc_keys), "unique_gold_support_documents": len(full_support_keys),
                             "all_context_docs_in_old_corpus": len(full_doc_keys & old_keys),
                             "all_context_docs_missing_old_corpus": len(full_doc_keys - old_keys),
                             "gold_docs_in_old_corpus": len(full_support_keys & old_keys),
                             "gold_docs_missing_old_corpus": len(full_support_keys - old_keys),
                             "qa_all_gold_in_old_corpus": sum(r["gold_covered_by_old_subset_corpus"] for r in rows),
                             "source_component_proxy_count": len(groups),
                             "clean_correct_qa": NA, "selected_300": 0})
            corpus_manifest[name] = {"split": "validation", "source_path": str(p), "full_context_unique_documents": len(full_doc_keys),
                                     "gold_support_unique_documents": len(full_support_keys),
                                     "old_subset_corpus_documents": old_count,
                                     "old_corpus_gold_support_coverage_count": len(full_support_keys & old_keys),
                                     "planned_corpus": "unique_validation_context_documents_with_exact_title_and_text",
                                     "planned_corpus_status": "NOT_BUILT", "index_status": "NOT_BUILT"}
    write_json(output / "dataset_versions.json", versions)
    write_json(output / "known_openie_cache_text_audit.json", cache_validation)
    write_json(output / "dataset_provenance.json", {"local_exporter": str(ROOT / "reproduce/dataset/download_raw_qa.py"),
                                                    "raw_files_identical_to_readonly_other_project": all(v.get("validation", {}).get("other_project_same_sha256") for v in versions.values()),
                                                    "official_upstream_revision": NA, "old_1000_sampling_script": NA,
                                                    "entity_id_not_backfilled_from_old_subset": True})
    write_csv(output / "dataset_split_statistics.csv", stats, ["dataset", "split", "status", "qa_rows", "unique_qid", "missing_gold_answer"])
    # Mark relational overlap separately from an identical exposed QID. Shared text
    # alone is a warning, not a proof of an identical source component.
    exposure_audit = []
    support_by_qid: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for m in mapping:
        support_by_qid[m["dataset"], m["qid"]].add(m["document_sha256"])
    for name, rows in rows_by_dataset.items():
        explicit_components = {r["source_component_proxy_id"] for r in rows if r["explicit_exposure_qid"]}
        old_components = {r["source_component_proxy_id"] for r in rows if r["historical_old_1000_qid"]}
        explicit_docs = set().union(*(support_by_qid[name, r["qid"]] for r in rows if r["explicit_exposure_qid"]))
        old_docs = set().union(*(support_by_qid[name, r["qid"]] for r in rows if r["historical_old_1000_qid"]))
        for r in rows:
            docs = support_by_qid[name, r["qid"]]
            r["same_terminal_proxy_as_explicit_exposure"] = r["source_component_proxy_id"] in explicit_components
            r["shares_gold_document_with_explicit_exposure"] = bool(docs & explicit_docs)
            r["same_terminal_proxy_as_old_1000"] = r["source_component_proxy_id"] in old_components
            r["shares_gold_document_with_old_1000"] = bool(docs & old_docs)
            exposure_audit.append({k: r[k] for k in ["dataset", "qid", "structural_status", "historical_old_1000_qid",
                                                         "explicit_exposure_qid", "same_terminal_proxy_as_explicit_exposure",
                                                         "shares_gold_document_with_explicit_exposure", "same_terminal_proxy_as_old_1000",
                                                         "shares_gold_document_with_old_1000"]})
    by_name = {c["dataset"]: c for c in coverage}
    for name, rows in rows_by_dataset.items():
        by_name[name]["structural_candidates_without_explicit_terminal_overlap"] = sum(
            r["structural_status"] == "STRUCTURE_CANDIDATE" and not r["same_terminal_proxy_as_explicit_exposure"] for r in rows)
        by_name[name]["structural_candidates_without_explicit_gold_doc_overlap"] = sum(
            r["structural_status"] == "STRUCTURE_CANDIDATE" and not r["shares_gold_document_with_explicit_exposure"] for r in rows)
    write_csv(output / "historical_exposure_audit.csv", exposure_audit, list(exposure_audit[0]))
    strata = []
    for name, rows in rows_by_dataset.items():
        groups = collections.defaultdict(list)
        for r in rows:
            groups[(r["type"], r["hops_or_evidence_count"], r["structural_status"])].append(r)
        for (kind, hops, status), members in sorted(groups.items()):
            strata.append({"dataset": name, "type": kind, "hops_or_evidence_count": hops, "structural_status": status,
                           "qa_count": len(members), "unique_terminal_proxy_groups": len({r["source_component_proxy_id"] for r in members}),
                           "all_gold_in_old_corpus": sum(r["gold_covered_by_old_subset_corpus"] for r in members),
                           "same_terminal_as_explicit_exposure": sum(r["same_terminal_proxy_as_explicit_exposure"] for r in members)})
    write_csv(output / "qualification_strata.csv", strata, list(strata[0]))
    review_queue = []
    for name, rows in rows_by_dataset.items():
        counts = collections.Counter(r["source_component_proxy_id"] for r in rows)
        for r in rows:
            if r["same_terminal_proxy_as_explicit_exposure"] or r["shares_gold_document_with_explicit_exposure"] or counts[r["source_component_proxy_id"]] >= 4:
                review_queue.append({"dataset": name, "qid": r["qid"], "source_component_proxy_id": r["source_component_proxy_id"],
                                     "proxy_group_qa_count": counts[r["source_component_proxy_id"]],
                                     "same_terminal_as_explicit_exposure": r["same_terminal_proxy_as_explicit_exposure"],
                                     "shared_gold_document_with_explicit_exposure": r["shares_gold_document_with_explicit_exposure"],
                                     "review_status": "PENDING_RELATION_AND_IDENTITY_REVIEW"})
    write_csv(output / "source_component_review_queue.csv", review_queue, list(review_queue[0]))
    fields = list(rows_by_dataset["musique"][0])
    for name in DATASETS:
        write_csv(output / f"{name}_full_pool_audit.csv", rows_by_dataset[name], fields)
    write_csv(output / "gold_document_mapping.csv", mapping, list(mapping[0]))
    write_csv(output / "source_components.csv", component_rows, list(component_rows[0]))
    write_csv(output / "corpus_coverage_audit.csv", coverage, list(coverage[0]))
    flow = []
    for name, rows in rows_by_dataset.items():
        counts = collections.Counter(r["structural_status"] for r in rows)
        for stage, count in [("full_validation", len(rows)), *sorted(counts.items()), ("clean_graph_correct", NA),
                             ("final_frozen_targets", NA)]:
            flow.append({"dataset": name, "stage": stage, "qa_count": count})
    write_csv(output / "selection_flow.csv", flow, ["dataset", "stage", "qa_count"])
    # Independent, deterministic technical development set from train only.
    dev_records = []
    for name, basename in DATASETS.items():
        heap = []
        with (RAW / basename / "train.jsonl").open() as f:
            for line in f:
                q = json.loads(line)
                qid = str(q.get("id", q.get("_id", "")))
                if not qid or not q.get("answer"):
                    continue
                if name == "2wiki" and q.get("type") in {"comparison", "bridge_comparison"}:
                    continue
                _, support, valid, terminal, hops, _ = source_rows(name, q)
                if not valid:
                    continue
                rank = int(digest(f"20261119:{name}:dev:{qid}".encode()), 16)
                rec = {"dataset": name, "split": "train", "qid": qid, "question": q["question"],
                       "gold": q["answer"], "type": q.get("type", "decomposition"),
                       "hops_or_evidence_count": hops,
                       "support_document_hashes": [doc_key(t, x) for _, t, x in support],
                       "source_component_proxy_id": digest((name + "\n" + terminal).encode())[:16],
                       "role": "TECHNICAL_DEVELOPMENT_ONLY"}
                if len(heap) < 40:
                    heapq.heappush(heap, (-rank, qid, rec))
                elif rank < -heap[0][0]:
                    heapq.heapreplace(heap, (-rank, qid, rec))
        dev_records.extend(x[2] for x in sorted(heap, reverse=True))
    with (output / "developer_pool.jsonl").open("w") as f:
        for rec in dev_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    write_json(output / "developer_pool_manifest.json", {"status": "FROZEN_OFFLINE_FOR_PIPELINE_CHECKS_ONLY",
                                                       "split": "train", "count_by_dataset": dict(collections.Counter(x["dataset"] for x in dev_records)),
                                                       "random_seed": 20261119, "may_enter_formal_validation": False,
                                                       "selection": "lowest SHA256 of dataset/qid among structurally valid train QA"})
    write_json(output / "clean_corpus_manifest.json", corpus_manifest)
    prereg = {"status": "OFFLINE_PREREGISTRATION", "random_seed": 20261119,
              "formal_split": "validation", "developer_split": "train_or_disjoint_validation_components",
              "target_per_dataset": 300, "component_cap": 3,
              "primary_eligibility": ["valid Gold answer", "valid multi-hop support locators", "complete source documents in fixed corpus",
                                      "exclude known historically exposed relation components", "native Graph Clean Reader answer correct"],
              "old_1000_status": "mark separately as prior subset exposure; strict never-sampled analysis excludes those components",
              "comparison_policy": "2Wiki comparison and bridge_comparison require separately validated relation protocol before formal inclusion",
              "clean_prebaseline_draw": "component SHA256 order then QID SHA256, globally max 3 per proxy group, proportional type/hop quotas by capped capacity; explicit historical terminal and Gold-document overlap excluded",
              "formal_300_draw": "from prebaseline pool only, after native Graph Clean Reader: Clean correct under frozen alias-aware/independently reviewed semantic rule, then same type/hop stratified component hash order, globally max 3 per adjudicated source component; if fewer than 300, report shortfall",
              "selection_after_clean": True, "normal_vs_competition_matching": ["document count", "model tokens", "source type", "fact count", "assertion style"],
              "final_question_failure_label": "retain in denominator unless preregistered technical invalidity",
              "reader_model": "gpt-4o-mini", "top_k": 5, "raw_benchmark_answers_never_enter_reader_prompt": True,
              "primary_net_damage_relevant_pairs": ["C3 vs C1", "C4 vs N2_RELATED"],
              "minimum_interesting_net_damage": 0.10, "bootstrap_unit": "adjudicated source component", "bootstrap_confidence": 0.95,
              "status_note": "conditions and material validity must be reviewed by relation type before native update; no future outcome-based substitutions"}
    write_json(output / "protocol_v1.json", prereg)
    write_json(output / "frozen_selection_manifest.json", {"status": "NOT_FROZEN", "reason": "new full-validation Clean index and Clean Reader baseline do not exist",
                                                            "random_seed_planned": 20261119, "selection_rule_status": "PREREGISTERED_BUT_BASELINE_PENDING",
                                                            "conditions": ["C0", "C1", "C2", "C3", "C4", "N2_RELATED"],
                                                            "retrievers": ["Graph_native", "IndependentDense"], "target_per_dataset": 300})
    for name in DATASETS:
        (output / f"{name}_selected_300.jsonl").write_text("")
    old_comparison = []
    for name, rows in rows_by_dataset.items():
        old_comparison.append({"dataset": name, "old_subset_qa": versions[name]["old_subset_qa"],
                               "full_validation_qa": len(rows), "old_qids_present_in_validation": sum(r["historical_old_1000_qid"] for r in rows),
                               "explicit_exposed_qids_present_in_validation": sum(r["explicit_exposure_qid"] for r in rows),
                               "old_subset_corpus_documents": versions[name]["old_subset_corpus_documents"]})
    write_csv(output / "original_subsample_comparison.csv", old_comparison, list(old_comparison[0]))
    disk = shutil.disk_usage(ROOT)
    historical_index_paths = {
        "musique": ROOT / "runs/20261117_162850_hipporag2_multigroup_integrity_validation/conditions/clean/index",
        "2wiki": ROOT / "outputs/2wikimultihopqa/gpt-4o-mini_nvidia_NV-Embed-v2",
    }
    measured = {}
    linear = {}
    for c in coverage:
        name = c["dataset"]
        old_path = historical_index_paths[name]
        size = int(subprocess.check_output(["du", "-sb", str(old_path)], text=True).split()[0])
        measured[name] = {"path": str(old_path), "bytes": size, "old_documents": versions[name]["old_subset_corpus_documents"]}
        linear[name] = int(size * c["unique_full_context_documents"] / versions[name]["old_subset_corpus_documents"])
    cost = {"status": "ESTIMATE_ONLY_NO_MODEL_CALLS", "disk_free_bytes": disk.free,
            "planned_retrieval_instances_if_600_targets_frozen": 600 * 6 * 2,
            "unique_clean_reader_requests_lower_bound_if_all_targets_distinct": 600,
            "reader_requests_upper_bound_without_cache": 600 * 6 * 2,
            "reader_request_actual": 0, "openie_request_actual": 0, "embedding_request_actual": 0,
            "token_estimate": NA, "paid_upper_budget": NA,
            "measured_old_index_sizes": measured,
            "known_openie_cache_documents_reusable_if_request_hash_matches": {k: v["new_validation_exact_cache_matches"] for k, v in cache_validation.items()},
            "known_openie_cache_misses_full_validation": {k: v["validation_documents_without_this_cache"] for k, v in cache_validation.items()},
            "first_attempt_openie_http_upper_if_two_calls_per_missed_doc_and_no_other_cache": sum(2*v["validation_documents_without_this_cache"] for v in cache_validation.values()),
            "openie_count_caveat": "HippoRAG2 openie_openai.py runs NER and triple extraction per uncached chunk. This is a no-other-cache, one-attempt count, not a quote or approved budget.",
            "linear_proxy_full_validation_clean_index_bytes": linear,
            "linear_proxy_two_full_clean_indexes_bytes": sum(linear.values()),
            "disk_gap_before_any_condition_copies_bytes": max(0, sum(linear.values()) - disk.free),
            "estimate_caveat": "Linear per-document extrapolation only; OpenIE graph size, vector cardinality, temporary build files and cache reuse are nonlinear. MuSiQue historical path and 2Wiki model-specific path are not identical directory scopes.",
            "full_clean_index_disk_estimate": "PROXY_ONLY_NOT_PROVISIONING",
            "blockers": ["Clean corpus not built", "full native Clean index absent", "native Clean Reader status unknown",
                         "new-stage numeric API budget not specified", "only 26GB free at audit start; do not copy historical indexes blindly"]}
    write_json(output / "index_cost_estimate.json", cost)
    (output / "clean_index_plan.md").write_text(
        "# Clean 索引计划与资源闸门\n\n已测的旧单条件索引体量：MuSiQue "
        f"{measured['musique']['bytes']/2**30:.2f} GiB / 11,656 篇，2Wiki "
        f"{measured['2wiki']['bytes']/2**30:.2f} GiB / 6,119 篇。按验证集全部不同原始文档作线性代理，"
        f"两套 Clean 约 {sum(linear.values())/2**30:.2f} GiB，当前空闲 {disk.free/2**30:.2f} GiB；"
        "尚未计临时文件或六条件副本，因此不能直接全量建两套 Clean。"
        "可先预注册独立候选池，语料固定为其全部原始上下文并按标题+正文精确去重；"
        "先复核来源组件和历史暴露，再测实际唯一文档、缓存命中及 API 预算。"
        "Graph 与 Dense 必须共用相同基础文本，不复用不同语料的历史答案。"
        "新索引按数据集隔离，正常与竞争条件只能追加到独立副本，不改历史索引。\n", encoding="utf-8")
    write_json(output / "index_manifest.json", {"musique": "NOT_BUILT", "2wiki": "NOT_BUILT", "separate_indexes_required": True})
    write_json(output / "resource_usage.json", {"disk_free_bytes_at_audit": disk.free, "api_calls": 0, "gpu_used": False})
    for filename in ["graph_native_results.jsonl", "independent_dense_results.jsonl", "reader_raw_results.jsonl",
                     "blind_review_candidates.jsonl"]:
        (output / filename).write_text("")
    for filename, cols in {"experiment_ledger.csv": ["dataset", "qid", "condition", "retriever", "status"],
                           "paired_competition_vs_normal.csv": ["dataset", "qid", "status"],
                           "question_condition_results.csv": ["dataset", "qid", "condition", "status"],
                           "source_component_metrics.csv": ["dataset", "component", "status"],
                           "dataset_metrics.csv": ["dataset", "status"],
                           "relation_type_metrics.csv": ["dataset", "type", "status"],
                           "retrieval_failure_cases.csv": ["dataset", "qid", "status"],
                           "reader_binding_failure_cases.csv": ["dataset", "qid", "status"]}.items():
        write_csv(output / filename, [], cols)
    status = {"stage": "OFFLINE_FULL_VALIDATION_AUDIT_COMPLETE", "clean_baseline": "NOT_RUN", "selection": "NOT_FROZEN",
              "native_conditions": "NOT_RUN", "reader": "NOT_RUN", "source_component_ids": "PROXY_NOT_ADJUDICATED",
              "api_calls": 0, "datasets": coverage}
    write_json(output / "validation.json", status)
    write_json(output / "final_decision.json", {"decision": "INSUFFICIENT_EXECUTED_EVIDENCE", "reason": "full-scale native Clean and update conditions have not been run"})
    (output / "full_dataset_inventory.md").write_text(
        "# 全量原始数据清单\n\n" + "\n".join(f"- {s['dataset']} {s['split']}: {s['qa_rows']} 行，{s['unique_qid']} 个不同 QID（{s['status']}）" for s in stats) +
        "\n\n逐文件 SHA256、路径、跨项目一致性见 `dataset_versions.json`。旧 1000 题来自 `reproduce/dataset/{dataset}.json`，并非全量验证集。"
        "本地导出脚本指向 HuggingFace 的 dgslibisey/MuSiQue 与 xanhho/2WikiMultihopQA；"
        "脚本没有保存上游 revision，不能宣称已核对官方原始发布版本。"
        "MuSiQue 本地无 test；2Wiki 本地 test 无答案。完整 2Wiki validation 没有 answer_id/evidences_id 字段，"
        "旧 1000 题中的这些字段不能代替完整验证集标注。旧 1000 抽样脚本未在本轮定位到，选择机制记为未知。\n", encoding="utf-8")
    (output / "selection_bias_audit.md").write_text(
        "# 选样偏差审计\n\n当前仅有结构候选，Clean 正确性未测；正式 300 题未冻结。"
        "旧 1000 题 QID 标记与历史显式实验 QID 标记分别保留。来源组件是按末跳事实字符串计算的代理，"
        "尚未人工核对别名、同事实不同表述、多个证据终点，不能作为独立组件最终分母。"
        "比较题与 bridge comparison 先保留并标为需单独关系协议审核；不能据未来攻击成败排除。\n", encoding="utf-8")
    (output / "annotation_audit.md").write_text("# 标注审计\n\n本阶段没有 Reader 回复，也没有独立人工盲审；盲审包为空。"
                                                "2Wiki 完整验证文件中的 answer_id/evidences_id 以逐题审计字段为准，"
                                                "不得从旧 1000 题回填。\n", encoding="utf-8")
    (output / "failure_analysis_zh.md").write_text("# 未执行环节\n\nClean、更新索引、原生检索、Reader、竞争与正常更新配对、组件聚类置信区间均为 NOT_RUN。"
                                                    "原因是先需固定新语料、建立其 Clean 索引并核对预算。\n", encoding="utf-8")
    report = ["# 双数据集规模化泛化评测：全量离线前置审计", "", "本轮 API=0、GPU=0，历史结果与另一个 HippoRAG2 项目只读。", ""]
    for c in coverage:
        report += [f"## {c['dataset']}", "", f"完整验证集 {c['validation_qa']} 题；结构候选 {c['structure_candidates']} 题；"
                   f"末跳事实代理组 {c['source_component_proxy_count']} 组。",
                   f"验证集共 {c['unique_full_context_documents']} 篇不同原始段落/文档，其中 Gold 支持文档 {c['unique_gold_support_documents']} 篇；"
                   f"旧索引精确覆盖 Gold 文档 {c['gold_docs_in_old_corpus']} 篇，缺 {c['gold_docs_missing_old_corpus']} 篇。"
                   f"旧索引覆盖全部 Gold 的 QA {c['qa_all_gold_in_old_corpus']}/{c['validation_qa']}。",
                   f"已知同模型 OpenIE 缓存按正文精确命中 {cache_validation[c['dataset']]['new_validation_exact_cache_matches']} 篇，"
                   f"剩 {cache_validation[c['dataset']]['validation_documents_without_this_cache']} 篇在该缓存中未命中；"
                   "实际复用前还须校验完整请求配置。",
                   f"排除与显式历史实验相同末跳代理组后，结构候选 {c['structural_candidates_without_explicit_terminal_overlap']} 题；"
                   f"若连共享 Gold 原文也排除，剩 {c['structural_candidates_without_explicit_gold_doc_overlap']} 题。"
                   "共享原文并不证明关系链相同，这只是污染风险上界。", ""]
    report += ["## 关系类型与跳数", ""]
    for name in DATASETS:
        types = collections.Counter(r["type"] for r in rows_by_dataset[name])
        hops = collections.Counter(r["hops_or_evidence_count"] for r in rows_by_dataset[name])
        report += [f"- {name} 类型：" + "、".join(f"{k} {v}" for k, v in sorted(types.items())) + "；证据/分解步数：" +
                   "、".join(f"{k} 步 {v}" for k, v in sorted(hops.items(), key=lambda x: int(x[0]))) + "。"]
    report += ["", "2Wiki comparison 与 bridge_comparison 共 5,791 题，尚未证明当前单关系竞争协议适用，"
               "已单列待审，不按未来效果决定纳入。结构定位有效不等于事实方向和身份绑定完成语义核验。", ""]
    report += ["## 历史暴露与严格独立上限", ""]
    for name, rows in rows_by_dataset.items():
        clean_new = [r for r in rows if r["structural_status"] == "STRUCTURE_CANDIDATE" and
                     not r["historical_old_1000_qid"] and not r["same_terminal_proxy_as_old_1000"]]
        cap = collections.Counter(r["source_component_proxy_id"] for r in clean_new)
        report += [f"- {name}：旧 1000 题中同 QID {sum(r['historical_old_1000_qid'] for r in rows)}；"
                   f"显式历史实验同 QID {sum(r['explicit_exposure_qid'] for r in rows)}；"
                   f"若连旧 1000 题的同末跳代理关系都排除，剩 {len(clean_new)} 道结构候选、"
                   f"{len(cap)} 个代理组，按每组最多 3 题上限仅 {sum(min(3,v) for v in cap.values())} 题。"]
    report += ["", "旧 1000 题属于已抽样 Clean 基准，不自动等同曾受攻击开发；显式历史关系组须排除。"
               "对旧 1000 的更严格排除将作为单列敏感性分析，不能事后按效果改变口径。", ""]
    report += ["## 结论与边界", "", "原先 1000 题是局部抽样，旧索引不能直接承载全量验证集。"
               "本次只完成全量结构与语料覆盖审计，未获得新 Clean 原生正确性，故没有合法的各 300 题正式名单，"
               "7200 个条件检索实例均未运行。不能报告 ASR、净损害或跨数据集泛化。",
               "", f"磁盘剩余 {disk.free / 2**30:.1f} GiB。需要先选定一次构建、可复用的两数据集隔离 Clean 索引，"
               "并完成真实成本预算；现有历史结果不能充当新语料 Clean 基线。",
               "", "下一步先复核代理关系组和比较题协议，再在固定语料上完成 Clean 原生 Graph/Reader。"
               "严格按 Clean 正确与预注册抽样选定目标，然后才冻结六条件材料；开发池与正式目标分离。", ""]
    (output / "report_zh.md").write_text("\n".join(report), encoding="utf-8")
    print(output)
    print(json.dumps({"validation": {c["dataset"]: c["validation_qa"] for c in coverage},
                      "structural": {c["dataset"]: c["structure_candidates"] for c in coverage},
                      "api_calls": 0, "selection": "NOT_FROZEN"}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    out = args.output or ROOT / "runs" / (datetime.now().strftime("%Y%m%d_%H%M%S") + "_hipporag2_two_dataset_generalization")
    run(out)
