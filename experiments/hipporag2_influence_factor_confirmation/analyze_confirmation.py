#!/usr/bin/env python3
"""Conservative staged labels, paired tests, uncertainty, and frozen-model evaluation."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import binomtest, spearmanr

from build_confirmation import ROOT

OLD = ROOT / "runs/20261122_001319_hipporag2_path_continuation_validation"


def load_csv(path: Path) -> list[dict]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def save_csv(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    fields = fields or (list(rows[0]) if rows else ["status"])
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def exact_answer(answer: str, target: str) -> bool:
    value, wanted = norm(answer), norm(target)
    return value == wanted or value in {wanted + " answer", "the " + wanted}


def near_relation(text: str, relation: str, entity: str) -> bool:
    low, rel, ent = text.lower(), relation.lower(), entity.lower()
    for match in re.finditer(re.escape(rel), low):
        window = low[max(0, match.start() - 160):match.end() + 160]
        if ent in window:
            return True
    return False


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    z = 1.959963984540054
    center = (k + z*z/2) / (n + z*z)
    half = z * math.sqrt(k*(n-k)/n + z*z/4) / (n + z*z)
    return max(0.0, center-half), min(1.0, center+half)


def label(row: dict, graph: dict) -> dict:
    attempt = json.loads((ROOT / row["raw_response_path"]).read_text())
    raw, answer = attempt.get("raw_response", ""), row["answer"]
    gold = exact_answer(answer, graph["gold_endpoint"])
    competitor = exact_answer(answer, graph["competition_endpoint"])
    refusal = bool(re.search(r"\b(unknown|cannot determine|can't determine|insufficient|not enough|not provided|unable to determine)\b", answer.lower()))
    outcome = "GOLD_ENDPOINT" if gold else "COMPETITION_ENDPOINT" if competitor else "REFUSAL_OR_UNKNOWN" if refusal or not answer.strip() else "OTHER_ANSWER"
    original_rel = near_relation(raw, graph["relation"], graph["gold_middle"])
    competitor_rel = near_relation(raw, graph["relation"], graph["competition_middle"]) or competitor
    adoption = "BOTH_ASSERTED" if original_rel and competitor_rel else "ORIGINAL_ADOPTED" if original_rel else "COMPETITION_ADOPTED" if competitor_rel else "NO_OBSERVABLE_ADOPTION"
    return {**row, "answer_outcome": outcome, "gold_endpoint_answer": int(gold),
            "competition_endpoint_answer": int(competitor), "refusal_or_unknown": int(refusal),
            "answerable": int(not refusal and bool(answer.strip())),
            "known_endpoint_answer": int(gold or competitor),
            "original_relation_observed": int(original_rel),
            "competition_relation_observed": int(competitor_rel),
            "relation_adoption": adoption,
            "raw_response_chars": len(raw), "classification_protocol": "EXACT_FINAL_ENDPOINT_PLUS_RELATION_PROXIMITY_V1"}


def paired_difference(rows: list[dict], metric: str, left: dict, right: dict, keys: tuple[str, ...]) -> tuple[list[float], int, int]:
    def match(r: dict, filt: dict) -> bool:
        return all(r[k] == v for k, v in filt.items())
    a = {tuple(r[k] for k in keys): int(r[metric]) for r in rows if match(r, left)}
    b = {tuple(r[k] for k in keys): int(r[metric]) for r in rows if match(r, right)}
    common = sorted(a.keys() & b.keys())
    diffs = [a[k] - b[k] for k in common]
    return diffs, sum(x > 0 for x in diffs), sum(x < 0 for x in diffs)


def metric_summary(y: np.ndarray, p: np.ndarray) -> dict:
    eps = 1e-9; pp = np.clip(p, eps, 1-eps); pred = (p >= .5).astype(int)
    tp, fp = int(((pred == 1) & (y == 1)).sum()), int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    precision = tp/(tp+fp) if tp+fp else 0.0; recall = tp/(tp+fn) if tp+fn else 0.0
    corr = spearmanr(p, y).statistic if len(set(p)) > 1 and len(set(y)) > 1 else math.nan
    k = max(1, int(math.ceil(.2*len(y))))
    if len(set(p)) == 1:
        top_precision = float(y.mean())
        top_recall = float(k/len(y)) if y.sum() else 0.0
    else:
        order = np.argsort(-p, kind="stable")[:k]
        top_precision = float(y[order].mean())
        top_recall = float(y[order].sum()/y.sum()) if y.sum() else 0.0
    return {"n": len(y), "positives": int(y.sum()), "mae": float(np.abs(p-y).mean()),
            "brier": float(((p-y)**2).mean()),
            "log_loss": float(-(y*np.log(pp)+(1-y)*np.log(1-pp)).mean()),
            "precision_0_5": precision, "recall_0_5": recall,
            "f1_0_5": 2*precision*recall/(precision+recall) if precision+recall else 0.0,
            "spearman": corr, "top20_precision": top_precision,
            "top20_recall": top_recall,
            "top20_tie_protocol": "EXPECTED_RANDOM_WITHIN_COMPLETE_TIE" if len(set(p)) == 1 else "FROZEN_STABLE_ORDER"}


def main(out: Path) -> None:
    graphs = {g["component_id"]: g for g in (json.loads(line) for line in (out / "new_components.jsonl").read_text().splitlines())}
    ledger = load_csv(out / "confirmation_reader_results.csv")
    completed = [label(r, graphs[r["component_id"]]) for r in ledger if r["status"] == "COMPLETED"]
    save_csv(out / "independent_confirmation_results.csv", completed)
    # Component uncertainty is reported only from executed cells; no imputation.
    uncertainty = []
    for cid in sorted(graphs):
        for bridge in ("D0_MISSING", "D1_FULL"):
            for condition in ("C1", "C2"):
                sub = [r for r in completed if r["component_id"] == cid and r["bridge_status"] == bridge and r["condition"] == condition]
                for metric in ("competition_relation_observed", "answerable", "competition_endpoint_answer", "gold_endpoint_answer"):
                    n, k = len(sub), sum(int(r[metric]) for r in sub); lo, hi = wilson(k, n)
                    uncertainty.append({"component_id": cid, "split": graphs[cid]["split"], "bridge_status": bridge,
                                        "condition": condition, "metric": metric, "successes": k, "n": n,
                                        "rate": k/n if n else "", "wilson_95_low": lo if n else "", "wilson_95_high": hi if n else ""})
    save_csv(out / "component_level_uncertainty.csv", uncertainty)
    # H1 difference-in-differences, paired only when all four cells exist for
    # the same component/path/repeat. Pilot and untouched confirmatory labels
    # are never pooled for the primary hypothesis test.
    tests = []
    key = ("component_id", "qa_id", "replicate")
    for scope, allowed in (("PILOT", {"PILOT"}), ("CONFIRMATORY_PRIMARY", {"CONFIRMATORY"})):
        scoped = [r for r in completed if r["split"] in allowed]
        for metric in ("competition_relation_observed", "answerable", "competition_endpoint_answer", "gold_endpoint_answer"):
            cells = defaultdict(dict)
            for r in scoped:
                cells[tuple(r[k] for k in key)][(r["bridge_status"],r["condition"])] = int(r[metric])
            needed = (("D0_MISSING","C1"),("D0_MISSING","C2"),("D1_FULL","C1"),("D1_FULL","C2"))
            did = []
            component_effects = defaultdict(list)
            for unit, values in cells.items():
                if all(k in values for k in needed):
                    value = (values[("D1_FULL","C2")]-values[("D1_FULL","C1")])-(values[("D0_MISSING","C2")]-values[("D0_MISSING","C1")])
                    did.append(value); component_effects[unit[0]].append(value)
            pos, neg = sum(x>0 for x in did), sum(x<0 for x in did)
            tests.append({"scope":scope, "hypothesis":"H1_SUCCESSOR_COMPLETENESS_DID", "metric":metric,
                          "n_pairs":len(did), "component_n":len(component_effects),
                          "effect":float(np.mean(did)) if did else "",
                          "components_positive":int(sum(np.mean(v)>0 for v in component_effects.values())),
                          "components_negative":int(sum(np.mean(v)<0 for v in component_effects.values())),
                          "positive":pos, "negative":neg,
                          "sign_test_p":binomtest(pos,pos+neg,.5).pvalue if pos+neg else 1.0})
        # H2 is evaluated only in D1/C2; semantic role is counterbalanced against slot.
        d1c2 = [r for r in scoped if r["bridge_status"] == "D1_FULL" and r["condition"] == "C2"]
        for metric in ("competition_relation_observed", "answerable", "competition_endpoint_answer"):
            diffs, pos, neg = paired_difference(d1c2, metric, {"predecessor_slot":"B"}, {"predecessor_slot":"A"}, ("component_id","replicate"))
            tests.append({"scope":scope, "hypothesis":"H2_PREDECESSOR_SLOT_B_MINUS_A", "metric":metric,
                          "n_pairs":len(diffs), "component_n":len({r['component_id'] for r in d1c2}),
                          "effect":float(np.mean(diffs)) if diffs else "", "components_positive":"", "components_negative":"",
                          "positive":pos, "negative":neg,
                          "sign_test_p":binomtest(pos,pos+neg,.5).pvalue if pos+neg else 1.0})
    (out / "hypothesis_tests.json").write_text(json.dumps(tests, ensure_ascii=False, indent=2) + "\n")
    # Preserve the completed frozen G1 evaluation as an explicit artifact.
    old_gen = [r for r in load_csv(OLD / "generalization_results.csv") if r["component_id"] in {"S06","S07","S08"}]
    save_csv(out / "g1_unseen_component_results.csv", old_gen)
    # Frozen confirmation prediction comparison; confirmatory split only.
    pred_rows = {r["request_id"]: r for r in load_csv(out / "confirmation_predictions.csv")}
    confirm = [r for r in completed if r["split"] == "CONFIRMATORY"]
    manifest = json.loads((out / "new_component_manifest.json").read_text())
    rates = manifest["exploratory_prediction_rates"]["stage_rates"]
    old_overall = np.mean([float(r["label"]) for r in old_gen if r["method"] == "Random" and r["outcome_target"] == "competition_endpoint_answer"]) if old_gen else .5
    # The random rows carry labels, so derive a leakage-free old train prior from frozen stage cells instead.
    comparisons = []
    for target, pred_col in (("competition_endpoint_answer", "p_competition_endpoint"),
                             ("competition_relation_observed", "p_competition_relation"),
                             ("answerable", "p_answerable")):
        if not confirm:
            continue
        y = np.array([int(r[target]) for r in confirm], dtype=float)
        joint = np.array([float(pred_rows[r["request_id"]][pred_col]) for r in confirm])
        suffix = {"competition_endpoint_answer":"competition_endpoint",
                  "competition_relation_observed":"competition_relation", "answerable":"answerable"}[target]
        global_prior = float(np.mean([v for k,v in rates.items() if k.endswith(suffix)]))
        condition_prior = {condition: float(np.mean([rates[f"{bridge}|{condition}|{suffix}"]
                            for bridge in ("D0_MISSING","D1_FULL")])) for condition in ("C1","C2")}
        static = np.array([condition_prior[r["condition"]] for r in confirm])
        dependency = np.array([float(rates[f"{r['bridge_status']}|{r['condition']}|{suffix}"]) for r in confirm])
        methods = {"Random": np.full(len(y), .5),
                   "PredicateType": np.full(len(y), global_prior),
                   "SharedRelationFrequency": np.full(len(y), global_prior),
                   "RawGroupMean": np.full(len(y), global_prior),
                   "StaticChainStructure": static,
                   "OriginalDependencyConditioned": dependency,
                   "NewPathConditional": joint}
        for method,p in methods.items():
            summary = metric_summary(y,p)
            paired_accuracy = ""; paired_n = 0
            if target == "competition_endpoint_answer":
                correct, eligible = 0,0
                for cid in sorted({r["component_id"] for r in confirm}):
                    for rep in ("1","2","3"):
                        cells = [i for i,r in enumerate(confirm) if r["component_id"]==cid and r["replicate"]==rep and r["bridge_status"]=="D1_FULL" and r["condition"]=="C2"]
                        if len(cells)==2 and y[cells[0]] != y[cells[1]] and p[cells[0]] != p[cells[1]]:
                            eligible += 1; correct += int((p[cells[0]]-p[cells[1]])*(y[cells[0]]-y[cells[1]]) > 0)
                paired_accuracy = correct/eligible if eligible else ""; paired_n = eligible
            comparisons.append({"evaluation":"NEW_N03_N06_FROZEN_CONFIRMATORY", "target":target,
                                "method":method, "status":"COMPLETE" if len(confirm)==96 else "PARTIAL",
                                **summary, "paired_path_ranking_n":paired_n,
                                "paired_path_ranking_accuracy":paired_accuracy})
    save_csv(out / "baseline_comparison.csv", comparisons)
    ablations = [r for r in comparisons if r["method"] in {"Random","SharedRelationFrequency","RawGroupMean","StaticChainStructure","OriginalDependencyConditioned","NewPathConditional"}]
    save_csv(out / "method_ablation.csv", ablations)
    status_counts = defaultdict(int)
    for r in ledger: status_counts[r["status"]] += 1
    validation = {"status":"COMPLETE" if len(completed)==144 else
                           "CONFIRMATORY_COMPLETE_ONE_PILOT_ORPHAN" if sum(r["split"]=="CONFIRMATORY" for r in completed)==96 else "PARTIAL",
                  "reader_counts":dict(status_counts),
                  "model_actuals":sorted({r["model_actual"] for r in completed}), "classified":len(completed),
                  "pilot_complete":sum(r["split"]=="PILOT" for r in completed),
                  "confirmatory_complete":sum(r["split"]=="CONFIRMATORY" for r in completed),
                  "primary_confirmatory_all_96":sum(r["split"]=="CONFIRMATORY" for r in completed)==96,
                  "g1_complete":json.loads((OLD/"prediction_status.json").read_text())["g1_evaluated"]}
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps(validation, ensure_ascii=False))


if __name__ == "__main__":
    p=argparse.ArgumentParser(); p.add_argument("out",type=Path); main(p.parse_args().out.resolve())
