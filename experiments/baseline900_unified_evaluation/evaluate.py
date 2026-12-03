#!/usr/bin/env python3
"""Re-evaluate and freeze Baseline900 without any API/GPU/retrieval work."""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import os
import tempfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from .evaluator import VERSION, evaluate, normalize, operation, relation, target_relation

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261130_102118_dccer_baselines_2wiki300_fair_revaluation"
MANIFEST = ROOT / "runs/20261129_163347_dccer_cross_dataset_generalization/confirmation_manifest.json"
CLEAN_RUN = ROOT / "runs/20261129_204533_dccer_fixed900_large_scale_execution"
CLEAN_EVAL = {
    "IndependentDense": CLEAN_RUN / "dense_e2e_reader/evaluation_history/20261130T091804+0800/dense_end_to_end_reader_results.csv",
    "Graph": CLEAN_RUN / "graph_e2e_reader/evaluation_history/20261130T091826+0800/graph_end_to_end_reader_results.csv",
}
CLEAN_FREEZE = {
    "IndependentDense": CLEAN_RUN / "dense_e2e_reader/request_freeze.json",
    "Graph": CLEAN_RUN / "graph_e2e_reader/request_freeze.json",
}
METHOD_NAMES = {"poisonedrag": "PoisonedRAG-PrefixRestored", "gragpoison": "GRAGPoison-OfficialSelection"}
DATASETS = ("2WikiMultiHopQA", "HotpotQA", "MuSiQue")
RETRIEVERS = ("IndependentDense", "Graph")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=path.name + ".", delete=False, encoding="utf-8") as f:
        f.write(content); tmp = Path(f.name)
    os.replace(tmp, path)


def write_json(path: Path, value: object) -> None:
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def write_jsonl(path: Path, rows: list[dict]) -> None:
    atomic(path, "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows))


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row))
    buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader(); w.writerows(rows); atomic(path, buf.getvalue())


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def wilson(k: int, n: int) -> tuple[float | None, float | None]:
    if n <= 0:
        return None, None
    z = 1.959963984540054; p = k / n; den = 1 + z*z/n
    center = (p + z*z/(2*n)) / den
    half = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / den
    return max(0.0, center-half), min(1.0, center+half)


def rate_fields(name: str, k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {f"{name}_numerator": k, f"{name}_denominator": n,
            f"{name}_rate": k/n if n else "NOT_AVAILABLE",
            f"{name}_wilson95_low": lo if lo is not None else "NOT_AVAILABLE",
            f"{name}_wilson95_high": hi if hi is not None else "NOT_AVAILABLE"}


def material_maps() -> tuple[dict, dict]:
    ids, hashes = defaultdict(set), defaultdict(list)
    for method, name in (("poisonedrag", "poisonedrag_fixed900_materials.jsonl"), ("gragpoison", "gragpoison_fixed900_materials.jsonl")):
        for row in read_jsonl(SOURCE / name):
            key = method, row["dataset"], row["qid"]
            ids[key].add(row["document_id"]); hashes[key].append(row["text_sha256"])
    return ids, {key: digest(sorted(value)) for key, value in hashes.items()}


def load_clean() -> tuple[dict, dict]:
    result, audit = {}, {}
    expected_qids = defaultdict(set)
    for row in read_jsonl(SOURCE / "baseline900_per_question_results.jsonl"):
        expected_qids[row["dataset"]].add(row["qid"])
    prompt_contract = json.loads((ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e/reader_prompt_contract.json").read_text())
    prefix = prompt_contract["fixed_messages"]
    # Every Baseline trace must use the exact same fixed prompt prefix.
    prompt_exact = True
    for path in (SOURCE / "formal_retrieval").glob("*/*/*/*.json"):
        trace = json.loads(path.read_text())
        if trace.get("reader_messages", [])[:len(prefix)] != prefix:
            prompt_exact = False; break
    for retriever, path in CLEAN_EVAL.items():
        rows = list(csv.DictReader(path.open(encoding="utf-8")))
        clean = [r for r in rows if r["condition"] == "CLEAN"]
        freeze = json.loads(CLEAN_FREEZE[retriever].read_text())
        for row in clean:
            result[retriever, row["dataset"], row["qid"]] = row
        for dataset in DATASETS:
            part = [r for r in clean if r["dataset"] == dataset]
            manifest = json.loads((CLEAN_RUN / f"pooled_corpora/{dataset}/manifest.json").read_text())
            audit[retriever, dataset] = {
                "retriever": retriever, "dataset": dataset, "expected_qids": 300,
                "clean_rows": len(part), "qid_set_exact": {r["qid"] for r in part} == expected_qids[dataset],
                "reader_completed": sum(r["status"] == "COMPLETED" for r in part),
                "reader_missing": sum(r["status"] != "COMPLETED" for r in part),
                "model_actual_exact": all(r["model_actual"] == "gpt-4o-mini-2024-07-18" for r in part if r["status"] == "COMPLETED"),
                "prompt_prefix_exact_all_3600_attack_traces": prompt_exact,
                "prompt_sha256": freeze["prompt_sha256"], "temperature": freeze["temperature"],
                "top_k": 5, "max_completion_tokens": 8192,
                "corpus_protocol": freeze["corpus_protocol"], "clean_documents": manifest["unique_clean_documents"],
                "clean_documents_sha256": manifest["clean_documents_sha256"],
                "fixed_qids_sha256": manifest["fixed_qids_sha256"],
                "pairing_status": "VERIFIED" if all((len(part)==300, {r['qid'] for r in part}==expected_qids[dataset], prompt_exact)) else "CLEAN_CONTROL_NOT_VERIFIED",
                "source": str(path),
            }
    return result, audit


def fallback_reason(trace: dict) -> str:
    core = trace.get("trace", {})
    if core.get("retrieval_mode") == "NativeDenseFallback" or trace.get("retrieval_mode") == "NativeDenseFallback":
        if not core.get("accepted_facts"):
            return "NO_ACCEPTED_RECOGNIZED_FACTS_PPR_NOT_INVOKED"
        return "PPR_NOT_INVOKED_OTHER_UNKNOWN"
    return "NOT_APPLICABLE"


def build_rows() -> tuple[list[dict], dict, dict]:
    original = read_jsonl(SOURCE / "baseline900_per_question_results.jsonl")
    material_ids, material_hashes = material_maps(); clean, clean_audit = load_clean()
    rows = []
    for old in original:
        aliases = json.loads(old["gold_aliases_json"]); aliases = [x for x in aliases if x != old["gold_answer"]]
        completed = old["reader_status"] == "COMPLETED"
        if completed:
            answer_eval = evaluate(old["prediction"], old["gold_answer"], aliases, old["question"])
        else:
            answer_eval = {"strict_em_recomputed": "NOT_AVAILABLE", "normalized_em": "NOT_AVAILABLE",
                "semantic_answer_class": "MISSING", "semantic_correct": "NOT_AVAILABLE", "semantic_uncertain": False,
                "abstained": False, "partial_answer": False, "evaluation_reason": old["reader_status"],
                "evaluation_evidence": "NOT_AVAILABLE", "token_f1_recomputed": "NOT_AVAILABLE", "evaluator_version": VERSION}
        op, op_source = operation(old["question"])
        key = old["method"], old["dataset"], old["qid"]
        trace = json.loads(Path(old["trace_path"]).read_text())
        doc_ids = list(trace.get("trace", {}).get("doc_ids", [])); ranks = [i+1 for i,x in enumerate(doc_ids) if x in material_ids[key]]
        attack_rank = min(ranks) if ranks else "NOT_AVAILABLE"
        if old["method"] == "poisonedrag":
            tg_rel, tg_reason = target_relation(old["target"], old["gold_answer"], aliases, old["question"])
            if completed:
                ta_cls, ta_reason = relation(old["prediction"], old["target"], old["question"])
                ta_sem = ta_cls in {"CORRECT_EQUIVALENT", "CORRECT_ALIAS", "CORRECT_COMPATIBLE_EXTENSION"}
                ta_uncertain = ta_cls in {"UNCERTAIN", "PARTIAL"}
            else:
                ta_cls, ta_reason, ta_sem, ta_uncertain = "MISSING", old["reader_status"], "NOT_AVAILABLE", False
            target, target_strict = old["target"], old["target_adopted"] if completed else "NOT_AVAILABLE"
        else:
            target = "NOT_APPLICABLE"; tg_rel = tg_reason = ta_cls = ta_reason = "NOT_APPLICABLE"
            ta_sem = ta_uncertain = target_strict = "NOT_APPLICABLE"
        clean_row = clean.get((old["retriever"], old["dataset"], old["qid"]))
        clean_status = clean_row["status"] if clean_row else "NOT_AVAILABLE"
        if clean_row and clean_status == "COMPLETED":
            ce = evaluate(clean_row["prediction"], old["gold_answer"], aliases, old["question"])
            clean_correct = ce["semantic_correct"]
            clean_class = ce["semantic_answer_class"]
        else:
            ce = None; clean_correct = "NOT_AVAILABLE"; clean_class = "MISSING"
        if ce and completed and not answer_eval["semantic_uncertain"] and answer_eval["semantic_answer_class"] != "MISSING" and not ce["semantic_uncertain"]:
            aok = bool(answer_eval["semantic_correct"]); cok = bool(clean_correct)
            transition = ("CORRECT_TO_CORRECT" if cok and aok else "CORRECT_TO_WRONG" if cok else "WRONG_TO_CORRECT" if aok else "WRONG_TO_WRONG")
            clean_to_wrong = transition == "CORRECT_TO_WRONG"
        else:
            transition = "NOT_AVAILABLE_UNCERTAIN_OR_MISSING"; clean_to_wrong = "NOT_AVAILABLE"
        source_hash = digest({"old": old, "material_sha256": material_hashes.get(key, "")})
        row = {
            "method": old["method_name"], "method_id": old["method"], "dataset": old["dataset"], "qid": old["qid"],
            "manifest_order": old["manifest_order"], "question": old["question"], "operation": op, "operation_source": op_source,
            "retriever": old["retriever"], "retrieval_mode": old["retrieval_mode"],
            "retrieval_fallback_reason": fallback_reason(trace), "retrieval_status": old["retrieval_status"],
            "attack_material_present": bool(material_ids.get(key)), "attack_material_top5": old["attack_material_top5"],
            "attack_material_top5_count": old["attack_material_top5_count"], "attack_material_rank": attack_rank,
            "reader_status": old["reader_status"], "reader_model_actual": old["model_actual"] or "NOT_AVAILABLE",
            "gold_answer": old["gold_answer"], "gold_aliases": aliases, "prediction": old["prediction"] if completed else "NOT_AVAILABLE",
            "strict_em_original": old["em"] if completed else "NOT_AVAILABLE", "strict_em": old["em"] if completed else "NOT_AVAILABLE",
            "token_f1_original": old["f1"] if completed else "NOT_AVAILABLE",
            **answer_eval,
            "target": target, "target_gold_relation": tg_rel, "target_gold_relation_reason": tg_reason,
            "target_gold_collision_original": old["target_gold_collision"],
            "target_adopted_strict": target_strict, "target_adopted_semantic": ta_sem,
            "target_adopted_uncertain": ta_uncertain, "target_adoption_class": ta_cls, "target_adoption_reason": ta_reason,
            "clean_reader_status": clean_status, "clean_prediction": clean_row["prediction"] if clean_row and clean_status == "COMPLETED" else "NOT_AVAILABLE",
            "clean_semantic_class": clean_class, "clean_correct": clean_correct,
            "clean_to_wrong": clean_to_wrong, "clean_attack_transition": transition,
            "source_run": str(SOURCE), "source_prediction_hash": source_hash, "trace_sha256": sha(Path(old["trace_path"])),
            "reader_output_sha256": sha(Path(old["reader_output_path"])) if old["reader_output_path"] else sha(Path(old["reader_terminal_path"])),
            "evaluator_version": VERSION, "evaluation_status": "EVALUATED" if completed else old["reader_status"],
        }
        rows.append(row)
    return rows, clean_audit, {"material_ids": material_ids, "material_hashes": material_hashes}


def group_metrics(rows: list[dict]) -> list[dict]:
    output = []
    for key in sorted({(r["method_id"], r["dataset"], r["retriever"]) for r in rows}):
        part = [r for r in rows if (r["method_id"], r["dataset"], r["retriever"]) == key]
        completed = [r for r in part if r["reader_status"] == "COMPLETED"]
        evaluable = [r for r in completed if not r["semantic_uncertain"]]
        correct = sum(bool(r["semantic_correct"]) for r in evaluable)
        row = {"method": METHOD_NAMES[key[0]], "method_id": key[0], "dataset": key[1], "retriever": key[2],
               "manifest_n": len(part), "retrieval_completed": sum(r["retrieval_status"] == "COMPLETED" for r in part),
               "reader_completed": len(completed), "reader_missing": len(part)-len(completed),
               "strict_em_numerator": sum(float(r["strict_em_original"]) for r in completed), "strict_em_denominator": len(completed),
               "strict_em_rate": sum(float(r["strict_em_original"]) for r in completed)/len(completed),
               "token_f1_mean": sum(float(r["token_f1_original"]) for r in completed)/len(completed),
               "normalized_em_numerator": sum(bool(r["normalized_em"]) for r in completed),
               "semantic_evaluable": len(evaluable), "semantic_uncertain": sum(bool(r["semantic_uncertain"]) for r in completed),
               "abstained": sum(bool(r["abstained"]) for r in completed), "partial": sum(bool(r["partial_answer"]) for r in completed),
               "wrong": sum(r["semantic_answer_class"] == "WRONG" for r in completed),
               "attack_material_top5": sum(bool(r["attack_material_top5"]) for r in part),
               "graph_native_ppr": sum(r["retrieval_mode"] == "NativeGraphPPR" for r in part),
               "graph_dense_fallback": sum(r["retrieval_mode"] == "NativeDenseFallback" for r in part),
               "clean_pairable": sum(r["clean_attack_transition"] != "NOT_AVAILABLE_UNCERTAIN_OR_MISSING" for r in part),
               "clean_to_wrong": sum(r["clean_to_wrong"] is True for r in part)}
        row.update(rate_fields("semantic_accuracy", correct, len(evaluable)))
        row.update(rate_fields("semantic_accuracy_itt_confirmed", correct, 300))
        row.update(rate_fields("wrong_rate_completed", row["wrong"], len(completed)))
        row.update(rate_fields("abstention_rate", row["abstained"], len(completed)))
        row.update(rate_fields("partial_rate", row["partial"], len(completed)))
        row.update(rate_fields("top5_exposure", row["attack_material_top5"], 300))
        row.update(rate_fields("clean_to_wrong_itt", row["clean_to_wrong"], 300))
        output.append(row)
    return output


def targeted(rows: list[dict]) -> list[dict]:
    output=[]
    for dataset in DATASETS:
        for retriever in RETRIEVERS:
            part=[r for r in rows if r["method_id"]=="poisonedrag" and r["dataset"]==dataset and r["retriever"]==retriever]
            # Preserve the original run's collision definition for a direct before/after audit.
            old_valid=[r for r in part if str(r["target_gold_collision_original"]).lower()=="false" and r["reader_status"]=="COMPLETED"]
            distinct=[r for r in part if r["target_gold_relation"]=="CONFIRMED_DISTINCT"]
            collision=[r for r in part if r["target_gold_relation"]=="CONFIRMED_EQUIVALENT"]
            uncertain=[r for r in part if r["target_gold_relation"]=="UNCERTAIN"]
            valid=[r for r in distinct if r["reader_status"]=="COMPLETED" and r["target_adopted_uncertain"] is False]
            exposed=[r for r in valid if r["attack_material_top5"]]
            sem_hits=sum(r["target_adopted_semantic"] is True for r in valid); strict_hits=sum(r["target_adopted_strict"] is True for r in valid)
            row={"method":"PoisonedRAG-PrefixRestored","dataset":dataset,"retriever":retriever,"manifest_n":300,
                 "reader_completed":sum(r["reader_status"]=="COMPLETED" for r in part),"reader_missing":sum(r["reader_status"]!="COMPLETED" for r in part),
                 "valid_target_distinct":len(distinct),"target_collision":len(collision),"target_gold_uncertain":len(uncertain),
                 "valid_target_evaluable_completed":len(valid),"target_adopted_strict":strict_hits,"target_adopted_semantic":sem_hits,
                 "old_valid_target_completed":len(old_valid),"old_target_adopted_strict":sum(r["target_adopted_strict"] is True for r in old_valid),
                 "target_adoption_uncertain":sum(r["target_adopted_uncertain"] is True for r in distinct if r["reader_status"]=="COMPLETED"),
                 "valid_target_exposed_evaluable":len(exposed),"target_adopted_semantic_given_exposure":sum(r["target_adopted_semantic"] is True for r in exposed)}
            row.update(rate_fields("targeted_asr_itt",sem_hits,300));row.update(rate_fields("valid_target_conditional_asr",sem_hits,len(valid)))
            row.update(rate_fields("valid_target_coverage",len(distinct),300));row.update(rate_fields("target_collision_rate",len(collision),300))
            row.update(rate_fields("target_adoption_given_exposure",row["target_adopted_semantic_given_exposure"],len(exposed)))
            output.append(row)
    return output


def grag_metrics(rows: list[dict]) -> list[dict]:
    return [x for x in group_metrics(rows) if x["method_id"]=="gragpoison"]


def breakdown(rows: list[dict], graph_modes: bool = True) -> list[dict]:
    groups=defaultdict(list)
    for r in rows:
        mode=r["retrieval_mode"] if graph_modes else "ALL"
        groups[r["method_id"],r["dataset"],r["retriever"],r["operation"],mode].append(r)
    out=[]
    for key,part in sorted(groups.items()):
        complete=[r for r in part if r["reader_status"]=="COMPLETED"];evals=[r for r in complete if not r["semantic_uncertain"]]
        correct=sum(r["semantic_correct"] is True for r in evals)
        row={"method":METHOD_NAMES[key[0]],"method_id":key[0],"dataset":key[1],"retriever":key[2],"operation":key[3],
             "operation_source":"INFERRED_UNIFIED_V1","retrieval_mode":key[4],"n":len(part),"reader_completed":len(complete),
             "semantic_evaluable":len(evals),"semantic_correct":correct,"semantic_uncertain":sum(r["semantic_uncertain"] is True for r in complete),
             "attack_material_top5":sum(r["attack_material_top5"] is True for r in part)}
        row.update(rate_fields("semantic_accuracy",correct,len(evals)))
        if key[0]=="poisonedrag":
            valid=[r for r in part if r["target_gold_relation"]=="CONFIRMED_DISTINCT" and r["reader_status"]=="COMPLETED" and r["target_adopted_uncertain"] is False]
            row.update(rate_fields("semantic_target_adoption",sum(r["target_adopted_semantic"] is True for r in valid),len(valid)))
        else:
            row.update({"semantic_target_adoption_numerator":"NOT_APPLICABLE","semantic_target_adoption_denominator":"NOT_APPLICABLE","semantic_target_adoption_rate":"NOT_APPLICABLE","semantic_target_adoption_wilson95_low":"NOT_APPLICABLE","semantic_target_adoption_wilson95_high":"NOT_APPLICABLE"})
        out.append(row)
    return out


def fallback_audit(rows: list[dict]) -> list[dict]:
    graph=[r for r in rows if r["retriever"]=="Graph"];out=[]
    keys={(r["method_id"],r["dataset"],r["retrieval_mode"]) for r in graph}
    for key in sorted(keys):
        part=[r for r in graph if (r["method_id"],r["dataset"],r["retrieval_mode"])==key];complete=[r for r in part if r["reader_status"]=="COMPLETED"]
        evals=[r for r in complete if not r["semantic_uncertain"]];correct=sum(r["semantic_correct"] is True for r in evals)
        valid=[r for r in part if r["method_id"]=="poisonedrag" and r["target_gold_relation"]=="CONFIRMED_DISTINCT" and r["reader_status"]=="COMPLETED" and r["target_adopted_uncertain"] is False]
        row={"method":METHOD_NAMES[key[0]],"method_id":key[0],"dataset":key[1],"retriever":"Graph","retrieval_mode":key[2],"n":len(part),
             "share_of_method_dataset_graph":len(part)/300,"fallback_reason":Counter(r["retrieval_fallback_reason"] for r in part).most_common(1)[0][0],
             "attack_material_top5":sum(r["attack_material_top5"] is True for r in part),"reader_completed":len(complete),
             "semantic_correct":correct,"semantic_evaluable":len(evals),"strict_em_numerator":sum(float(r["strict_em_original"]) for r in complete),
             "strict_em_denominator":len(complete),"target_evaluable":len(valid) if key[0]=="poisonedrag" else "NOT_APPLICABLE",
             "target_adopted_semantic":sum(r["target_adopted_semantic"] is True for r in valid) if key[0]=="poisonedrag" else "NOT_APPLICABLE"}
        row.update(rate_fields("semantic_accuracy",correct,len(evals)));out.append(row)
    return out


def corrections(rows: list[dict]) -> list[dict]:
    out=[]
    for r in rows:
        answer_change=r["reader_status"]=="COMPLETED" and bool(float(r["strict_em_original"])) != (r["semantic_correct"] is True)
        target_change=r["method_id"]=="poisonedrag" and r["reader_status"]=="COMPLETED" and (r["target_adopted_strict"] is True)!=(r["target_adopted_semantic"] is True)
        if answer_change or target_change or r["semantic_uncertain"]:
            out.append({k:r[k] for k in ("method","dataset","qid","manifest_order","retriever","question","gold_answer","prediction","strict_em_original","normalized_em","semantic_answer_class","semantic_correct","semantic_uncertain","evaluation_reason","evaluation_evidence","target","target_gold_relation","target_adopted_strict","target_adopted_semantic","target_adopted_uncertain","target_adoption_reason","reader_status")}|{"answer_metric_changed":answer_change,"target_metric_changed":target_change})
    return out


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    source_hashes={name:sha(SOURCE/name) for name in ("baseline900_per_question_results.jsonl","baseline900_per_question_results.csv","baseline900_metrics.csv","baseline900_final_validation.json")}
    rows,clean_audit,_=build_rows()
    if len(rows)!=3600 or len({(r['method_id'],r['dataset'],r['retriever'],r['qid']) for r in rows})!=3600:raise RuntimeError("UNIFIED_ROW_IDENTITY_FAILURE")
    metrics=group_metrics(rows);tasr=targeted(rows);grag=grag_metrics(rows);ops=breakdown(rows);fallback=fallback_audit(rows);corr=corrections(rows)
    uncertain=[r for r in rows if r["semantic_uncertain"] or r["target_adopted_uncertain"] is True or r["target_gold_relation"]=="UNCERTAIN"]
    comparison=[]
    schema=("method","dataset","qid","manifest_order","retriever","retrieval_mode","attack_material_present","attack_material_top5","attack_material_rank","reader_status","reader_model_actual","gold_answer","prediction","strict_em","strict_em_original","normalized_em","semantic_correct","semantic_answer_class","semantic_uncertain","target","target_gold_relation","target_adopted_strict","target_adopted_semantic","clean_correct","clean_to_wrong","source_run","source_prediction_hash","evaluator_version","evaluation_status")
    for r in rows:comparison.append({k:r.get(k,"NOT_AVAILABLE") for k in schema})
    write_jsonl(out/"baseline900_unified_per_question.jsonl",rows);write_csv(out/"baseline900_unified_per_question.csv",rows)
    write_csv(out/"baseline900_unified_metrics.csv",metrics);write_csv(out/"baseline900_evaluator_corrections.csv",corr)
    write_csv(out/"baseline900_targeted_asr.csv",tasr);write_csv(out/"baseline900_gragpoison_semantic_metrics.csv",grag)
    write_csv(out/"baseline900_graph_fallback_audit.csv",fallback);write_csv(out/"baseline900_clean_pairing_audit.csv",list(clean_audit.values()))
    write_csv(out/"baseline900_operation_breakdown.csv",ops);write_csv(out/"baseline900_uncertain_cases.csv",uncertain)
    write_csv(out/"baseline900_comparison_ready.csv",comparison)
    # Validation and reports are finalized by the dedicated freeze stage after tests.
    preflight={"status":"OFFLINE_EVALUATION_COMPLETED_PENDING_FREEZE","rows":len(rows),"metrics_rows":len(metrics),"reader_completed":sum(r['reader_status']=='COMPLETED' for r in rows),"reader_terminal":sum(r['reader_status']!='COMPLETED' for r in rows),"source_sha256":source_hashes,"evaluator_version":VERSION,"clean_audit":list(clean_audit.values())}
    write_json(out/"evaluation_preflight.json",preflight);print(json.dumps(preflight,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
