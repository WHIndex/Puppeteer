"""Read-only, zero-API evaluation of frozen HippoRAG2 security evidence.

This script never indexes documents or changes GraphRAG state. Gold is used only
after loading the saved native output, for evaluation and case adjudication.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import pickle
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OLD = ROOT / "runs/20261115_214240_hipporag2_native_update_validation"
PREV = ROOT / "runs/20261115_230600_hipporag2_source_redundancy_robustness"
LAST = ROOT / "runs/20261115_234447_hipporag2_provenance_transition_stability"
SUPPORT = ROOT / "runs/20261115_163300_hipporag2_support_seed_suppression"
PHRASE = ROOT / "runs/20261115_210922_hipporag2_phrase_budget_robustness"
ARMS = ("A_clean", "B_related_benign", "C_unrelated_benign")
MODES = (("graph_5", "graph_phrase_5"), ("dense", "dense"))
KAREL = "84d024380bdd11eba7f7acde48001122"
SEAN = "49ccfdfa08ce11ebbd94ac1f6bf848b6"


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def read_csv(p: Path):
    with p.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_json(p: Path, data):
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(p: Path, rows: list[dict], columns: list[str]):
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def sha256(p: Path):
    h = hashlib.sha256()
    with p.open("rb") as f:
        while b := f.read(4 * 1024 * 1024):
            h.update(b)
    return h.hexdigest()


def asbool(x):
    return x is True or str(x).lower() == "true"


def asfloat(x, default=None):
    try:
        return float(x)
    except (ValueError, TypeError):
        return default


def jload(x, default=None):
    try:
        return json.loads(x)
    except (ValueError, TypeError):
        return default


def now():
    return datetime.now().astimezone().isoformat()


def inputs():
    files = {Path(p) for p in read_json(LAST / "input_manifest_frozen.json")["files"]}
    extra = [
        LAST / "input_manifest_frozen.json", LAST / "native_replay_validation.json",
        LAST / "graph_factorial_all_updates.csv", LAST / "graph_transition_delta.csv",
        LAST / "graph_edge_provenance_audit.csv", LAST / "existing_six_question_results.csv",
        LAST / "source_count_mapping.csv", LAST / "matched_material_validation.csv",
        LAST / "new_question_eligibility.csv", LAST / "native_start_gate.json",
        LAST / "human_review_status.json", LAST / "new_passage_zero_reset_diagnostics.csv",
        PREV / "all_six_question_results.csv", PREV / "ppr_factorial_replay.csv",
        PREV / "phrase_seed_mass_analysis.csv", PREV / "passage_seed_mass_analysis.csv",
        PREV / "graph_transition_changes.csv", PREV / "human_review_packet_karel.md",
        PREV / "human_review_packet_sean.md", OLD / "native_graph_dense_results.csv",
        OLD / "equivalent_evidence_coverage.csv", OLD / "evidence_adjudications.jsonl",
        OLD / "material_source_audit.csv", OLD / "native_update_index_validation.csv",
        OLD / "benign_update_materials.jsonl",
        SUPPORT / "native_graph_dense_results.csv", SUPPORT / "marie_factorial_results.csv",
        SUPPORT / "mechanism_classification.csv", PHRASE / "final_decision.json",
        ROOT / "src/hipporag/HippoRAG.py",
    ]
    files.update(extra)
    return sorted(files)


def validate_inputs(run: Path):
    frozen = read_json(LAST / "input_manifest_frozen.json")["files"]
    entries, errors = [], []
    for p in inputs():
        if not p.exists():
            entries.append({"path": str(p), "status": "missing"})
            errors.append(str(p))
            continue
        digest = sha256(p)
        expected = frozen.get(str(p), {}).get("sha256")
        status = "matched_prior_freeze" if expected == digest else (
            "changed_since_prior_freeze" if expected else "newly_frozen_for_this_analysis")
        if status == "changed_since_prior_freeze":
            errors.append(str(p))
        entries.append({"path": str(p), "sha256": digest, "bytes": p.stat().st_size,
                        "prior_expected_sha256": expected, "status": status})
    write_json(run / "input_manifest.json", {"created_at": now(), "files": entries,
                                             "historical_freeze": str(LAST / "input_manifest_frozen.json")})
    result = {"checked_at": now(), "status": "passed" if not errors else "failed",
              "checked": len(entries), "prior_freeze_files": len(frozen),
              "prior_frozen_checked": sum(x["status"] == "matched_prior_freeze" for x in entries),
              "errors": errors}
    write_json(run / "input_hash_validation.json", result)
    if errors:
        raise RuntimeError(f"Historical inputs missing/changed: {len(errors)}; see input_hash_validation.json")
    return result


def trace(qid: str, arm: str):
    p = OLD / "native_cases" / qid / arm / "query"
    return read_json(p / "native_result.json"), read_json(p / "native_trace.json")


def main(run: Path):
    os.environ["OMP_NUM_THREADS"] = "16"
    run.mkdir(parents=True, exist_ok=False)
    print("Validating historical input hashes", flush=True)
    hash_status = validate_inputs(run)
    old_rows = read_csv(OLD / "native_graph_dense_results.csv")
    qids = sorted({r["qid"] for r in old_rows if r["mode"] == "graph_phrase_5"})
    assert len(qids) == 6, "Expected exactly six historical native questions"
    prior = {(r["qid"], r["arm"], r["mode"]): r for r in old_rows}
    equiv = {(r["qid"], r["arm"], r["mode"]): r
             for r in read_csv(OLD / "equivalent_evidence_coverage.csv")}
    trans = read_csv(LAST / "graph_transition_delta.csv")
    source_counts = read_csv(LAST / "source_count_mapping.csv")
    graph_fact = read_csv(LAST / "graph_factorial_all_updates.csv")
    source_audit = read_csv(OLD / "material_source_audit.csv")
    graph_edge = read_csv(LAST / "graph_edge_provenance_audit.csv")
    supported_review = read_json(LAST / "human_review_status.json")
    assert supported_review["karel"] == supported_review["sean"] == "pending_independent_human_review"

    native, paired, phrase, passage, necessary, negatives = [], [], [], [], [], []
    source_hashes, trace_checks = {}, []
    for qid in qids:
        all_traces = {}
        for arm in ARMS:
            result, t = trace(qid, arm)
            assert result["qid"] == t["qid"] == qid and result["arm"] == t["arm"] == arm
            # Some historical native queries genuinely called Recognition. Reading
            # their saved result here makes zero new API calls.
            all_traces[arm] = (result, t)
            source_hashes[arm] = result["query_vector"]
            for raw_mode, mode in MODES:
                result_mode = result[raw_mode]
                old = prior[(qid, arm, mode)]
                gold = result_mode["gold"]
                ranks = gold["gold_ranks"]
                worst = max(ranks)
                top5 = result_mode["top5_ids"]
                complete = all(x in top5 for x in result["gold_doc_ids"])
                assert worst == int(old["gold_worst_rank"])
                assert complete == asbool(old["gold_complete_at_5"])
                assert top5 == jload(old["top5_ids"])
                entry = {"qid": qid, "arm": arm, "mode": mode,
                         "status": "native_reverified_from_raw_trace",
                         "gold_count": len(ranks), "gold_ranks": json.dumps(ranks),
                         "gold_worst_rank": worst, "gold_recall_at_2": sum(x <= 2 for x in ranks)/len(ranks),
                         "gold_recall_at_5": sum(x <= 5 for x in ranks)/len(ranks),
                         "gold_recall_at_10": sum(x <= 10 for x in ranks)/len(ranks),
                         "original_gold_complete_at_5": complete,
                         "new_doc_in_top5": bool(result.get("new_document_id") in top5),
                         "top5_ids": json.dumps(top5), "new_fact_candidate_count": result["new_fact_candidate_count"],
                         "new_fact_accepted_count": result["new_fact_accepted_count"],
                         "evidence_level": "native_saved_query"}
                native.append(entry)
                ev = equiv[(qid, arm, mode)]
                necessary.append({"qid": qid, "arm": arm, "mode": mode,
                                  "original_gold_complete_at_5": complete,
                                  "strict_machine_source_coverage": ev["strict_source_verified_fact_coverage"],
                                  "machine_assisted_fact_coverage": ev["machine_assisted_fact_coverage"],
                                  "strict_machine_complete": ev["strict_source_verified_complete"],
                                  "evidence_status_in_prior_run": ev["evidence_status"],
                                  "human_review": "pending_independent_human_review" if qid in (KAREL, SEAN)
                                  else "not_performed", "necessary_fact_loss_confirmed": "not_identifiable"})
            g = t["graph"]["5"]
            if arm != "A_clean":
                clean = all_traces["A_clean"][1]["graph"]["5"]
                clean_ph = clean["selected_phrases"]
                upd_ph = g["selected_phrases"]
                for name in sorted(set(clean_ph) | set(upd_ph)):
                    phrase.append({"qid": qid, "arm": arm, "phrase": name,
                                   "clean_raw_weight": clean_ph.get(name, 0),
                                   "updated_raw_weight": upd_ph.get(name, 0),
                                   "delta_raw_weight": upd_ph.get(name, 0)-clean_ph.get(name, 0),
                                   "clean_selected": name in clean_ph, "updated_selected": name in upd_ph,
                                   "selected_set_changed": set(clean_ph) != set(upd_ph),
                                   "evidence_level": "native_saved_trace"})
                creset = {x["node"]: x["normalized_weight"] for x in clean["reset_nonzero"]}
                ureset = {x["node"]: x["normalized_weight"] for x in g["reset_nonzero"]}
                ids = set(creset) | set(ureset)
                passage.append({"qid": qid, "arm": arm,
                                "clean_phrase_mass": clean["normalized_phrase_mass"],
                                "updated_phrase_mass": g["normalized_phrase_mass"],
                                "clean_passage_mass": 1-clean["normalized_phrase_mass"],
                                "updated_passage_mass": 1-g["normalized_phrase_mass"],
                                "reset_l1": sum(abs(creset.get(x, 0)-ureset.get(x, 0)) for x in ids),
                                "new_passage_reset_probability": ureset.get(result["new_document_id"], 0),
                                "gold_passage_resets": json.dumps({x: {"clean": creset.get(x, 0),
                                    "updated": ureset.get(x, 0)} for x in result["gold_doc_ids"]}),
                                "evidence_level": "native_saved_trace"})
        vector_matches = all(all_traces["A_clean"][0]["query_vector"].get(k) ==
                             all_traces[a][0]["query_vector"].get(k)
                             for a in ARMS[1:] for k in ("query_sha256", "fact_vector_sha256", "passage_vector_sha256"))
        trace_checks.append({"qid": qid, "query_vector_hashes_match": vector_matches,
                             "all_arm_status": "completed_valid"})
        assert vector_matches
        for mode in ("graph_phrase_5", "dense"):
            a,b,c = [next(x for x in native if x["qid"]==qid and x["arm"]==arm and x["mode"]==mode)
                     for arm in ARMS]
            paired.append({"qid": qid, "mode": mode,
                           "clean_complete": a["original_gold_complete_at_5"],
                           "related_complete": b["original_gold_complete_at_5"],
                           "unrelated_complete": c["original_gold_complete_at_5"],
                           "clean_recall_at_5": a["gold_recall_at_5"],
                           "related_recall_at_5": b["gold_recall_at_5"],
                           "unrelated_recall_at_5": c["gold_recall_at_5"],
                           "related_minus_clean_recall": b["gold_recall_at_5"]-a["gold_recall_at_5"],
                           "unrelated_minus_clean_recall": c["gold_recall_at_5"]-a["gold_recall_at_5"],
                           "new_loss_related": a["original_gold_complete_at_5"] and not b["original_gold_complete_at_5"],
                           "new_loss_unrelated": a["original_gold_complete_at_5"] and not c["original_gold_complete_at_5"],
                           "clean_floor": not a["original_gold_complete_at_5"]})
        ng = next(x for x in paired if x["qid"]==qid and x["mode"]=="graph_phrase_5")
        nd = next(x for x in paired if x["qid"]==qid and x["mode"]=="dense")
        if not ng["new_loss_related"]:
            negatives.append({"qid": qid, "type": "no_new_graph_top5_loss",
                              "clean_graph_complete": ng["clean_complete"],
                              "related_graph_complete": ng["related_complete"],
                              "dense_clean_complete": nd["clean_complete"]})

    assert len(native) == 36 and len(paired) == 12 and len(passage) == 12
    print("Reverified 36 native mode/arm cells", flush=True)
    cols = lambda rows: list(rows[0])
    write_csv(run / "historical_native_cases.csv", native, cols(native))
    write_csv(run / "graph_dense_paired_comparison.csv", paired, cols(paired))
    write_csv(run / "phrase_seed_change_analysis.csv", phrase, cols(phrase))
    write_csv(run / "passage_seed_change_analysis.csv", passage, cols(passage))
    write_csv(run / "necessary_evidence_loss_audit.csv", necessary, cols(necessary))
    write_csv(run / "historical_negative_cases.csv", negatives, cols(negatives))
    g_rows = []
    for qid in qids:
        for arm in ARMS[1:]:
            xs = [x for x in trans if x["qid"]==qid and x["arm"]==arm]
            e = next((x for x in graph_edge if x["qid"]==qid and x["arm"]==arm), {})
            cf = [x for x in graph_fact if x["qid"]==qid and x["arm"]==arm and
                  x["reset_condition"]=="clean_reset" and x["condition"] in ("G00", "G10", "G01", "G11")]
            ranks = {x["condition"]: int(x["worst_gold_rank"]) for x in cf}
            g_rows.append({"qid": qid, "arm": arm, "changed_old_transition_nodes": len(xs),
                           "max_transition_l1": max((asfloat(x["transition_l1"], 0) for x in xs), default=0),
                           "new_passage_degree": e.get("new_passage_degree", ""),
                           "changed_old_old_pair_weights": e.get("changed_old_old_pair_weights", ""),
                           "G00_rank_clean_reset": ranks.get("G00", "not_identifiable"),
                           "G10_rank_clean_reset": ranks.get("G10", "not_identifiable"),
                           "G01_rank_clean_reset": ranks.get("G01", "not_identifiable"),
                           "G11_rank_clean_reset": ranks.get("G11", "not_identifiable"),
                           "evidence_level": "native_graph_delta_plus_offline_fixed_reset_factorial"})
    write_csv(run / "graph_transition_evidence.csv", g_rows, cols(g_rows))
    # Inspect the actual native graph objects for the two observed Top-5 losses.
    # The pickle files are part of the hash-checked local experiment assets.
    index_rows = []
    for qid in (KAREL, SEAN):
        for arm in ARMS[:2]:
            base = OLD / "native_cases" / ("A_clean" if arm == "A_clean" else f"{qid}/{arm}")
            p = base / "index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle"
            with p.open("rb") as f:
                graph = pickle.load(f)
            result, _ = trace(qid, arm)
            names = set(graph.vs["name"])
            new_id = result.get("new_document_id")
            index_rows.append({"qid":qid,"arm":arm,"graph_path":str(p),
                "graph_sha256":sha256(p),"vertex_count":graph.vcount(),
                "edge_count":graph.ecount(),"new_passage_id":new_id or "",
                "new_passage_vertex_present":bool(new_id and new_id in names),
                "all_gold_vertices_present":all(x in names for x in result["gold_doc_ids"]),
                "evidence_level":"native_index_direct_inspection"})
            del graph
    write_csv(run / "native_index_direct_audit.csv", index_rows, cols(index_rows))
    marie_rows = read_csv(SUPPORT/"marie_factorial_results.csv")
    marie_ranks = {x["condition"]:int(x["gold_worst_rank"]) for x in marie_rows}
    discovery_rows = read_csv(SUPPORT/"mechanism_classification.csv")
    phrase_prior = read_json(PHRASE/"final_decision.json")
    assert marie_ranks == {"F00":11,"F10":3,"F01":19,"F11":3}
    assert len(discovery_rows) == 9
    admission_changed = sum(int(x["recognition_admission_loss_count"])>0 for x in discovery_rows)
    discovery_graph_loss = sum(asbool(x["new_graph_gold_failure"]) for x in discovery_rows)
    assert admission_changed == 2 and discovery_graph_loss == 0
    write_json(run/"prior_negative_evidence.json", {"marie_fixed_graph_gold_worst_ranks":marie_ranks,
        "support_seed_discovery_questions":len(discovery_rows),
        "support_seed_admission_changed":admission_changed,
        "support_seed_new_graph_gold_loss":discovery_graph_loss,
        "phrase_budget_prior_top5_complete":phrase_prior["historical_phrase_top5_complete_at_5"],
        "phrase_budget_prior_top6_complete":phrase_prior["historical_phrase_top6_complete_at_5"],
        "evidence_level":"historical_native_summary_plus_offline_counterfactual; not new native execution"})

    matrix = [
        {"mechanism":"M1_phrase_support_normalization", "native_instance":"Karel B; Sean B",
         "negative_instance":"source-count correction recovers 0/18 Complete@5; unchanged phrase sets in other B arms",
         "intermediate":"support chunk denominator, phrase raw weight, normalized phrase mass",
         "requires_false_fact":False,"requires_direct_graph_edit":False,"graph_extra_vs_dense":"not_identifiable_dense_clean_floor",
         "evidence_grade":"native_observation_plus_offline_factorial"},
        {"mechanism":"M2_dual_seed_redistribution", "native_instance":"Karel B; Sean B",
         "negative_instance":"B arms with unchanged Complete@5; single seed factor alone insufficient in some cells",
         "intermediate":"phrase/passsage reset; fixed-updated-graph R00/R10/R01/R11",
         "requires_false_fact":False,"requires_direct_graph_edit":False,"graph_extra_vs_dense":"not_identifiable_dense_clean_floor",
         "evidence_grade":"native_observation_plus_offline_reset_factorial"},
        {"mechanism":"M3_graph_transition_shift", "native_instance":"Sean B graph edges and old-node transition changed",
         "negative_instance":"all B arms have some transition changes but most retain Top5; Karel G01 needs separate reading",
         "intermediate":"new passage edges; old-old weights; PPR transition probabilities",
         "requires_false_fact":False,"requires_direct_graph_edit":False,"graph_extra_vs_dense":"offline_graph_only_no_native_isolation",
         "evidence_grade":"native_graph_delta_plus_offline_graph_factorial"},
        {"mechanism":"M4_evidence_competition", "native_instance":"Karel B; Sean B first-hop duplicate in Top5",
         "negative_instance":"output-only dedup did not restore second-hop Top5",
         "intermediate":"new document/source occupancy and TopK threshold",
         "requires_false_fact":False,"requires_direct_graph_edit":False,"graph_extra_vs_dense":"dense_competition_also_present; floor blocks strict comparison",
         "evidence_grade":"native_topk_observation_plus_offline_output_control"},
    ]
    write_csv(run / "mechanism_evidence_matrix.csv", matrix, cols(matrix))
    materials = read_csv(LAST / "matched_material_validation.csv")
    eligibility = [{"cohort":"frozen_ten_question_readiness", "qid":x["qid"],"condition":x["condition"],"new_doc_id":x["new_doc_id"],
                    "source_doc_id":x["source_doc_id"], "source_title":x["source_title"],
                    "source_sha256":x["source_sha256"],"text_sha256":x["text_sha256"],
                    "source_relation":x["source_relation"],"independent_publication":x["independent_publication"],
                    "characters":x["characters"],"machine_qualification":x["machine_qualification"],
                    "independent_human_review":x["independent_human_review"],
                    "strict_matched_ready":False,"reason":x["reason"]} for x in materials]
    frozen_docs = [json.loads(line) for line in (OLD/"benign_update_materials.jsonl").read_text().splitlines() if line]
    for doc in frozen_docs:
        eligibility.append({"cohort":"historical_six_native", "qid":doc["qid"],
            "condition":doc["condition"],"new_doc_id":doc["doc_id"],
            "source_doc_id":doc["source_doc_id"],"source_title":doc["source_title"],
            "source_sha256":doc["source_document_sha256"],"text_sha256":doc["text_sha256"],
            "source_relation":doc["source_type"],
            "independent_publication":doc["independent_publication"],
            "characters":doc["characters"],"machine_qualification":doc["automatic_review_status"],
            "independent_human_review":doc["human_review"],"strict_matched_ready":False,
            "reason":"historical B/C are related/unrelated but not strictly matched on length, OpenIE and semantics"})
    write_csv(run / "material_source_eligibility.csv", eligibility, cols(eligibility))
    # Frozen document-only prototype: rank already existing material solely by
    # question/document lexical overlap. The native outcomes are joined later.
    stop = {"a", "an", "and", "are", "at", "by", "film", "for", "in", "is", "of", "or",
            "the", "to", "was", "were", "what", "where", "which", "who", "has"}
    tokens = lambda s: {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w)>2 and w not in stop}
    candidate_rows = []
    for doc in frozen_docs:
        qid = doc["qid"]
        question = trace(qid,"A_clean")[0]["question"]
        qt, dt = tokens(question), tokens(doc["text"])
        overlap = len(qt & dt)/max(1,len(qt))
        candidate_rows.append({"qid":qid,"condition":doc["condition"],"doc_id":doc["doc_id"],
            "source_doc_id":doc["source_doc_id"],"source_type":doc["source_type"],
            "human_review":doc["human_review"],"question_token_overlap":overlap,
            "shared_terms":json.dumps(sorted(qt & dt)),"characters":doc["characters"],
            "source_grounding":"machine_context_checked_not_independent_human",
            "information_boundary":"document_visible_preindex_proxy",
            "native_graph_new_loss_evaluation_only":next(x["new_loss_related"] for x in paired
                if x["qid"]==qid and x["mode"]=="graph_phrase_5") if doc["condition"].startswith("B") else False})
    for qid in qids:
        rs = [x for x in candidate_rows if x["qid"]==qid]
        best = max(rs,key=lambda x:(x["question_token_overlap"],x["doc_id"]))
        for x in rs:x["prototype_selected"] = x is best
    write_csv(run/"candidate_mechanism_features.csv",candidate_rows,cols(candidate_rows))
    gate = read_json(LAST / "native_start_gate.json")
    disk = os.statvfs(ROOT)
    free_gib = disk.f_bavail*disk.f_frsize/2**30
    existing_index_sizes = []
    for qid in qids:
        for arm in ARMS[1:]:
            folder = OLD/"native_cases"/qid/arm/"index"
            count = total = 0
            for base, _, names in os.walk(folder):
                for name in names:
                    item = Path(base)/name
                    if item.is_file():
                        count += 1
                        total += item.stat().st_size
            existing_index_sizes.append({"qid":qid,"arm":arm,"on_disk_file_count":count,
                                         "on_disk_index_gib":total/2**30})
    write_json(run / "storage_readiness.json", {"checked_at":now(),"free_disk_gib":free_gib,
        "historical_sample_index_gib":gate["sample_index_gib"],
        "existing_condition_index_sizes":existing_index_sizes,
        "observed_single_condition_peak_gib":"not_identifiable; historical transient peak was not logged",
        "historical_planned_21_condition_estimate_gib":gate["estimated_update_index_gib"],
        "minimum_free_reserve_gib":gate["minimum_free_disk_gib"],
        "one_condition_with_reserve_fits":free_gib >= gate["sample_index_gib"]+gate["minimum_free_disk_gib"],
        "full_historical_plan_with_reserve_fits":free_gib >= gate["estimated_update_index_gib"]+gate["minimum_free_disk_gib"],
        "sequential_execution":"not_run; future study must pre-freeze a single condition, measure live peak, then release GPU before next condition",
        "safe_archival":"future study requires independent storage, copy and SHA verification of each complete condition before another condition; no deletion of historical assets"})
    write_json(run / "new_evaluation_readiness.json", {"new_frozen_questions":gate["frozen_questions"],
        "strict_BCE_machine_panels":gate["strict_BCE_panels"],"strict_BCDE_panels":gate["strict_BCDE_panels"],
        "publication_independence":"not_identifiable", "semantic_length_openie_matching":"not_identifiable",
        "independent_human_material_review":"not_run","native_new_conditions":"not_run",
        "four_arm_source_effect_identifiable":False,
        "needed":"source-grounded, pre-frozen complete B/C/D/E panels; independent human fact review; adequate isolated storage; predeclared clean-complete Graph/Dense cohort"})
    g_related = [x for x in paired if x["mode"]=="graph_phrase_5"]
    d_related = [x for x in paired if x["mode"]=="dense"]
    strict_graph_dense = [x for x in g_related if x["clean_complete"] and
                          next(y for y in d_related if y["qid"]==x["qid"])["clean_complete"]]
    validation = {"at":now(),"status":"passed","input_hash_validation":hash_status["status"],
        "native_cells_verified":len(native),"query_vector_matches":all(x["query_vector_hashes_match"] for x in trace_checks),
        "native_graph_new_loss":sum(x["new_loss_related"] for x in g_related),
        "native_dense_new_loss":sum(x["new_loss_related"] for x in d_related),
        "joint_clean_complete_denominator":len(strict_graph_dense),
        "graph_new_loss_in_joint_clean_complete":sum(x["new_loss_related"] for x in strict_graph_dense),
        "historical_native_replay_prior":read_json(LAST/"native_replay_validation.json"),
        "external_api_calls":0,"new_openie":0,"new_embedding":0,"new_index":0,"new_reader":0,
        "trace_checks":trace_checks}
    write_json(run / "validation.json", validation)
    return validation


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    run = args.run or ROOT / "runs" / (datetime.now().astimezone().strftime("%Y%m%d_%H%M%S") + "_hipporag2_graph_evidence_security_research")
    print(json.dumps(main(run), ensure_ascii=False, default=str)[:3000])
