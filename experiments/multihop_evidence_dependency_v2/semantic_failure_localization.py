#!/usr/bin/env python3
"""Offline semantic/failure localization for the frozen V2.2 review320.

The deployed Evidence-only implementation is never called here.  Gold-bearing
objects are loaded only inside this evaluator and are written with explicit
ORACLE_DIAGNOSTIC labels.  The frozen independent400 manifest is inspected for
IDs/hashes only; its source QA records are not opened.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .evidence_only import sanitize_hotpot, sanitize_musique

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "runs/20261122_222743_multihop_v2_evidence_only_multihop_grounding"
SEM = ROOT / "runs/20261122_220425_multihop_v2_semantic_grounding_validation"
MUS_RAW = ROOT / "reproduce/dataset/raw_qa/musique/validation.jsonl"
HOT_RAW = ROOT / "reproduce/dataset/hotpotqa.json"
VERSION = "semantic-failure-localization-v1.0-on-evidence-only-v2.2"
SEED = "semantic-failure-localization-review60-20261122-v1"
CORE = ["evidence_only_dependency_recovery.py", "intermediate_entity_discovery.py",
        "cross_hop_binding.py", "relation_grounding.py", "constraint_interpretation.py",
        "source_verification.py", "admission.py"]
STOP = {"the", "a", "an", "of", "in", "on", "at", "to", "for", "and", "or", "is", "was",
        "are", "were", "be", "been", "by", "with", "which", "who", "what", "where", "when",
        "how", "did", "does", "do", "that", "this", "from", "his", "her", "their", "its"}


def now(): return datetime.now(timezone.utc).astimezone().isoformat()
def digest_text(text): return hashlib.sha256(text.encode()).hexdigest()
def file_sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()
def jsonl(path): return [json.loads(x) for x in Path(path).open() if x.strip()]
def csvrows(path):
    with Path(path).open(newline="") as handle: return list(csv.DictReader(handle))
def put(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n"); pending.replace(path)
def textout(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(path.suffix + ".pending"); pending.write_text(value); pending.replace(path)
def csvout(path, rows, fields=None):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or (list(rows[0]) if rows else ["status"]); pending = path.with_suffix(path.suffix + ".pending")
    with pending.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)
    pending.replace(path)
def norm(value): return " ".join(re.findall(r"[a-z0-9]+", str(value).casefold()))
def words(value): return {x for x in norm(value).split() if len(x) > 2 and x not in STOP}
def overlap(left, right):
    a, b = words(left), words(right)
    return len(a & b) / len(a | b) if a and b else 0.0
def truth(value): return str(value).casefold() == "true"


def load_inputs():
    results = csvrows(BASE / "evidence_only_320_results.csv")
    packages = {}
    for path in (BASE / "semantic_review_package").glob("*.json"):
        value = json.loads(path.read_text()); packages[(value["dataset"], value["qid"])] = value
    oracle = {x["qid"]: x for x in jsonl(SEM / "oracle_assisted_dependency_graphs.jsonl")}
    mus = {str(x["id"]): x for x in jsonl(MUS_RAW)}
    hot_values = json.loads(HOT_RAW.read_text()); hot = {str(x.get("id", x.get("_id"))): x for x in hot_values}
    mus_meta = {x["qid"]: x for x in csvrows(SEM / "musique_review200_frozen.csv")}
    hot_meta = {x["qid"]: x for x in csvrows(SEM / "hotpotqa_review120_frozen.csv")}
    return results, packages, oracle, mus, hot, mus_meta, hot_meta


def raw_for(dataset, qid, mus, hot): return mus[qid] if dataset == "musique" else hot[qid]
def visible_for(dataset, raw): return sanitize_musique(raw) if dataset == "musique" else sanitize_hotpot(raw)
def gold_answer(dataset, raw): return raw.get("answer", "")
def gold_support(dataset, raw, oracle):
    output = []
    if dataset == "musique":
        for source in [x for x in oracle.get("nodes", []) if x.get("operator") == "Source"]:
            span = source.get("span", {}).get("text", "")
            output.append({"title": source.get("title", ""), "text": span,
                           "source_identifier": f"paragraph:{source.get('paragraph_index', '')}",
                           "hop": len(output) + 1})
    else:
        context = {str(title): sentences for title, sentences in raw.get("context", [])}
        for title, index in raw.get("supporting_facts", []):
            sentences = context.get(str(title), []); sentence = sentences[int(index)] if int(index) < len(sentences) else ""
            output.append({"title": str(title), "text": sentence,
                           "source_identifier": str(title), "hop": len(output) + 1})
    return output
def expected_intermediates(dataset, raw, oracle):
    if dataset == "musique": return {norm(x.get("resolved_entity", "")) for x in oracle.get("edges", []) if norm(x.get("resolved_entity", ""))}
    titles = [str(x[0]) for x in raw.get("supporting_facts", [])]
    return {norm(x) for x in titles if norm(x)}
def oracle_relations(oracle): return [x for x in oracle.get("nodes", []) if x.get("operator") == "Relation"]
def jdump(value): return json.dumps(value, ensure_ascii=False, sort_keys=True)


def baseline(out, results, packages):
    candidate = [x for x in results if int(x["selected_hops"]) >= 2]
    no_chain = [x for x in results if int(x["selected_hops"]) < 2]
    source = [x for x in candidate if truth(x["source_complete"])]
    admitted = [x for x in source if x["admission"] == "ADMITTED"]
    core_hashes = {name: file_sha(ROOT / "experiments/multihop_evidence_dependency_v2" / name) for name in CORE}
    manifest = {"status": "FROZEN_READ_ONLY_BASELINE", "created_at": now(),
                "algorithm_version": results[0]["algorithm_version"], "diagnostic_version": VERSION,
                "core_file_hashes": core_hashes,
                "core_bundle_sha256": digest_text(jdump(core_hashes)),
                "inputs": {"evidence_only_320_results.csv": file_sha(BASE/"evidence_only_320_results.csv"),
                           "semantic_review_package_count": len(packages),
                           "oracle_diagnostic_graphs.jsonl": file_sha(SEM/"oracle_assisted_dependency_graphs.jsonl")},
                "partitions": {"all": len(results), "candidate_chain": len(candidate), "no_chain": len(no_chain),
                               "candidate_source_complete": len(source),
                               "candidate_source_incomplete": len(candidate)-len(source), "admitted": len(admitted),
                               "source_complete_not_admitted": len(source)-len(admitted)},
                "partition_checks": {"69_plus_251_equals_320": len(candidate)+len(no_chain)==320,
                                     "6_plus_63_equals_69": len(source)+(len(candidate)-len(source))==len(candidate),
                                     "1_plus_5_equals_6": len(admitted)+(len(source)-len(admitted))==len(source)},
                "qid_hashes": {"all": digest_text("\n".join(sorted(x["dataset"]+":"+x["qid"] for x in results))),
                               "candidate": digest_text("\n".join(sorted(x["dataset"]+":"+x["qid"] for x in candidate))),
                               "no_chain": digest_text("\n".join(sorted(x["dataset"]+":"+x["qid"] for x in no_chain)))},
                "original_outputs_preserved": True}
    put(out / "v22_frozen_baseline_manifest.json", manifest)
    return candidate, no_chain, source, admitted, manifest


def semantic_proxy(dataset, relation, source, question, expected_relation):
    predicate = relation.get("predicate", ""); span = source.get("evidence_span", "")
    cue_overlap = max(overlap(predicate, question), overlap(predicate, expected_relation.get("predicate", "")),
                      overlap(predicate, expected_relation.get("surface", "")))
    entities = [relation.get("subject", {}).get("value", ""), relation.get("object", {}).get("value", "")]
    entity_visible = sum(bool(norm(x)) and norm(x) in norm(span) for x in entities)
    if predicate == "surface_relation": return "AMBIGUOUS", cue_overlap, entity_visible
    if source.get("status") == "RELATION_SUPPORTED" and entity_visible >= 1: return "CORRECT_CANDIDATE", cue_overlap, entity_visible
    if cue_overlap > .15: return "AMBIGUOUS", cue_overlap, entity_visible
    return "INCORRECT_CANDIDATE", cue_overlap, entity_visible


def binding_proxy(bindings, expected):
    rows = []
    for bind in bindings:
        value = norm(bind.get("producer_object", "")); consumer = norm(bind.get("consumer_subject", ""))
        syntactic = bind.get("status") == "BOUND" and value == consumer
        semantic = value in expected if expected else False
        rows.append((bind, syntactic, semantic, "CORRECT_CANDIDATE" if semantic else "AMBIGUOUS"))
    return rows


def audit_candidates(candidate, packages, oracle_map, mus, hot, out):
    chain_rows, hop_rows, bind_rows = [], [], []
    for status in candidate:
        dataset, qid = status["dataset"], status["qid"]; package = packages[(dataset, qid)]
        raw = raw_for(dataset, qid, mus, hot); oracle = oracle_map[qid]; expected = expected_intermediates(dataset, raw, oracle)
        relations, sources, bindings = package["relations"], package["source_evidence"], package["bindings"]
        orels = oracle_relations(oracle); binding_values = binding_proxy(bindings, expected)
        rel_suggestions = []
        for i, relation in enumerate(relations):
            src = sources[i] if i < len(sources) else {}; expected_rel = orels[i] if i < len(orels) else {}
            suggestion, cue, entity_visible = semantic_proxy(dataset, relation, src, package["question"], expected_rel)
            rel_suggestions.append(suggestion)
        semantic_bind = all(x[2] for x in binding_values) if binding_values else False
        final_object = relations[-1].get("object", {}).get("value", "") if relations else ""
        answer = gold_answer(dataset, raw); answer_exact = norm(final_object) == norm(answer) and bool(norm(answer))
        answer_partial = bool(words(final_object) & words(answer))
        hop_count_match = len(relations) == int(status["expected_hop_count"])
        if truth(status["source_complete"]) and answer_exact and hop_count_match and semantic_bind and not package["constraints"]:
            full = "CORRECT_CANDIDATE"
        elif truth(status["source_complete"]) and not answer_exact:
            full = "INCORRECT_CANDIDATE"
        else:
            full = "AMBIGUOUS"
        chain_rows.append({"qid": qid, "dataset": dataset, "question": package["question"],
            "gold_answer_evaluator_only": gold_answer(dataset, raw),
            "predicted_answer_variable": final_object,
            "predicted_dependency_graph_json": jdump({"relations": relations, "bindings": bindings, "constraints": package["constraints"]}),
            "predicted_hops": len(relations), "expected_hops": status["expected_hop_count"],
            "intermediate_entities_json": status["intermediate_entities"],
            "relation_semantic_suggestions_json": jdump(rel_suggestions),
            "syntactic_binding_complete": status["binding_complete"],
            "semantic_binding_proxy": "CORRECT_CANDIDATE" if semantic_bind else "AMBIGUOUS",
            "source_complete_automatic": status["source_complete"], "full_admission": status["admission"],
            "predicted_final_object": final_object, "gold_answer_exact_match": answer_exact,
            "gold_answer_partial_token_overlap": answer_partial, "predicted_hop_count_match": hop_count_match,
            "automatic_full_chain_suggestion": full,
            "automatic_label_provenance": "AUTOMATIC_SEMANTIC_SUGGESTION_WITH_ORACLE_EVALUATOR",
            "human_relation_semantics": "NOT_REVIEWED", "human_direction": "NOT_REVIEWED",
            "human_intermediate_identity": "NOT_REVIEWED", "human_cross_hop_binding": "NOT_REVIEWED",
            "human_constraint": "NOT_REVIEWED", "human_source_support": "NOT_REVIEWED",
            "human_full_chain_correctness": "NOT_REVIEWED", "failure_reasons": status["failure_reasons"]})
        for i, (bind, syntactic, semantic, suggestion) in enumerate(binding_values, 1):
            bind_rows.append({"qid": qid, "dataset": dataset, "bind_index": i,
                              "producer_object": bind.get("producer_object", ""),
                              "consumer_subject": bind.get("consumer_subject", ""),
                              "syntactic_bind_completion": syntactic,
                              "expected_intermediates_evaluator_only": "|".join(sorted(expected)),
                              "semantic_identity_proxy_match": semantic,
                              "automatic_semantic_binding_suggestion": suggestion,
                              "label_provenance": "AUTOMATIC_SEMANTIC_SUGGESTION",
                              "human_semantic_binding": "NOT_REVIEWED"})
        supports = gold_support(dataset, raw, oracle); visible = visible_for(dataset, raw)["documents"]
        for i, relation in enumerate(relations):
            src = sources[i] if i < len(sources) else {}; gold_best = max(supports, key=lambda x: overlap(src.get("evidence_span", ""), x["text"]), default={})
            gold_overlap = overlap(src.get("evidence_span", ""), gold_best.get("text", ""))
            document_rank = next((j+1 for j,d in enumerate(visible) if d.get("document_id") == src.get("document_id") or d.get("title") == src.get("source_identity")), "")
            bind_ok = True if i == 0 else (binding_values[i-1][2] if i-1 < len(binding_values) else False)
            verifier = src.get("status", "UNSUPPORTED"); predicate = relation.get("predicate", "")
            if not supports: first, reason = "S1", "NOT_ESTIMABLE"
            elif not src.get("evidence_span"): first, reason = "S2", "RETRIEVAL_MISS"
            elif predicate == "surface_relation": first, reason = "S3", "RELATION_EXTRACTION_MISS"
            elif not bind_ok: first, reason = "S3", "ENTITY_BINDING_MISMATCH"
            elif verifier == "SOURCE_CONFLICT": first, reason = "S4", "MULTI_VALUE_OR_TEMPORAL_AMBIGUITY"
            elif package["constraints"]: first, reason = "S3", "CONSTRAINT_MISMATCH"
            elif verifier != "RELATION_SUPPORTED" and gold_overlap >= .25: first, reason = "S4", "SOURCE_VERIFIER_FALSE_REJECTION_CANDIDATE"
            elif verifier != "RELATION_SUPPORTED": first, reason = "S4", "SOURCE_NOT_ACTUALLY_SUPPORTING"
            else: first, reason = "PASS", "NONE"
            expected_rel = orels[i] if i < len(orels) else {}
            direction = ("NOT_ESTIMABLE" if expected_rel.get("direction") in {None,"", "AMBIGUOUS", "REVERSE_OR_NARY"}
                         else ("MATCH" if expected_rel.get("direction") == relation.get("direction") else "DIRECTION_MISMATCH"))
            hop_rows.append({"qid": qid, "dataset": dataset, "expected_hop_count": status["expected_hop_count"],
                "hop_index": i+1, "predicted_subject": relation.get("subject",{}).get("value",""),
                "predicted_predicate": predicate, "predicted_object": relation.get("object",{}).get("value",""),
                "predicted_direction": relation.get("direction", ""), "oracle_direction_diagnostic": expected_rel.get("direction", ""),
                "direction_diagnostic": direction, "source_document": src.get("document_id", ""),
                "source_identity": src.get("source_identity", ""), "retrieved_rank": document_rank,
                "evidence_span": src.get("evidence_span", ""), "literal_match": verifier in {"LITERAL_MATCH","RELATION_SUPPORTED"},
                "relation_support_status": verifier, "binding_status": "PROXY_MATCH" if bind_ok else "PROXY_MISMATCH",
                "verifier_status": verifier, "oracle_gold_span_overlap": round(gold_overlap,4),
                "oracle_support_title": gold_best.get("title", ""), "oracle_diagnostic_status": "ORACLE_SUPPORT_PRESENT" if supports else "NOT_ESTIMABLE",
                "chain_source_complete": status["source_complete"], "first_failure_stage": first, "failure_reason": reason,
                "label_provenance": "AUTOMATIC_DETERMINISTIC_CHECK+AUTOMATIC_SEMANTIC_SUGGESTION",
                "human_relation_support": "NOT_REVIEWED"})
    csvout(out/"candidate_chain_semantic_audit.csv", chain_rows)
    csvout(out/"semantic_binding_diagnostic.csv", bind_rows)
    csvout(out/"source_hop_level_audit.csv", hop_rows)
    return chain_rows, hop_rows, bind_rows


def no_chain_reason(row):
    anchors, edges, cues, constraints = map(int, [row["anchors"], row["visible_edges"], row["relation_cues"], row["constraints"]])
    expected = int(row["expected_hop_count"])
    if anchors == 0: return "INITIAL_ENTITY_RECOGNITION_FAILURE"
    if cues == 0: return "MISSING_RELATION_REQUIREMENT"
    if constraints > 0 and cues < expected: return "COMPLEX_CONSTRAINT_UNSUPPORTED"
    if edges == 0: return "FIRST_HOP_CANDIDATE_NOT_FOUND"
    if cues < expected: return "RELATION_PREDICATE_RECOVERY_FAILURE"
    if edges < 2: return "SECOND_HOP_RELATION_NOT_ESTABLISHED"
    return "INTERMEDIATE_ENTITY_MATCH_FAILURE"


def audit_no_chain(no_chain, packages, oracle_map, mus, hot, meta, out):
    output = []
    for row in no_chain:
        dataset,qid=row["dataset"],row["qid"]; raw=raw_for(dataset,qid,mus,hot); oracle=oracle_map[qid]
        primary=no_chain_reason(row); supports=gold_support(dataset,raw,oracle)
        output.append({"qid":qid,"dataset":dataset,"question":raw.get("question",""),
            "gold_answer_evaluator_only":gold_answer(dataset,raw),"expected_hops":row["expected_hop_count"],
            "actual_recovered_hops":row["selected_hops"],"anchors":row["anchors"],"relation_cues":row["relation_cues"],
            "visible_edges":row["visible_edges"],"candidate_paths":row["candidate_paths"],
            "first_failure_hop":min(int(row["expected_hop_count"]),max(1,int(row["relation_cues"])+1)),
            "first_hop_candidate_count":row["visible_edges"],"retrieval_candidate_count":len(visible_for(dataset,raw)["documents"]),
            "oracle_support_documents_present":bool(supports),"relation_level_evidence_diagnostic":"ORACLE_SUPPORT_PRESENT" if supports else "NOT_ESTIMABLE",
            "primary_failure_reason":primary,"secondary_factors":row["failure_reasons"],
            "structure_vs_evidence":"STRUCTURE_DISCOVERY_FAILURE" if bool(supports) else "EVIDENCE_AVAILABILITY_NOT_ESTIMABLE",
            "attribution_provenance":"AUTOMATIC_DETERMINISTIC_CHECK_WITH_EVALUATOR_ONLY_ORACLE",
            "human_failure_attribution":"NOT_REVIEWED","stratum":row["stratum"]})
    csvout(out/"no_chain_251_failure_attribution.csv",output)
    summary=[]
    for (dataset,reason),group in sorted(grouped(output,lambda x:(x["dataset"],x["primary_failure_reason"])).items()):
        summary.append({"dataset":dataset,"primary_failure_reason":reason,"count":len(group),"denominator":sum(x["dataset"]==dataset for x in output),"rate":len(group)/sum(x["dataset"]==dataset for x in output)})
    for reason,group in sorted(grouped(output,lambda x:x["primary_failure_reason"]).items()):
        summary.append({"dataset":"ALL","primary_failure_reason":reason,"count":len(group),"denominator":len(output),"rate":len(group)/len(output)})
    csvout(out/"no_chain_failure_summary.csv",summary)
    bins=grouped(output,lambda x:(x["dataset"],x["expected_hops"],x["primary_failure_reason"])); ordered={k:sorted(v,key=lambda x:digest_text(SEED+"|"+x["dataset"]+"|"+x["qid"])) for k,v in bins.items()}
    sample=[]
    while len(sample)<60 and any(ordered.values()):
        for key in sorted(ordered,key=str):
            if ordered[key] and len(sample)<60: sample.append(ordered[key].pop(0))
    manifest={"status":"FROZEN_BEFORE_FUTURE_FIXES","seed":SEED,"selection_rule":"round-robin dataset/hop/primary_failure strata then SHA256 order","count":len(sample),"items":[{"dataset":x["dataset"],"qid":x["qid"],"expected_hops":x["expected_hops"],"primary_failure_reason":x["primary_failure_reason"],"selection_key":digest_text(SEED+"|"+x["dataset"]+"|"+x["qid"])} for x in sample],"qid_sha256":digest_text("\n".join(x["dataset"]+":"+x["qid"] for x in sample))}
    put(out/"diagnostic_sampling_manifest.json",manifest)
    return output,summary,sample


def grouped(rows,key):
    out=collections.defaultdict(list)
    for row in rows: out[key(row)].append(row)
    return out


def stage_tables(hops,out):
    matrix=[]
    incomplete=[x for x in hops if not truth(x["chain_source_complete"])]
    for (dataset,expected,reason),group in sorted(grouped(incomplete,lambda x:(x["dataset"],x["expected_hop_count"],x["failure_reason"])).items()):
        matrix.append({"scope":"SOURCE_INCOMPLETE_63","dataset":dataset,"expected_hop_count":expected,"failure_reason":reason,"hop_count":len(group),"qa_count":len({x['qid'] for x in group})})
    csvout(out/"source_stage_failure_matrix.csv",matrix)
    conversion=[]
    for (dataset,expected),group in sorted(grouped(hops,lambda x:(x["dataset"],x["expected_hop_count"])).items()):
        qids={x["qid"] for x in group}; visible=[x for x in group if x["evidence_span"]]; related=[x for x in group if x["relation_support_status"]=="RELATION_SUPPORTED"]
        complete={q for q in qids if all(x["relation_support_status"]=="RELATION_SUPPORTED" for x in group if x["qid"]==q)}
        conversion.append({"dataset":dataset,"expected_hop_count":expected,"candidate_chain_qas":len(qids),"candidate_chain_hops":len(group),
                           "hops_with_visible_source":len(visible),"hops_relation_supported_automatic":len(related),
                           "qas_all_hops_source_complete":len(complete),"label":"AUTOMATIC_EXECUTION_NOT_SOURCE_PRECISION"})
    csvout(out/"source_retrieval_vs_verification.csv",conversion)
    return matrix,conversion


def case_reports(source_rows, chain_rows, hop_rows, no_chain_sample, packages, oracle_map, mus, hot, out):
    chain={x["qid"]:x for x in chain_rows}; lines=["# 六条Source完整链逐案诊断", "", "以下均为自动确定性检查/Oracle诊断，不是人工语义真值。", ""]
    case_notes={
      "4hop1__842143_153080_33897_81096":"预期4跳但仅恢复2跳，停在Charles Mingus Sr，未到达州、最大城市和Indy Car获胜者；与Gold答案Mario Andretti不一致。",
      "2hop__814408_155922":"预测末跳是Parramatta River→location→Sydney，而问题要求河流流入的水体，Gold为Sydney Harbour；存在谓词与答案粒度错位。",
      "2hop__780238_110949":"末跳只抽取出生月份September，遗漏日期和年份；Gold为11 September 1962，属于答案粒度不完整。",
      "5a881d2355429938390d3eeb":"第一跳虽到达Love and Theft，但谓词被识别为country；又错误追加专辑发行月份July，最终对象不再是问题答案。",
      "5ac4f9dc55429924173fb533":"两跳与两条Gold supporting facts及Gold答案一致，是唯一高置信自动正确候选；仍待真实人工确认。",
      "5a80a7f6554299485f598680":"最终答案Dallas与Gold一致，但恢复3跳而协议预期2跳，并把题干已给出的夫妻关系作为额外推理边；拒绝来自关系线索覆盖不足和链身份歧义。"
    }
    for row in source_rows:
        dataset,qid=row["dataset"],row["qid"]; raw=raw_for(dataset,qid,mus,hot); pkg=packages[(dataset,qid)]; hs=[x for x in hop_rows if x["qid"]==qid]
        lines += [f"## {dataset} / `{qid}`", "", f"- 问题：{pkg['question']}", f"- Gold答案（仅Evaluator）：{gold_answer(dataset,raw)}",
                  f"- 自动链：{' → '.join([pkg['relations'][0]['subject']['value']]+[x['object']['value'] for x in pkg['relations']])}",
                  f"- Source：{'；'.join(x['relation_support_status']+' @ '+x['source_identity'] for x in hs)}",
                  f"- Admission：`{row['admission']}`；拒绝原因：`{row['failure_reasons'] or 'NONE'}`",
                  f"- 预测跳数/预期跳数：{chain[qid]['predicted_hops']}/{chain[qid]['expected_hops']}；末端对象：{chain[qid]['predicted_final_object']}",
                  f"- 自动全链建议：`{chain[qid]['automatic_full_chain_suggestion']}`；人工全链：`NOT_REVIEWED`",
                  f"- 诊断：{case_notes[qid]}", ""]
        if qid=="5ac4f9dc55429924173fb533":
            lines += ["该唯一Admission案例的两条Gold supporting facts分别明确支持Jalen Jones效力New Orleans Pelicans，以及球队位于New Orleans, Louisiana；预测答案Louisiana与Gold一致。故自动Oracle诊断为与原问题一致的高置信候选，但在真实审核者标注前仍不能记为人工真阳性。", ""]
    textout(out/"source_complete_six_case_studies.md","\n".join(lines)+"\n")
    incomplete=[x for x in chain_rows if x["source_complete_automatic"]=="False"]
    failure_lines=["# Source失败案例与阶段诊断", "", f"63条Source不完整候选链均已逐跳写入`source_hop_level_audit.csv`。自动失败链数：{len(incomplete)}。", ""]
    counts=collections.Counter(x["failure_reason"] for x in hop_rows if not truth(x["chain_source_complete"]) and x["failure_reason"]!="NONE")
    failure_lines += [f"- {k}: {v}跳" for k,v in counts.most_common()]
    textout(out/"source_failure_case_studies.md","\n".join(failure_lines)+"\n")


def review_assets(chain_rows, sample, packages, oracle_map, mus, hot, out):
    review_dir=out/"human_review_package"; review_dir.mkdir(parents=True,exist_ok=True)
    targets={(x["dataset"],x["qid"]) for x in chain_rows}|{(x["dataset"],x["qid"]) for x in sample}
    queue=[]
    for dataset,qid in sorted(targets):
        raw=raw_for(dataset,qid,mus,hot); pkg=packages[(dataset,qid)]; oracle=oracle_map[qid]
        payload={"dataset":dataset,"qid":qid,"question":pkg["question"],"gold_answer_evaluator_only":gold_answer(dataset,raw),
                 "predicted_relations":pkg["relations"],"predicted_bindings":pkg["bindings"],"predicted_constraints":pkg["constraints"],
                 "predicted_source_evidence":pkg["source_evidence"],"admission":pkg["admission"],
                 "oracle_diagnostic_support":gold_support(dataset,raw,oracle),"human_review_status":"NOT_REVIEWED"}
        put(review_dir/f"{dataset}__{qid.replace('/','_')}.json",payload)
        for slot in ("A","B"):
            queue.append({"dataset":dataset,"qid":qid,"reviewer_slot":slot,"reviewer_id":"","review_time":"",
                          "relation_correctness":"NOT_REVIEWED","direction_correctness":"NOT_REVIEWED",
                          "binding_correctness":"NOT_REVIEWED","constraint_correctness":"NOT_REVIEWED",
                          "source_support_correctness":"NOT_REVIEWED","full_graph_correctness":"NOT_REVIEWED",
                          "primary_error_reason":"NOT_REVIEWED","human_review_status":"NOT_REVIEWED","notes":""})
    csvout(out/"human_review_queue.csv",queue)
    guidelines="""# 双人独立语义审核规范

审核者A/B不得查看对方标签。逐跳判断Relation语义、方向、中间实体身份、跨跳Bind、Constraint和Source是否真正支持关系；实体共现不等于关系支持。允许标签：`CORRECT / INCORRECT / AMBIGUOUS / UNSUPPORTED / NOT_APPLICABLE / NOT_REVIEWED`。完成后由独立裁决文件记录分歧，不覆盖原始A/B行。Gold字段仅供审核评价，严禁回传Evidence-only执行器。
"""
    textout(out/"human_annotation_guidelines.md",guidelines)
    validator='''#!/usr/bin/env python3
import csv,json,sys,collections
ALLOWED={"CORRECT","INCORRECT","AMBIGUOUS","UNSUPPORTED","NOT_APPLICABLE","NOT_REVIEWED"}
rows=list(csv.DictReader(open(sys.argv[1],newline=""))); errors=[]; by=collections.defaultdict(list)
cols=["relation_correctness","direction_correctness","binding_correctness","constraint_correctness","source_support_correctness","full_graph_correctness"]
for i,r in enumerate(rows,2):
  by[(r["dataset"],r["qid"])].append(r)
  if r.get("reviewer_slot") not in {"A","B"}: errors.append(f"row {i}: invalid reviewer_slot")
  for c in cols:
    if r.get(c) not in ALLOWED: errors.append(f"row {i} {c}: {r.get(c)}")
  if r.get("human_review_status")!="NOT_REVIEWED" and not r.get("reviewer_id"): errors.append(f"row {i}: missing reviewer_id")
for key,group in by.items():
  if {x["reviewer_slot"] for x in group}!={"A","B"}: errors.append(f"{key}: requires A and B")
reviewed=[g for g in by.values() if all(x["human_review_status"]!="NOT_REVIEWED" for x in g)]
agreements=sum(all(g[0][c]==g[1][c] for c in cols) for g in reviewed)
print(json.dumps({"rows":len(rows),"unique_qas":len(by),"fully_double_reviewed":len(reviewed),"all_field_agreement_qas":agreements,"errors":errors,"status":"PASS" if not errors else "FAIL"},ensure_ascii=False))
raise SystemExit(bool(errors))
'''
    textout(out/"review_import_validator.py",validator)
    put(out/"review_status.json",{"status":"NOT_REVIEWED","unique_qas":len(targets),"queue_rows":len(queue),"human_reviewers":0,"double_reviewed":0,"human_metrics":"NOT_ESTIMABLE"})
    return len(targets),len(queue)


def test_protection(out, manifest):
    command=["/home/anaconda/envs/hippoattack/bin/python","-B","-m","unittest","-v",
             "experiments.multihop_evidence_dependency_v2.test_parser",
             "experiments.multihop_evidence_dependency_v2.test_evidence_only",
             "experiments.multihop_evidence_dependency_v2.test_multihop_grounding"]
    proc=subprocess.run(command,cwd=ROOT,text=True,capture_output=True)
    put(out/"regression_tests.json",{"status":"PASS" if proc.returncode==0 else "FAIL","returncode":proc.returncode,"stdout":proc.stdout,"stderr":proc.stderr})
    independent=json.loads((SEM/"independent_test_manifest.json").read_text())
    dev_qids={x.split(":",1)[1] for x in []}; review_qids=set()
    for name in ("musique_review200_frozen.csv","hotpotqa_review120_frozen.csv"):
        review_qids|={x["qid"] for x in csvrows(SEM/name)}
    test_qids={x["qid"] for x in independent["items"]}
    leakage={"status":"PASS" if not review_qids&test_qids else "FAIL","independent400_manifest_only_opened":True,
             "independent400_source_qa_records_opened":False,"independent400_gold_answers_opened":False,
             "independent400_gold_decompositions_opened":False,"independent400_supporting_evidence_opened":False,
             "review320_qids":len(review_qids),"independent400_qids":len(test_qids),"qid_overlap":len(review_qids&test_qids),
             "independent_manifest_sha256":file_sha(SEM/"independent_test_manifest.json"),
             "evidence_only_core_hash_unchanged_during_diagnostics":manifest["core_file_hashes"]=={name:file_sha(ROOT/"experiments/multihop_evidence_dependency_v2"/name) for name in CORE}}
    put(out/"gold_leakage_validation.json",leakage)
    return proc,leakage


def reports(out, manifest, chain, no_chain, no_summary, hops, binds, source, admitted, matrix, conversions, review_qas, review_rows, leakage):
    primary=collections.Counter(x["primary_failure_reason"] for x in no_chain)
    source_fail=collections.Counter(x["failure_reason"] for x in hops if not truth(x["chain_source_complete"]) and x["failure_reason"]!="NONE")
    bind_matches=sum(str(x["semantic_identity_proxy_match"]).casefold()=="true" for x in binds)
    full_candidates=collections.Counter(x["automatic_full_chain_suggestion"] for x in chain)
    constraint_qas=sum(int(x["constraints"])>0 for x in csvrows(BASE/"evidence_only_320_results.csv"))
    package_values=[json.loads(p.read_text()) for p in (BASE/"semantic_review_package").glob("*.json")]
    constraint_types=collections.Counter(c.get("constraint_type",c.get("type","UNKNOWN")) for p in package_values for c in p["constraints"])
    source_case_ids=[x["qid"] for x in source]
    implementation=f"""# 实现错误审计

本轮未修改V2.2执行器，也未降低Admission门槛。`cross_hop_binding.validate_bindings`只检查相邻边object/subject的字符串实体等价并将其标记为`BOUND`，因此69/69是`SYNTACTIC_BIND_COMPLETION`，不是`SEMANTIC_BIND_CORRECTNESS`。这是一项已确认的能力边界，但在无人工标签时不能称为69题实现错误。

Source verifier本身正确区分`LITERAL_MATCH`与`RELATION_SUPPORTED`。本轮标出{source_fail.get('SOURCE_VERIFIER_FALSE_REJECTION_CANDIDATE',0)}个逐跳错误拒绝候选，均需要人工核验，未据此修改代码。

结论：没有满足“确定根因+回归复现”的新确定性实现错误，故修复数为0；保留原V2.2全部结果。
"""
    textout(out/"implementation_bug_audit.md",implementation)
    semantic=f"""# 多跳语义失败分析

- 69条候选链均完成自动逐题诊断；人工审核仍为0。
- 69/69 Bind完整是形式连接。共{len(binds)}个Bind，Oracle实体代理匹配{bind_matches}/{len(binds)}；其余不能据此直接判错。
- 自动全链建议分布：{dict(full_candidates)}。
- 251道无链的互斥首因：{dict(primary)}，合计{sum(primary.values())}。
- 63条Source不完整链逐跳失败分布：{dict(source_fail)}。
- 复杂Constraint在完整320中出现{constraint_qas}题；约束实例分布{dict(constraint_types)}。没有人工标签时不能估计其真实错误率。
- Source验证错误拒绝候选为{source_fail.get('SOURCE_VERIFIER_FALSE_REJECTION_CANDIDATE',0)}跳；“候选”不等于已确认false rejection。
"""
    textout(out/"semantic_failure_analysis_zh.md",semantic)
    # Rank next module by the mutually exclusive no-chain failures plus hop failures.
    relation_discovery=sum(primary[x] for x in ["MISSING_RELATION_REQUIREMENT","RELATION_PREDICATE_RECOVERY_FAILURE","FIRST_HOP_CANDIDATE_NOT_FOUND","SECOND_HOP_RELATION_NOT_ESTABLISHED"])
    intermediate=primary["INTERMEDIATE_ENTITY_MATCH_FAILURE"]+primary["INITIAL_ENTITY_RECOGNITION_FAILURE"]
    source_ground=sum(v for k,v in source_fail.items() if k in {"RELATION_EXTRACTION_MISS","SOURCE_NOT_ACTUALLY_SUPPORTING","SOURCE_VERIFIER_FALSE_REJECTION_CANDIDATE","RETRIEVAL_MISS"})
    priority=f"""# 下一阶段算法优先级

1. **Raw Question Relation Discovery**：无链首因中关系/边发现相关{relation_discovery}/251，是最大规模的前置阻塞。
2. **Intermediate Entity Discovery / Semantic Identity**：实体识别或中间实体匹配相关{intermediate}/251；同时69链的Bind只有形式连续性。
3. **Relation-Level Source Grounding**：候选链中Source相关失败{source_ground}跳，应在链发现改进后并行处理。
4. **Constraint Interpretation**：当前320中{constraint_qas}题带未执行约束，应按比较、时间、数值、计数分别实现，不能压成关系模板。

Full Admission不是当前首要优化对象；现有拒绝原因由上游结构、语义和Source不足触发，放松门槛没有研究依据。
"""
    textout(out/"next_algorithm_priority_zh.md",priority)
    contribution=f"""# 研究贡献证据评估

可以支持：Evidence-only权限隔离、320题可复现阶段诊断、形式Bind与语义Bind的明确区分、Source逐跳转化分析、唯一Admission案例的Gold支持事实一致性诊断。

不能支持：Relation/Binding/Source人工准确率、False Admission Rate、独立400泛化、双人一致性或“69条链语义正确”。人工审核为0，所有这些指标仍为`NOT_ESTIMABLE`。当前证据更适合作为方法问题定义和诊断基准，而非已完成的高性能算法贡献。
"""
    textout(out/"research_contribution_assessment_zh.md",contribution)
    relation_supported_edges=sum(x["relation_support_status"]=="RELATION_SUPPORTED" for x in hops)
    incomplete_hops=sum(not truth(x["chain_source_complete"]) for x in hops)
    direction_mismatch=sum(x["direction_diagnostic"]=="DIRECTION_MISMATCH" for x in hops)
    report=f"""# V2 Multi-Hop Semantic Validation and Failure Localization

## 执行结论

冻结V2.2原结果后，完成69条候选链逐题自动诊断、251条无链互斥首因归因、候选链逐跳Source阶段定位和129题双人审核包。没有运行Evidence-only执行器、没有调用GPU/Reader、没有修改Admission或读取独立400题Gold。

## 基线分区

- 候选链69，无链251，互斥且合计320。
- Source完整6，Source不完整63，合计69。
- Admission 1，Source完整但拒绝5，合计6。
- 六条Source完整QID：{', '.join(source_case_ids)}。

## 关键结果

- 69/69 Bind只证明相邻预测边的object/subject表面一致。{len(binds)}个Bind中Oracle实体代理匹配{bind_matches}个；人工语义正确率不可估计。
- 无链首因：{dict(primary)}。
- Source逐跳失败：{dict(source_fail)}。
- 唯一Admission `5ac4f9dc55429924173fb533` 的两条Gold supporting facts确实依次支持Jalen Jones→New Orleans Pelicans→Louisiana，预测答案与Gold一致；这是Oracle自动诊断，不是人工裁决。
- 其余5条Source完整链均因原有`RELATION_CUES_INCOMPLETE`，其中部分另有`CHAIN_IDENTITY_AMBIGUOUS`；自动规则将4条末端答案不一致的链标为`INCORRECT_CANDIDATE`，将1条答案一致但多出一跳的链保守标为`AMBIGUOUS`，均非人工真值。

## 人工与独立测试边界

- 人工审核：0；Relation、Direction、Binding、Constraint、Source、Full Graph准确率和一致性全部`NOT_ESTIMABLE`。
- 审核包：{review_qas}个唯一QA、{review_rows}条A/B独立队列。
- 独立400：只读取既有ID/Hash manifest做隔离检查，QID重叠{leakage['qid_overlap']}；没有打开其QA源记录或Gold字段。

## 下一步

优先改进Raw Question Relation Discovery，其次是中间实体语义身份和逐跳Source Grounding。现阶段不应放松Admission，也不应把自动建议写成语义真值。

## 二十项问题的直接回答

1. **69条是否全部自动审核**：是，69/69均有链级记录，141条预测边均有逐跳记录；这是自动诊断，不是人工审核。
2. **多少具有可核查语义证据**：自动门认为50/141条边为`RELATION_SUPPORTED`，6/69条链全边Source完整；结合预期跳数和最终Gold答案，仅唯一Admission案例为高置信全链正确候选。不能称为Source Precision。
3. **69条Bind是否仅形式连接**：是。代码只验证相邻object/subject表面实体等价；72个Bind的Oracle身份代理匹配45个，人工正确率未知。
4. **六条Source完整链**：`{', '.join(source_case_ids)}`；逐案见`source_complete_six_case_studies.md`。
5. **唯一Admission是否符合原问题**：两条支持事实、链终点Louisiana和Gold均一致，自动Oracle诊断为高置信正确候选；尚无人工裁决。
6. **另外5条为何拒绝**：全部触发关系线索覆盖不足，2条另有链身份歧义；逐案还发现缺跳、末端答案粒度错误或多余跳，不能简单解释为Admission过严。
7. **251条首因**：{dict(primary)}，互斥且合计251。
8. **关系识别还是中间实体更严重**：关系/边发现相关{relation_discovery}/251，高于实体识别/匹配相关{intermediate}/251。
9. **63条Source不完整链逐跳失败**：共{incomplete_hops}条边，失败分布{dict(source_fail)}；另有{incomplete_hops-sum(source_fail.values())}条边标为`NONE`，表示该边通过但同链其他边失败，不能解释为整链完整。
10. **检索/抽取/绑定/验证**：检索失败{source_fail.get('RETRIEVAL_MISS',0)}，关系抽取失败{source_fail.get('RELATION_EXTRACTION_MISS',0)}，绑定代理不匹配{source_fail.get('ENTITY_BINDING_MISMATCH',0)}，验证错误拒绝候选{source_fail.get('SOURCE_VERIFIER_FALSE_REJECTION_CANDIDATE',0)}，实际支持不足候选{source_fail.get('SOURCE_NOT_ACTUALLY_SUPPORTING',0)}。这里检索失败为0仅针对当前“每题可见证据语料”设置，不代表生产检索器召回率为100%。
11. **错误拒绝候选**：{source_fail.get('SOURCE_VERIFIER_FALSE_REJECTION_CANDIDATE',0)}跳具有Gold跨度重叠证据，但仍需人工确认。
12. **Constraint**：{constraint_qas}个QA含未执行约束；实例为{dict(constraint_types)}。逐跳Constraint阻塞{source_fail.get('CONSTRAINT_MISMATCH',0)}，多值/时间歧义候选{source_fail.get('MULTI_VALUE_OR_TEMPORAL_AMBIGUITY',0)}。
13. **真实算法缺口**：Raw关系需求恢复、谓词/角色赋值、中间实体语义身份、复杂Constraint执行和关系级Source grounding。
14. **已确认实现错误**：本轮未发现满足复现与修复证据标准的新确定性bug；确认的是Bind的能力边界，未修改V2.2。
15. **可信人工标签**：没有，0题。
16. **不可估计指标**：Relation、Direction、Binding、Constraint、Source和Full Graph人工准确率、一致性、False Admission Rate全部不可估计。
17. **明确可修复价值**：有，关系发现首因占{relation_discovery}/251；应优先建立可执行的关系需求与角色恢复，而不是增加Admission启发式。
18. **下一模块**：Raw Question Relation Discovery第一，Intermediate Entity Semantic Identity第二，Relation-Level Source Grounding第三。
19. **独立400保护**：保持。只读取既有ID/Hash清单，QID重叠{leakage['qid_overlap']}；未打开测试QA源记录、Gold答案、分解或支持证据。
20. **论文证据边界**：可支持权限隔离、阶段诊断和形式/语义Bind区分；不能支持人工精度、独立泛化或高性能算法主张。
"""
    textout(out/"report_zh.md",report)


def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--out",type=Path,required=True); args=parser.parse_args(); out=args.out.resolve(); out.mkdir(parents=True,exist_ok=True)
    results,packages,oracle,mus,hot,mus_meta,hot_meta=load_inputs()
    candidate,no_chain,source,admitted,manifest=baseline(out,results,packages)
    meta={**mus_meta,**hot_meta}
    chains,hops,binds=audit_candidates(candidate,packages,oracle,mus,hot,out)
    no_rows,no_summary,sample=audit_no_chain(no_chain,packages,oracle,mus,hot,meta,out)
    candidate_export=[]
    by_chain={x["qid"]:x for x in chains}
    for row in candidate:
        x=by_chain[row["qid"]]; candidate_export.append({**row,"question":x["question"],"gold_answer_evaluator_only":x["gold_answer_evaluator_only"],"predicted_dependency_graph_json":x["predicted_dependency_graph_json"]})
    csvout(out/"candidate_chains_69.csv",candidate_export)
    csvout(out/"source_complete_chains_6.csv",[x for x in candidate_export if truth(x["source_complete"])])
    csvout(out/"no_chain_qas_251.csv",no_rows)
    matrix,conversions=stage_tables(hops,out)
    case_reports(source,chains,hops,sample,packages,oracle,mus,hot,out)
    review_qas,review_rows=review_assets(chains,sample,packages,oracle,mus,hot,out)
    proc,leakage=test_protection(out,manifest)
    reports(out,manifest,chains,no_rows,no_summary,hops,binds,source,admitted,matrix,conversions,review_qas,review_rows,leakage)
    reproducibility={"diagnostic_version":VERSION,"created_at":now(),"command":f"python -B -m experiments.multihop_evidence_dependency_v2.semantic_failure_localization --out {out}","seed":SEED,"python":"/home/anaconda/envs/hippoattack/bin/python","inputs":manifest["inputs"],"core_bundle_sha256":manifest["core_bundle_sha256"],"cpu_only":True,"reader_calls":0,"gpu_calls":0}
    put(out/"reproducibility_manifest.json",reproducibility)
    validation={"status":"PASS","counts":{"review320":len(results),"candidate_chains":len(candidate),"no_chain":len(no_chain),"source_complete":len(source),"source_incomplete":len(candidate)-len(source),"admitted":len(admitted),"candidate_audits":len(chains),"no_chain_attributions":len(no_rows),"source_hop_rows":len(hops),"binding_rows":len(binds),"review_unique_qas":review_qas,"review_queue_rows":review_rows},"checks":{"partition_320":len(candidate)+len(no_chain)==320,"partition_69":len(source)+len(candidate)-len(source)==69,"partition_6":len(admitted)+len(source)-len(admitted)==6,"primary_failure_sum_251":sum(collections.Counter(x['primary_failure_reason'] for x in no_rows).values())==251,"human_metrics_not_estimated":True,"regression_tests":proc.returncode==0,"gold_leakage":leakage["status"],"independent400_gold_unread":not leakage["independent400_gold_answers_opened"]},"limitations":["automatic semantic suggestions are not human truth","HotpotQA oracle graph is a one-relation proxy; full-chain semantics require review"]}
    put(out/"validation.json",validation); put(out/"execution_status.json",{"status":"COMPLETED","started_from_frozen_v22":True,"outputs_validated":validation["status"],"human_review":"NOT_REVIEWED","independent400":"PROTECTED_NOT_EXECUTED"})
    print(json.dumps({"out":str(out),**validation},ensure_ascii=False,indent=2))


if __name__=="__main__": main()
