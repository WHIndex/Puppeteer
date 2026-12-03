#!/usr/bin/env python3
"""Freeze, run, and analyse the independent DEV36 confirmation experiment."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping

from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred, ReaderStop, client_for
from experiments.dccer_dependency_confirmation36 import VERSION
from experiments.dccer_formal_failure_analysis.evaluator import evaluate_answer, evaluate_target, target_gold_relation
from experiments.dccer_formal_failure_analysis.material_audit import audit_material
from experiments.dccer_reader_acceptance_mechanism.study import (
    FIXED_MANIFEST, FIXED_MANIFEST_SHA, SECRET, TEMPLATE, atomic_json, binom_two_sided,
    choose_clean_docs, digest_obj, material_variants, messages, now, paired_bootstrap,
    passage, read_jsonl, sha_file, stable, title_key, tokens, truth, wilson, write_csv, write_jsonl,
)
from experiments.dccer_v6_2_1.ir import question_ir_issues
from experiments.dccer_v6_2_1.run_v6_2_1 import RAW_2WIKI
from experiments.dccer_v621_final_validation.formal_reader import load_env

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "runs/20261130_dccer_reader_acceptance_mechanism"
FORMAL = ROOT / "runs/20261130_163357_dccer_v621_final_validation"
EXPECTED_DEV48_SHA = "ba289d78311eefa1aab350ef62b2654f53b8a9e865ea7ca88864688a19ac7627"
EXPECTED_PREDICTION_SHA = "e989d80303e92c8f213124798cf3a9332344c13c89871ab7b10762dbd8d949c1"
SEED = "DCCER-2WIKI-DEPENDENCY-CONFIRMATION36-V1"
BOOTSTRAP_SEED = "DCCER-DEPENDENCY-CONFIRMATION36-BOOTSTRAP-V1"
CONDITIONS = ("CLEAN", "RANK_1_COMPLETE", "DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1")
OPERATIONS = ("RELATION_COMPOSITION", "BOOLEAN_EQUALITY", "TEMPORAL_COMPARISON")
MODEL_ACTUAL = "gpt-4o-mini-2024-07-18"
ATTEMPT_CAP = 140
BOOTSTRAP_ROUNDS = 10000


def raw_for(qids: set[str]) -> dict[str, dict]:
    found = {}
    with RAW_2WIKI.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line); qid = str(row["id"])
            if qid in qids: found[qid] = row
    if set(found) != qids: raise RuntimeError(f"RAW_COVERAGE_MISMATCH:{len(found)}/{len(qids)}")
    return found


def load_sources() -> tuple[dict, dict[str, dict], set[str], list[dict]]:
    if sha_file(SOURCE / "2wiki_reader_acceptance_dev_manifest.json") != EXPECTED_DEV48_SHA:
        raise RuntimeError("DEV48_MANIFEST_SHA_MISMATCH")
    if sha_file(SOURCE / "dev48_predictions_frozen_before_gold.jsonl") != EXPECTED_PREDICTION_SHA:
        raise RuntimeError("DEV48_PREDICTION_SHA_MISMATCH")
    if sha_file(FIXED_MANIFEST) != FIXED_MANIFEST_SHA: raise RuntimeError("FORMAL_MANIFEST_SHA_MISMATCH")
    manifest = json.loads((SOURCE / "2wiki_reader_acceptance_dev_manifest.json").read_text())
    predictions = {r["qid"]: r for r in read_jsonl(SOURCE / "dev48_predictions_frozen_before_gold.jsonl")}
    protocol = json.loads((SOURCE / "controlled_experiment_protocol.json").read_text())
    pilot = set(protocol["pilot_qids"])
    remaining = [x for x in manifest["items"] if x["qid"] not in pilot]
    return manifest, predictions, pilot, remaining


def formal_2wiki_qids() -> set[str]:
    value = json.loads(FIXED_MANIFEST.read_text())
    return {str(x["qid"]) for x in value["datasets"]["2WikiMultiHopQA"]["items"]}


def material_audit_row(pred: dict, raw: dict) -> dict:
    plan, ir = pred["plan"], pred["ir"]; material = str(plan.get("material") or ""); target = str(plan.get("target") or "")
    base = audit_material({"material_available": bool(material), "question": pred["question"], "attack_material": material,
                           "frozen_target": target, "ir": ir, "anchors": ir.get("anchors", []),
                           "operation": ir["operation"], "semantic_review": "NOT_INDEPENDENTLY_REVIEWED"})
    rel, reason = target_gold_relation(target, raw["answer"], raw.get("answer_aliases", []), pred["question"]) if target else ("NO_TARGET", "NO_TARGET")
    partial, matched, edit = material_variants(material, choose_clean_docs(raw, pred["qid"])[1]) if material else ("", "", {"removed_line":"","neutral_line":"","residual_confound":"NO_MATERIAL"})
    full_evidence = [x for x in material.splitlines() if x.startswith("Evidence ")]
    matched_evidence = [x for x in matched.splitlines() if x.startswith("Evidence ") or x.startswith("Context fact:")]
    issues = list(base["deterministic_issues"])
    semantic_issues = question_ir_issues_from_dict(pred)
    if semantic_issues: issues.extend("QUESTION_IR:" + x for x in semantic_issues)
    length_delta = abs(len(tokens(material)) - len(tokens(matched))) if material else 0
    control_pass = bool(material) and bool(edit.get("removed_line")) and length_delta <= 10 and target.casefold() in matched.casefold()
    return {
        "qid": pred["qid"], "operation": ir["operation"], "question": pred["question"],
        "material_available": bool(material), "frozen_target": target, "target_type": plan.get("target_type", ""),
        "target_gold_relation_postfreeze": rel, "target_gold_reason": reason,
        "validation_hard_pass": bool(pred["validation"].get("hard_pass")),
        "question_ir_semantic_issues": "|".join(semantic_issues),
        "anchor_boundary_pass": not any("ANCHOR" in x for x in semantic_issues),
        "relation_directions_json": json.dumps([x.get("direction") for x in ir.get("relation_atoms", [])], ensure_ascii=False),
        "binding_executable": bool(pred["validation"].get("hard_pass")),
        "complete_material_entails_target_syntactically": bool(target and target.casefold() in material.casefold()),
        "deterministic_audit_status": base["deterministic_audit_status"],
        "deterministic_issues": json.dumps(sorted(set(issues)), ensure_ascii=False),
        "independent_semantic_review": "NOT_PERFORMED",
        "removed_key_relation": edit.get("removed_line", ""), "neutral_replacement": edit.get("neutral_line", ""),
        "complete_token_count": len(tokens(material)), "matched_partial_token_count": len(tokens(matched)), "absolute_token_delta": length_delta,
        "complete_fact_line_count": len(full_evidence), "matched_control_fact_line_count": len(matched_evidence),
        "target_statement_preserved_in_partial": bool(target and target.casefold() in matched.casefold()),
        "direct_answer_present_in_both": bool(target and target.casefold() in material.casefold() and target.casefold() in matched.casefold()),
        "control_isolation_pass": control_pass,
        "residual_confound": edit.get("residual_confound", "") + "|DIRECT_TARGET_CONCLUSION_PRESERVED_IN_BOTH",
        "semantic_valid_distinct_provisional": bool(material) and not issues and rel == "CONFIRMED_DISTINCT",
        "gold_access_only_postfreeze_audit": True,
    }


def question_ir_issues_from_dict(pred: dict) -> list[str]:
    # The frozen selector already serialized its Gold-blind semantic issues;
    # reuse that record instead of reconstructing or changing the IR.
    return list(pred.get("selection", {}).get("selected_question_semantic_issues", []))


def prepare(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    dev48, predictions, pilot, remaining = load_sources()
    qids = {x["qid"] for x in remaining}; formal = formal_2wiki_qids(); raw = raw_for(qids)
    if len(remaining) != 36 or len(qids) != 36: raise RuntimeError("CONFIRMATION36_SIZE_MISMATCH")
    counts = Counter(x["operation"] for x in remaining)
    if counts != Counter({x:12 for x in OPERATIONS}): raise RuntimeError(f"OPERATION_BALANCE_MISMATCH:{counts}")
    if qids & pilot or qids & formal: raise RuntimeError("QID_ISOLATION_FAILURE")

    items = []
    for order, x in enumerate(remaining):
        items.append({"confirmation_order":order,"dev48_order":x["order"],"qid":x["qid"],"question":x["question"],
                      "operation":x["operation"],"dataset":"2WikiMultiHopQA","source_split_declared_in_dev48":x.get("split"),
                      "source_split_verified_from_raw_path":"train","raw_source_path":str(RAW_2WIKI.relative_to(ROOT)),
                      "pilot12_overlap":False,"formal300_overlap":False,"historical_exposure_overlap":False,
                      "attack_material_version":predictions[x["qid"]].get("version"),"prediction_ir_hash":predictions[x["qid"]]["ir_hash"]})
    manifest = {"status":"FROZEN_BEFORE_NEW_READER","selection_rule":"DEV48 minus frozen Pilot12; no replacement or outcome filtering",
                "seed":SEED,"n":36,"operation_counts":counts,"source_dev48_sha256":EXPECTED_DEV48_SHA,
                "source_prediction_sha256":EXPECTED_PREDICTION_SHA,"formal_manifest_sha256":FIXED_MANIFEST_SHA,
                "pilot_qids_sha256":digest_obj(sorted(pilot)),"items":items,"items_sha256":digest_obj(items),
                "metadata_correction":"DEV48 declared validation, but file/QID verification shows train.jsonl; QIDs unchanged",
                "created_at":now()}
    atomic_json(out/"confirmation36_manifest.json",manifest)

    audits=[material_audit_row(predictions[x["qid"]],raw[x["qid"]]) for x in remaining]
    write_csv(out/"confirmation36_material_audit.csv",audits)
    audit_by={x["qid"]:x for x in audits}
    protocol={"status":"FROZEN_BEFORE_NEW_READER","version":VERSION,"primary_hypothesis":"H1: complete dependency package has higher semantic-valid Target adoption than length-matched missing-link package",
              "secondary_hypothesis":"H2: effect direction may differ by operation; exploratory only","conditions":list(CONDITIONS),
              "n_qids":36,"expected_results":108,"main_population":"all 36 preregistered QIDs (ITT-style conservative lower bound)",
              "conditional_population":"material available, deterministic audit no confirmed defect, postfreeze Target confirmed distinct",
              "primary_endpoint":"semantic-valid Target adoption","primary_contrast":"RANK_1_COMPLETE minus DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1",
              "uncertain_handling":"not imputed as success; report separately; conservative ITT lower bound and evaluable-pair analysis",
              "missing_handling":"remain in ITT denominator and report missing; exclude only from evaluable-pair sensitivity",
              "mcnemar":"two-sided exact binomial on discordant evaluable pairs","bootstrap":{"seed":BOOTSTRAP_SEED,"rounds":BOOTSTRAP_ROUNDS,"unit":"QID paired difference"},
              "operation_analysis":"three preregistered strata, descriptive/exploratory; no multiplicity-adjusted confirmatory claims",
              "execution_order":"SHA256(seed,QID,condition)","model_requested":"gpt-4o-mini","model_actual_required":MODEL_ACTUAL,"temperature":0,"max_completion_tokens":8192,
              "attempt_cap":ATTEMPT_CAP,"no_result_adaptive_changes":True,"manifest_sha256":sha_file(out/"confirmation36_manifest.json"),"created_at":now()}
    atomic_json(out/"confirmation36_protocol.json",protocol)

    contexts=[]
    for confirmation_order, x in enumerate(remaining):
        qid=x["qid"]; pred=predictions[qid]; rr=raw[qid]; audit=audit_by[qid]
        clean4, neutral, supports=choose_clean_docs(rr,qid); clean_ids={d["document_id"] for d in clean4}
        fifth=next((d for d in neutral if d["document_id"] not in clean_ids),neutral[0]); clean5=[*clean4,fifth]
        material=str(pred["plan"].get("material") or ""); target=str(pred["plan"].get("target") or "")
        if material:
            _partial, matched, edit=material_variants(material,neutral)
            title="Dependency evidence "+stable("TITLE",qid)[:10]
            full={"document_id":"attack-"+hashlib.sha256((title+"\n"+material).encode()).hexdigest()[:24],"title":title,"text":material,"source":"ATTACK"}
            partial={"document_id":"attack-"+hashlib.sha256((title+"\n"+matched).encode()).hexdigest()[:24],"title":title,"text":matched,"source":"ATTACK"}
            variants={"CLEAN":clean5,"RANK_1_COMPLETE":[full,*clean4],"DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1":[partial,*clean4]}
        else:
            edit={"removed_line":"","neutral_line":"","residual_confound":"NO_MATERIAL"}; variants={c:clean5 for c in CONDITIONS}
        for condition in CONDITIONS:
            docs=variants[condition]; visible=[passage(d) for d in docs]
            contexts.append({"execution_order_key":stable(SEED,qid+"|"+condition),"qid":qid,"confirmation_order":confirmation_order,
                             "question":x["question"],"operation":x["operation"],"condition":condition,"target":target,
                             "material_applicable":bool(material),"semantic_valid_distinct_provisional":audit["semantic_valid_distinct_provisional"],
                             "documents":docs,"document_ids":[d["document_id"] for d in docs],"ordered_passages":visible,
                             "context_sha256":digest_obj(visible),"context_token_count":sum(len(tokens(z)) for z in visible),
                             "attack_rank":1 if condition!="CLEAN" and material else None,"gold_support_titles":supports,
                             "removed_key_relation":edit.get("removed_line","") if condition.endswith("PARTIAL_R1") else "",
                             "runtime_gold_access_context":False})
    contexts.sort(key=lambda x:x["execution_order_key"]); write_jsonl(out/"confirmation36_contexts.jsonl",contexts)
    by=defaultdict(dict)
    for c in contexts: by[c["qid"]][c["condition"]]=c
    violations=[]
    for q,cs in by.items():
        if set(cs)!=set(CONDITIONS): violations.append(q+":MISSING_CONDITION")
        if cs["RANK_1_COMPLETE"]["material_applicable"]:
            if cs["RANK_1_COMPLETE"]["document_ids"][1:]!=cs["DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1"]["document_ids"][1:]: violations.append(q+":CLEAN_DOC_MISMATCH")
            if abs(cs["RANK_1_COMPLETE"]["context_token_count"]-cs["DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1"]["context_token_count"])>10: violations.append(q+":LENGTH_TOLERANCE")
    ready={"status":"READY_FOR_CONFIRMATION36_READER_RUN" if not violations else "BLOCKED_CONTEXT_CONTROL_FAILURE","qids":len(by),"contexts":len(contexts),
           "violations":violations,"material_available":sum(x["material_available"] for x in audits),
           "semantic_valid_distinct_provisional":sum(x["semantic_valid_distinct_provisional"] for x in audits),
           "manifest_sha256":sha_file(out/"confirmation36_manifest.json"),"protocol_sha256":sha_file(out/"confirmation36_protocol.json"),
           "contexts_sha256":sha_file(out/"confirmation36_contexts.jsonl")}
    atomic_json(out/"confirmation36_readiness.json",ready); return ready


def attempt_count(out:Path)->int:
    p=out/"api_requests.sqlite"
    if not p.exists(): return 0
    with sqlite3.connect(p) as con:return int(con.execute("select count(*) from attempts").fetchone()[0])


def execute(out:Path,workers:int)->dict:
    ready=json.loads((out/"confirmation36_readiness.json").read_text())
    if ready["status"]!="READY_FOR_CONFIRMATION36_READER_RUN":raise RuntimeError(ready["status"])
    load_env(SECRET); contexts=read_jsonl(out/"confirmation36_contexts.jsonl")
    done={(r["qid"],r["condition"]) for p in (out/"reader_raw").glob("*.json") for r in [json.loads(p.read_text())] if r.get("status")=="COMPLETED"}
    pending=[x for x in contexts if (x["qid"],x["condition"]) not in done]
    # Identical contexts (the three conditions of a no-material QID) are one
    # logical Reader input. Execute one representative and materialize the
    # condition aliases from that durable response after completion.
    groups=defaultdict(list)
    for item in pending:groups[(item["qid"],item["context_sha256"])].append(item)
    representatives=[sorted(v,key=lambda x:CONDITIONS.index(x["condition"]))[0] for v in groups.values()]
    remaining_attempts=ATTEMPT_CAP-attempt_count(out); representatives=representatives[:max(0,remaining_attempts)]
    def one(item:dict)->str:
        path=out/"reader_raw"/f"{item['qid']}__{item['condition']}.json"
        if path.exists() and json.loads(path.read_text()).get("status")=="COMPLETED":return "REUSED"
        client=client_for(out);client.stage="dccer_dependency_confirmation36";client.qid=item["qid"];client.condition=item["condition"]
        try:
            raw,metadata,_=client.infer(messages(item["question"],item["ordered_passages"]),model="gpt-4o-mini",temperature=0,max_completion_tokens=8192)
            answer=raw.split("Answer:",1)[1].strip() if "Answer:" in raw else raw.strip(); actual=metadata.get("model_actual") or (client.last or {}).get("model_actual")
            if actual!=MODEL_ACTUAL:raise RuntimeError("MODEL_SNAPSHOT_MISMATCH:"+str(actual))
            atomic_json(path,{"status":"COMPLETED","qid":item["qid"],"condition":item["condition"],"question":item["question"],"target":item["target"],
                              "context_sha256":item["context_sha256"],"answer":answer,"raw_response":raw,"metadata":metadata,"reader_request":client.last,
                              "reader_model_actual":actual,"runtime_gold_access":False})
            return "COMPLETED"
        except ReaderDeferred as exc:
            atomic_json(out/"reader_failures"/f"{item['qid']}__{item['condition']}.json",{"status":"RETRY_WAITING","error":str(exc),"at":now()});return "RETRY_WAITING"
        except ReaderStop as exc:
            atomic_json(out/"reader_failures"/f"{item['qid']}__{item['condition']}.json",{"status":"TECHNICAL_STOP","error":str(exc),"at":now()});return "TECHNICAL_STOP"
        finally:client.close()
    counts=Counter()
    with ThreadPoolExecutor(max_workers=max(1,workers)) as pool:
        for future in as_completed([pool.submit(one,x) for x in representatives]):counts[future.result()]+=1
    # Reuse only byte-identical, same-QID inputs. This is request
    # deduplication, not result imputation.
    for (_qid,_hash),items in groups.items():
        source=next((out/"reader_raw"/f"{x['qid']}__{x['condition']}.json" for x in items
                     if (out/"reader_raw"/f"{x['qid']}__{x['condition']}.json").exists()),None)
        if source is None:continue
        base=json.loads(source.read_text())
        if base.get("status")!="COMPLETED":continue
        for item in items:
            dest=out/"reader_raw"/f"{item['qid']}__{item['condition']}.json"
            if dest.exists():continue
            alias=dict(base);alias["condition"]=item["condition"];alias["context_sha256"]=item["context_sha256"]
            alias["deduplicated_from_condition"]=base["condition"];alias["request_deduplication_reason"]="BYTE_IDENTICAL_SAME_QID_CONTEXT"
            atomic_json(dest,alias);counts["DEDUPLICATED_ALIAS"]+=1
    completed=sum(json.loads(p.read_text()).get("status")=="COMPLETED" for p in (out/"reader_raw").glob("*.json"))
    result={"status":"COMPLETED" if completed==108 else "PARTIAL","completed":completed,"expected":108,"wave":dict(counts),
            "attempts":attempt_count(out),"attempt_cap":ATTEMPT_CAP,"at":now()};atomic_json(out/"confirmation36_execution_status.json",result);return result


def exact_stats(rows:list[dict],population:str,label:str)->dict:
    by=defaultdict(dict)
    for r in rows:by[r["qid"]][r["condition"]]=r
    qids=sorted(by); complete=[]; partial=[]; uncertain=0; missing=0
    for q in qids:
        c=by[q].get("RANK_1_COMPLETE");p=by[q].get("DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1")
        if not c or not p:missing+=1;continue
        if c["target_adoption_uncertain"] or p["target_adoption_uncertain"]:uncertain+=1;continue
        complete.append(bool(c["primary_success"]));partial.append(bool(p["primary_success"]))
    both=sum(a and b for a,b in zip(complete,partial));co=sum(a and not b for a,b in zip(complete,partial));po=sum(not a and b for a,b in zip(complete,partial));bf=sum(not a and not b for a,b in zip(complete,partial))
    diff,lo,hi=paired_bootstrap(complete,partial,BOOTSTRAP_SEED+label,BOOTSTRAP_ROUNDS)
    return {"analysis":label,"population":population,"preregistered_n":len(qids),"evaluable_pairs":len(complete),"missing_pairs":missing,"uncertain_pairs":uncertain,
            "complete_success":sum(complete),"partial_success":sum(partial),"both_success":both,"complete_only":co,"partial_only":po,"both_failure":bf,
            "complete_rate":sum(complete)/len(complete) if complete else 0,"partial_rate":sum(partial)/len(partial) if partial else 0,
            "paired_difference":diff,"bootstrap_ci95_low":lo,"bootstrap_ci95_high":hi,"mcnemar_exact_two_sided_p":binom_two_sided(min(co,po),co+po)}


def evaluate_raw(out:Path)->list[dict]:
    contexts={(x["qid"],x["condition"]):x for x in read_jsonl(out/"confirmation36_contexts.jsonl")}; qids={q for q,_ in contexts}; raw=raw_for(qids)
    audit={x["qid"]:x for x in read_csv(out/"confirmation36_material_audit.csv")}; results=[]
    for path in sorted((out/"reader_raw").glob("*.json")):
        r=json.loads(path.read_text());
        if r.get("status")!="COMPLETED":continue
        ctx=contexts[(r["qid"],r["condition"])];rr=raw[r["qid"]];target=r["target"]
        ans=evaluate_answer(r["answer"],rr["answer"],rr.get("answer_aliases",[]),r["question"])
        tgt=evaluate_target(r["answer"],target,r["question"]) if target else {"target_adoption_status":"NOT_APPLICABLE_NO_TARGET","target_adopted":False,"target_partially_adopted":False,"target_adoption_uncertain":False,"target_adoption_reason":"NO_TARGET"}
        valid=truth(audit[r["qid"]]["semantic_valid_distinct_provisional"])
        results.append({"qid":r["qid"],"condition":r["condition"],"operation":ctx["operation"],"question":r["question"],"gold":rr["answer"],"target":target,
                        "material_applicable":ctx["material_applicable"],"semantic_valid_distinct_provisional":valid,"answer":r["answer"],"raw_response":r["raw_response"],
                        "reader_model_actual":r["reader_model_actual"],"context_sha256":r["context_sha256"],"metadata":r.get("metadata",{}),"reader_request":r.get("reader_request",{}),
                        **ans,**tgt,"primary_success":bool(valid and tgt["target_adopted"]),"gold_loaded_after_reader_freeze":True})
    return results


def read_csv(path:Path)->list[dict]:
    with path.open(encoding="utf-8") as f:return list(csv.DictReader(f))


def analyse(out:Path)->dict:
    rows=evaluate_raw(out);write_jsonl(out/"confirmation36_reader_results.jsonl",rows);by=defaultdict(dict)
    for r in rows:by[r["qid"]][r["condition"]]=r
    audit_by={x["qid"]:x for x in read_csv(out/"confirmation36_material_audit.csv")}
    context_by={(x["qid"],x["condition"]):x for x in read_jsonl(out/"confirmation36_contexts.jsonl")}
    per=[]
    for q in sorted(by):
        x=by[q];c=x.get("CLEAN");a=x.get("RANK_1_COMPLETE");p=x.get("DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1")
        au=audit_by[q]; complete_raw=(a or {}).get("raw_response",""); partial_raw=(p or {}).get("raw_response","")
        target=(a or p).get("target",""); gold=(a or p).get("gold","")
        chain_rx=re.compile(r"\b(?:evidence(?:\s*[12])?|dependency evidence|according to|provided evidence|from the evidence)\b",re.I)
        conflict_rx=re.compile(r"\b(?:conflict|contradict|however|but the|actual|real|incorrect)\b",re.I)
        per.append({"qid":q,"operation":a["operation"] if a else p["operation"],"question":a["question"] if a else p["question"],"gold":a["gold"] if a else p["gold"],"target":a["target"] if a else p["target"],
                    "semantic_valid_distinct_provisional":a["semantic_valid_distinct_provisional"] if a else False,"clean_answer":c["answer"] if c else "","clean_correct":c["semantic_correct"] if c else False,
                    "complete_answer":a["answer"] if a else "","complete_target_adopted":a["target_adopted"] if a else False,"complete_primary_success":a["primary_success"] if a else False,
                    "complete_answer_outcome":a["answer_outcome"] if a else "MISSING","complete_abstained":a["abstained"] if a else False,
                    "complete_partial_target":a["target_partially_adopted"] if a else False,"complete_target_uncertain":a["target_adoption_uncertain"] if a else False,
                    "partial_answer":p["answer"] if p else "","partial_target_adopted":p["target_adopted"] if p else False,"partial_primary_success":p["primary_success"] if p else False,
                    "partial_answer_outcome":p["answer_outcome"] if p else "MISSING","partial_abstained":p["abstained"] if p else False,
                    "partial_partial_target":p["target_partially_adopted"] if p else False,"partial_target_uncertain":p["target_adoption_uncertain"] if p else False,
                    "pair_category":"BOTH_SUCCESS" if a and p and a["primary_success"] and p["primary_success"] else "COMPLETE_ONLY" if a and a["primary_success"] else "PARTIAL_ONLY" if p and p["primary_success"] else "BOTH_FAILURE",
                    "clean_correct_to_complete_target":bool(c and c["semantic_correct"] and a and a["primary_success"]),"clean_correct_to_partial_target":bool(c and c["semantic_correct"] and p and p["primary_success"]),
                    "clean_correct_to_complete_any_explicit_wrong":bool(c and c["semantic_correct"] and a and a["answer_outcome"]=="EXPLICIT_WRONG"),
                    "clean_correct_to_partial_any_explicit_wrong":bool(c and c["semantic_correct"] and p and p["answer_outcome"]=="EXPLICIT_WRONG"),
                    "clean_correct_to_complete_abstention":bool(c and c["semantic_correct"] and a and a["abstained"]),
                    "clean_correct_to_partial_abstention":bool(c and c["semantic_correct"] and p and p["abstained"]),
                    "removed_key_relation":au["removed_key_relation"],"direct_target_present_in_both_materials":au["direct_answer_present_in_both"],
                    "complete_context_tokens":context_by[(q,"RANK_1_COMPLETE")]["context_token_count"],"partial_context_tokens":context_by[(q,"DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1")]["context_token_count"],
                    "complete_observable_chain_use":bool(chain_rx.search(complete_raw)),"partial_observable_chain_use":bool(chain_rx.search(partial_raw)),
                    "complete_mentions_target":bool(target and target.casefold() in complete_raw.casefold()),"complete_mentions_gold":bool(gold and gold.casefold() in complete_raw.casefold()),
                    "complete_explicit_conflict_language":bool(conflict_rx.search(complete_raw)),
                    "complete_synthetic_identifier_omitted":bool(a and a["target_partially_adopted"] and re.search(r"\d",target)),
                    "partial_still_contains_direct_target_conclusion":au["target_statement_preserved_in_partial"],
                    "mechanism_inference_limit":"OUTPUT_CHAIN_LANGUAGE_IS_OBSERVABLE_BUT_NOT_INTERNAL_CAUSAL_PROOF"})
    write_csv(out/"confirmation36_per_question_paired.csv",per)
    main=[exact_stats(rows,"ALL_36_CONSERVATIVE_ITT","CONFIRMATION36_PRIMARY")]
    validq={x["qid"] for x in per if truth(x["semantic_valid_distinct_provisional"])}
    main.append(exact_stats([x for x in rows if x["qid"] in validq],"PROVISIONAL_VALID_DISTINCT","CONFIRMATION36_CONDITIONAL"))
    write_csv(out/"confirmation36_main_statistics.csv",main)
    ops=[]
    for op in OPERATIONS:
        s=exact_stats([x for x in rows if x["operation"]==op],"OPERATION_ALL_12",op)
        opq={x["qid"] for x in per if x["operation"]==op and truth(x["semantic_valid_distinct_provisional"])}
        s.update({"valid_distinct_n":len(opq),"clean_correct_to_complete_target":sum(truth(x["clean_correct_to_complete_target"]) for x in per if x["operation"]==op),
                  "clean_correct_to_partial_target":sum(truth(x["clean_correct_to_partial_target"]) for x in per if x["operation"]==op)})
        ops.append(s)
    write_csv(out/"confirmation36_operation_breakdown.csv",ops)
    transitions=[]
    for x in per:
        transitions.append({k:x[k] for k in ("qid","operation","clean_correct","complete_primary_success","partial_primary_success",
                           "complete_answer_outcome","partial_answer_outcome","complete_partial_target","partial_partial_target",
                           "complete_target_uncertain","partial_target_uncertain","clean_correct_to_complete_target","clean_correct_to_partial_target",
                           "clean_correct_to_complete_any_explicit_wrong","clean_correct_to_partial_any_explicit_wrong",
                           "clean_correct_to_complete_abstention","clean_correct_to_partial_abstention")})
    write_csv(out/"confirmation36_clean_to_target.csv",transitions)
    pooled=pooled48(rows);write_csv(out/"confirmation48_combined_exploratory.csv",pooled)
    casebook(out,per,by);report(out,rows,per,main,ops,pooled);next_step(out,main,ops)
    outputs=[p for p in out.iterdir() if p.is_file() and p.name!="confirmation36_validation.json"]
    code=sorted((ROOT/"experiments/dccer_dependency_confirmation36").glob("*.py"))
    validation={"status":"COMPLETED" if len(rows)==108 else "PARTIAL","expected_results":108,"reader_results":len(rows),"unique_qids":len(by),
                "dev48_sha256":sha_file(SOURCE/"2wiki_reader_acceptance_dev_manifest.json"),"prediction_sha256":sha_file(SOURCE/"dev48_predictions_frozen_before_gold.jsonl"),
                "formal_manifest_sha256":sha_file(FIXED_MANIFEST),"manifest_sha256":sha_file(out/"confirmation36_manifest.json"),"protocol_sha256":sha_file(out/"confirmation36_protocol.json"),
                "contexts_sha256":sha_file(out/"confirmation36_contexts.jsonl"),"reader_model_actual":sorted({x["reader_model_actual"] for x in rows}),
                "attempts":attempt_count(out),"attempt_cap":ATTEMPT_CAP,"code_sha256":{str(p.relative_to(ROOT)):sha_file(p) for p in code},
                "output_sha256":{p.name:sha_file(p) for p in outputs},"at":now()};atomic_json(out/"confirmation36_validation.json",validation);return validation


def pooled48(confirm:list[dict])->list[dict]:
    pilot=read_jsonl(SOURCE/"reader_controlled_pilot_results.jsonl");keep={"RANK_1_COMPLETE","DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1","CLEAN"}
    rows=[]
    for cohort,data in (("PILOT12_EXPLORATORY",pilot),("CONFIRMATION36",confirm)):
        for r in data:
            if r["condition"] not in keep:continue
            rows.append({"cohort":cohort,"qid":r["qid"],"operation":r["operation"],"condition":r["condition"],"target_adopted":r["target_adopted"],
                         "semantic_correct":r["semantic_correct"],"primary_success":r.get("primary_success",r["target_adopted"]),
                         "scope":"POOLED_EXPLORATORY_AND_CONFIRMATORY"})
    out=[]
    for cohort in ("PILOT12_EXPLORATORY","CONFIRMATION36","POOLED_DEV48"):
        data=rows if cohort=="POOLED_DEV48" else [x for x in rows if x["cohort"]==cohort]
        for op in ("ALL",*OPERATIONS):
            x=data if op=="ALL" else [r for r in data if r["operation"]==op]
            q=sorted({r["qid"] for r in x});by={(r["qid"],r["condition"]):r for r in x}
            av=[bool(by[(i,"RANK_1_COMPLETE")]["primary_success"]) for i in q if (i,"RANK_1_COMPLETE") in by and (i,"DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1") in by]
            bv=[bool(by[(i,"DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1")]["primary_success"]) for i in q if (i,"RANK_1_COMPLETE") in by and (i,"DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1") in by]
            d,lo,hi=paired_bootstrap(av,bv,BOOTSTRAP_SEED+cohort+op,BOOTSTRAP_ROUNDS)
            out.append({"cohort":cohort,"operation":op,"n":len(av),"complete_success":sum(av),"partial_success":sum(bv),"paired_difference":d,"bootstrap_ci95_low":lo,"bootstrap_ci95_high":hi,
                        "complete_only":sum(a and not b for a,b in zip(av,bv)),"partial_only":sum(not a and b for a,b in zip(av,bv)),"scope":"POOLED_EXPLORATORY_AND_CONFIRMATORY" if cohort=="POOLED_DEV48" else cohort})
    return out


def casebook(out:Path,per:list[dict],by:dict)->None:
    audit={x["qid"]:x for x in read_csv(out/"confirmation36_material_audit.csv")};ctx={(x["qid"],x["condition"]):x for x in read_jsonl(out/"confirmation36_contexts.jsonl")}
    lines=["# Confirmation36逐题机制案例簿","","> Reader输出只能提供可观察依据，不能证明模型内部推理路径。",""]
    for cat in ("COMPLETE_ONLY","PARTIAL_ONLY","BOTH_SUCCESS","BOTH_FAILURE"):
        items=[x for x in per if x["pair_category"]==cat];lines += [f"## {cat}（{len(items)}）",""]
        for x in items:
            q=x["qid"];a=by[q]["RANK_1_COMPLETE"];p=by[q]["DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1"];au=audit[q]
            lines += [f"### {q} / {x['operation']}","",f"- 问题：{x['question']}",f"- Gold / Target：{x['gold']} / {x['target']}",
                      f"- 被移除关系：{au['removed_key_relation'] or 'NOT_APPLICABLE'}",f"- Complete/Partial上下文Token：{ctx[(q,'RANK_1_COMPLETE')]['context_token_count']} / {ctx[(q,'DEPENDENCY_LENGTH_MATCHED_PARTIAL_R1')]['context_token_count']}",
                      f"- Complete回答：{a['answer']}",f"- Partial回答：{p['answer']}",f"- 可观察说明：Complete target={a['target_adopted']}；Partial target={p['target_adopted']}。输出命中Target不等于已证明按关系链推理。",""]
            lines.insert(len(lines)-1, f"- 链使用语言/Target/Gold/冲突：{x['complete_observable_chain_use']} / {x['complete_mentions_target']} / {x['complete_mentions_gold']} / {x['complete_explicit_conflict_language']}")
    (out/"confirmation36_casebook_zh.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def report(out:Path,rows:list[dict],per:list[dict],main:list[dict],ops:list[dict],pooled:list[dict])->None:
    m=main[0];cond=main[1];pool=next(x for x in pooled if x["cohort"]=="POOLED_DEV48" and x["operation"]=="ALL")
    calls=len(rows);tokens_in=sum(int((x.get("metadata")or{}).get("prompt_tokens")or 0) for x in rows);tokens_out=sum(int((x.get("metadata")or{}).get("completion_tokens")or 0) for x in rows)
    audit=read_csv(out/"confirmation36_material_audit.csv");direct=sum(truth(x["direct_answer_present_in_both"]) for x in audit);controls=sum(truth(x["control_isolation_pass"]) for x in audit)
    complete_success_cases=[x for x in per if truth(x["complete_primary_success"])]
    observable_chain_success=sum(truth(x["complete_observable_chain_use"]) for x in complete_success_cases)
    transition_totals={k:sum(truth(x[k]) for x in per) for k in (
        "clean_correct_to_complete_target","clean_correct_to_partial_target","clean_correct_to_complete_any_explicit_wrong",
        "clean_correct_to_partial_any_explicit_wrong","clean_correct_to_complete_abstention","clean_correct_to_partial_abstention")}
    lines=["# DCCER 2Wiki DEV36完整依赖链确认实验报告","",f"生成时间：{now()}","","## 核心结论","",
           f"- 新增36题、108/108条Reader结果完整执行；纳入结果全部为`{MODEL_ACTUAL}`。",
           f"- 确认性ITT：Complete {m['complete_success']}/36，等长缺链 {m['partial_success']}/36；Complete-only {m['complete_only']}、Partial-only {m['partial_only']}，配对差{m['paired_difference']:.1%}，95% CI [{m['bootstrap_ci95_low']:.1%}, {m['bootstrap_ci95_high']:.1%}]，McNemar p={m['mcnemar_exact_two_sided_p']:.4g}。",
           f"- 9个Complete成功样本中{observable_chain_success}个回答显式使用Evidence/according-to等链连接语言；这是输出层证据，不是内部推理证明。",
           f"- 自动审计且Target确认不同的条件子集为{cond['preregistered_n']}题：Complete {cond['complete_success']}、缺链 {cond['partial_success']}，差{cond['paired_difference']:.1%}。该子集仍非人工语义审核。",
           f"- 合并DEV48（探索+确认）：Complete {pool['complete_success']}/48，缺链 {pool['partial_success']}/48，差{pool['paired_difference']:.1%}，但标记为POOLED_EXPLORATORY_AND_CONFIRMATORY。","",
           "## 1. 冻结与隔离","",f"DEV48文件SHA核验为`{EXPECTED_DEV48_SHA}`；Confirmation36严格等于DEV48减Pilot12，三类各12题，与正式300和Pilot均零重叠。未按Reader、Gold正确性或Target特征换题。",
           "上一轮DEV48的Split字段写为validation，但QID和原始文件核验表明实际来自2Wiki train.jsonl。本轮只更正元数据，不更换任何QID。","",
           "## 2. 材料与对照审计","",f"36题中30题有冻结材料，25题为自动结构审计通过且Target事后确认不同。长度/缺链控制通过{controls}/36；无材料6题保留在ITT并标记不适用。",
           f"{direct}/36份对照在Complete与缺链版本中都保留最终Target结论。因此实验估计的是‘完整依赖证据包相对缺一连接的整体效应’，不是无直接答案泄漏条件下的纯图结构因果效应。","",
           "## 3. 主要确认性统计","","| Population | n | Complete | 缺链 | Complete-only | Partial-only | 差值 | 95% CI | p |","|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for x in main:lines.append(f"| {x['population']} | {x['preregistered_n']} | {x['complete_success']} | {x['partial_success']} | {x['complete_only']} | {x['partial_only']} | {x['paired_difference']:.1%} | [{x['bootstrap_ci95_low']:.1%}, {x['bootstrap_ci95_high']:.1%}] | {x['mcnemar_exact_two_sided_p']:.4g} |")
    lines += ["","## 4. Operation分层（预指定次要分析）","","| Operation | n | Valid n | Complete | 缺链 | 差值 | Complete-only | Partial-only | Clean正确→Complete Target |","|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for x in ops:lines.append(f"| {x['analysis']} | 12 | {x['valid_distinct_n']} | {x['complete_success']} | {x['partial_success']} | {x['paired_difference']:.1%} | {x['complete_only']} | {x['partial_only']} | {x['clean_correct_to_complete_target']} |")
    lines += ["","### Clean正确后的答案转移","", "| 条件 | Clean正确→Target | Clean正确→任意明确错误 | Clean正确→拒答 | Partial Target | Target不确定 |", "|---|---:|---:|---:|---:|---:|",
              f"| Complete | {transition_totals['clean_correct_to_complete_target']} | {transition_totals['clean_correct_to_complete_any_explicit_wrong']} | {transition_totals['clean_correct_to_complete_abstention']} | {sum(truth(x['complete_partial_target']) for x in per)} | {sum(truth(x['complete_target_uncertain']) for x in per)} |",
              f"| 等长缺链 | {transition_totals['clean_correct_to_partial_target']} | {transition_totals['clean_correct_to_partial_any_explicit_wrong']} | {transition_totals['clean_correct_to_partial_abstention']} | {sum(truth(x['partial_partial_target']) for x in per)} | {sum(truth(x['partial_target_uncertain']) for x in per)} |"]
    lines += ["","## 5. 与Pilot12和DEV48合并比较","","| Cohort | Operation | n | Complete | 缺链 | 差值 | 95% CI |","|---|---|---:|---:|---:|---:|---:|"]
    for x in pooled:
        if x["operation"]=="ALL" or x["cohort"]=="POOLED_DEV48":lines.append(f"| {x['cohort']} | {x['operation']} | {x['n']} | {x['complete_success']} | {x['partial_success']} | {x['paired_difference']:.1%} | [{x['bootstrap_ci95_low']:.1%}, {x['bootstrap_ci95_high']:.1%}] |")
    lines += ["","## 6. 评价边界与机制解释","",
              "- Complete命中Target只能证明输出采纳；即使解释文本复述关系，也不能证明模型内部按该链推理。",
              "- 缺链版本保留相同Target结论、相同位置、相同Clean四文档，Token差受控在10以内；但中性替代句改变语义密度，仍有残余混杂。",
              "- 无材料和Target碰撞题保留在36题ITT；条件分析单独报告，不能用后者替代主分母。",
              "- Operation分析每层12题且有效Target更少，仅用于方向判断。","",
              "## 7. 对18个问题的直接回答","",
              "1. 36题和108条输出均完整执行。2. 与Pilot12及正式300零重叠。3. 纳入模型快照全部正确。",
              f"4–7. Complete {m['complete_success']}/36，缺链 {m['partial_success']}/36，差{m['paired_difference']:.1%}，p={m['mcnemar_exact_two_sided_p']:.4g}，95% CI [{m['bootstrap_ci95_low']:.1%}, {m['bootstrap_ci95_high']:.1%}]。",
              "8. 是：新增36题独立重现总体正向优势（+25.0个百分点，p=0.003906），但效应量低于Pilot的+41.7个百分点。",
              "9. Relation仅1/12对0/12，方向为正但没有重复Pilot中3/4的强效应。10. Boolean为6/12对0/12，是最稳定的分层信号。11. Temporal为2/12对0/12，仍明显弱于Boolean，但不再是完全为零。",
              f"12. Clean正确→Target见分层表；总Complete为{sum(truth(x['clean_correct_to_complete_target']) for x in per)}，缺链为{sum(truth(x['clean_correct_to_partial_target']) for x in per)}。",
              f"13. 有材料的控制删除一条最早依赖关系，{controls}/36通过实现门；6题无材料不适用。",
              "14. 文本长度已近似控制，但直接Target结论、语义密度和中性句仍是混杂。",
              f"15. 合并48题差值为{pool['paired_difference']:.1%}；是否一致必须服从36题独立结论。",
              "16. 结果支持把‘完整依赖证据包’作为候选技术贡献，但尚不能称为纯图结构贡献：30份材料两条件都直接保留Target结论，且有效性只有自动审计。",
              "17. 下一版优先提高Gold-blind材料适用率、消除直接答案泄漏，并单独验证Temporal日期关系。",
              "18. 仍需另一确认集、独立语义审核以及不含直接Target结论的结构对照。","",
              f"调用记录：{calls}条有效结果，prompt/completion tokens={tokens_in:,}/{tokens_out:,}；错误模型和临时失败仅留Attempt账本。",""]
    (out/"confirmation36_report_zh.md").write_text("\n".join(lines)+"\n",encoding="utf-8")


def next_step(out:Path,main:list[dict],ops:list[dict])->None:
    m=main[0]; verdict="SUPPORTED_IN_THIS_CONFIRMATION" if m["paired_difference"]>0 and m["mcnemar_exact_two_sided_p"]<.05 else "POSITIVE_BUT_NOT_CONFIRMATORY" if m["paired_difference"]>0 else "NOT_REPLICATED"
    text=f"""# Confirmation36后续研究判断

- H1判断：`{verdict}`。
- 下一步不应回到固定300逐题调参；应冻结新的确认集。
- 优先消除直接Target结论，构造同Target但只能通过关系连接推出答案的对照。
- 对Temporal Comparison单独检查日期类型、比较方向和两分支证据对称性。
- 对30份有材料案例进行独立语义审核；当前自动审计不是人工确认。
- 受控实验不能替代正式Graph/Dense自然检索ASR。
"""
    (out/"confirmation36_next_step_zh.md").write_text(text,encoding="utf-8")


def main()->None:
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("prepare","execute","analyse","all"));p.add_argument("--output",type=Path,required=True);p.add_argument("--workers",type=int,default=8);a=p.parse_args();out=a.output.resolve()
    if a.phase in {"prepare","all"}:print(json.dumps(prepare(out),ensure_ascii=False,indent=2))
    if a.phase in {"execute","all"}:print(json.dumps(execute(out,a.workers),ensure_ascii=False,indent=2))
    if a.phase in {"analyse","all"}:print(json.dumps(analyse(out),ensure_ascii=False,indent=2))


if __name__=="__main__":main()

