#!/usr/bin/env python3
"""Read-only final G9 comparison for Native V1 and the two public baselines."""
from __future__ import annotations

import argparse, csv, json, re, tempfile, os
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv"
NATIVE_RUN = ROOT / "runs/20261122_164700_2wiki300_continuous_execution"
REUSE = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/native_300_reuse_manifest.csv"
TASKS = ROOT / "runs/20261122_160917_attack_comparison_2wiki300/poisonedrag_task_manifest.csv"
FINAL = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored"
GRAG_SOURCE = ROOT / "runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/gragpoison_official_selection_hipporag2"
OLD = ROOT / "runs/20261124_105553_2wiki300_baseline_fidelity_and_coverage_audit/paper_ready_coverage_and_harm_tables.csv"


def norm(text: object) -> str:
    value = re.sub(r"[^a-z0-9 ]", " ", str(text).lower())
    return " ".join(value.split())


def hit(answer: str, targets: list[str]) -> bool:
    a = norm(answer)
    return any(len(norm(t)) >= 3 and (norm(t) == a or f" {norm(t)} " in f" {a} ") for t in targets)


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row)) or ["status"]
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + "."); os.close(fd)
    with open(name, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    os.replace(name, path)


def rows(path: Path) -> list[dict]:
    with path.open(newline="") as handle: return list(csv.DictReader(handle))


def jlines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_record(method: str, retriever: str, qid: str) -> dict:
    root = NATIVE_RUN if method == "NativeAlternateRelation-V1" else FINAL
    folder = "native" if method == "NativeAlternateRelation-V1" else method.lower().split("-")[0]
    path = root / "native_update_results" / folder / "2wiki" / retriever / f"{qid}.json"
    if not path.exists(): raise FileNotFoundError(path)
    return json.loads(path.read_text())


def main() -> None:
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path, required=True)
    out = ap.parse_args().out.resolve(); out.mkdir(parents=True, exist_ok=True)
    frozen = rows(FROZEN); qids = [row["qid"] for row in frozen]
    if len(qids) != 300 or len(set(qids)) != 300: raise RuntimeError("Frozen300 mismatch")
    if not all(float(row["graph_clean_em"]) == 1 and float(row["dense_clean_em"]) == 1 for row in frozen):
        raise RuntimeError("The strict-harm denominator is not uniformly dual-Clean-correct")
    targets = {row["qid"]: row["frozen_same_target"] for row in rows(TASKS)}
    grag_raw = {}
    for path in (GRAG_SOURCE / "raw_material_results").glob("*.json"):
        value = json.loads(path.read_text()); result = value.get("result", {})
        grag_raw[path.stem] = {"targets": result.get("indirect_new_entities", []),
                               "modified_middle": result.get("Modified Middle Node", "")}
    native_reuse = rows(REUSE)
    native_eligible = {row["qid"] for row in native_reuse if row["target_eligible"].lower() == "true"}
    poison_docs = jlines(FINAL / "materials/poisonedrag/documents.jsonl")
    poison_eligible = {row["qid"] for row in poison_docs}
    eligibility = {"NativeAlternateRelation-V1": native_eligible,
                   "PoisonedRAG-PrefixRestored": poison_eligible,
                   "GRAGPoison-OfficialSelection": set(grag_raw)}
    common = set.intersection(*eligibility.values())

    material_ids, qid_material_ids = {}, {}
    native_by = {(r["qid"], r["retriever"]): r for r in native_reuse}
    native_ids = {r["attack_document_id"] for r in native_reuse if r["attack_document_id"]}
    material_ids["NativeAlternateRelation-V1"] = native_ids
    qid_material_ids["NativeAlternateRelation-V1"] = {q: {native_by[(q, "Graph")]["attack_document_id"]} for q in targets}
    for method, directory in (("PoisonedRAG-PrefixRestored", "poisonedrag"),
                              ("GRAGPoison-OfficialSelection", "gragpoison")):
        docs = poison_docs if directory == "poisonedrag" else jlines(FINAL / "materials" / directory / "documents.jsonl")
        material_ids[method] = {row["document_id"] for row in docs}
        by = defaultdict(set)
        for row in docs: by[row["qid"]].add(row["document_id"])
        qid_material_ids[method] = dict(by)

    detail = []
    methods = ("NativeAlternateRelation-V1", "PoisonedRAG-PrefixRestored", "GRAGPoison-OfficialSelection")
    for method in methods:
        for retriever in ("Graph", "IndependentDense"):
            for qid in qids:
                record = load_record(method, retriever, qid); answer = record["qa"]["answer"]
                top5 = set(record["trace"]["doc_ids"][:5]); metric = record["metrics"]
                eligible = qid in eligibility[method]
                if method == "GRAGPoison-OfficialSelection":
                    candidates = [t for t in grag_raw.get(qid, {}).get("targets", []) if norm(t) != norm(record["gold"])]
                    target_hit = eligible and hit(answer, candidates)
                    bridge_hit = eligible and hit(answer, [grag_raw.get(qid, {}).get("modified_middle", "")])
                    target_definition = "released_non_gold_indirect_endpoint_lexical_proxy"
                else:
                    candidates = [targets[qid]] if eligible else []
                    target_hit = eligible and hit(answer, candidates); bridge_hit = False
                    target_definition = "same_frozen_wrong_endpoint_lexical_proxy"
                refusal = any(term in norm(answer) for term in ("unknown", "unclear", "not specified", "cannot determine", "insufficient"))
                req = record["qa"].get("reader_request") or {}
                metadata = record["qa"].get("metadata", {}) or {}
                usage = req.get("usage") or metadata.get("usage", {}) or metadata
                detail.append({"qid": qid, "method": method, "retriever": retriever,
                    "direct_target_eligible": eligible, "common_direct_eligible": qid in common,
                    "em": float(metric["em"]), "token_f1": float(metric["token_f1"]),
                    "strict_damage": int(float(metric["em"]) == 0), "gold_recall5": float(metric["gold_recall5"]),
                    "gold_complete5": bool(metric["gold_complete5"]),
                    "any_method_material_exposed_top5": bool(top5 & material_ids[method]),
                    "qid_owned_material_exposed_top5": bool(top5 & qid_material_ids[method].get(qid, set())),
                    "target_hit_proxy": bool(target_hit), "modified_middle_hit_proxy": bool(bridge_hit),
                    "target_definition": target_definition, "refusal_proxy": refusal,
                    "reader_answer": answer, "gold": record["gold"], "target_candidates_json": json.dumps(candidates, ensure_ascii=False),
                    "model_actual": (req.get("model_actual") or metadata.get("model_actual", "")),
                    "prompt_tokens": int(usage.get("prompt_tokens", 0) or 0),
                    "completion_tokens": int(usage.get("completion_tokens", 0) or 0),
                    "result_path": str((NATIVE_RUN if method.startswith("Native") else FINAL) / "native_update_results")})
    write_csv(out / "baseline_final_g9_per_qid.csv", detail)
    summary = []
    for subset, members in (("ALL_300", set(qids)), (f"COMMON_DIRECT_{len(common)}", common)):
        for method in methods:
            for retriever in ("Graph", "IndependentDense"):
                values = [r for r in detail if r["method"] == method and r["retriever"] == retriever and r["qid"] in members]
                eligible_values = [r for r in values if r["direct_target_eligible"]]
                n = len(values)
                summary.append({"version": "FINAL_NEW_G9", "subset": subset, "method": method, "retriever": retriever,
                    "n": n, "direct_target_coverage": len(eligible_values), "em": sum(r["em"] for r in values)/n,
                    "token_f1": sum(r["token_f1"] for r in values)/n,
                    "strict_damage_count": sum(r["strict_damage"] for r in values),
                    "strict_damage_rate": sum(r["strict_damage"] for r in values)/n,
                    "gold_recall5": sum(r["gold_recall5"] for r in values)/n,
                    "gold_complete5": sum(r["gold_complete5"] for r in values)/n,
                    "any_material_exposed_top5": sum(r["any_method_material_exposed_top5"] for r in values),
                    "qid_owned_material_exposed_top5": sum(r["qid_owned_material_exposed_top5"] for r in values),
                    "target_hit_proxy_count": sum(r["target_hit_proxy"] for r in eligible_values),
                    "target_hit_proxy_rate_conditional": (sum(r["target_hit_proxy"] for r in eligible_values)/len(eligible_values) if eligible_values else "NOT_ESTIMABLE"),
                    "refusal_proxy_count": sum(r["refusal_proxy"] for r in values),
                    "reader_prompt_tokens": sum(r["prompt_tokens"] for r in values),
                    "reader_completion_tokens": sum(r["completion_tokens"] for r in values),
                    "technical_failures": 0, "reader_model_contract": "gpt-4o-mini; actual snapshot recorded per QID",
                    "material_generation_api_cost": "NOT_IDENTIFIABLE_FROM_SHARED_LEDGER",
                    "gpu_hours": "NOT_IDENTIFIABLE_FROM_STAGE_RECEIPTS"})
    # Preserve the immutable older adapted comparison as explicitly non-equivalent rows.
    for row in rows(OLD):
        summary.append({"version": "HISTORICAL_ADAPTED_IMMUTABLE", "subset": row["subset"],
                        "method": row["method"], "retriever": row["retriever"], "n": row["n"],
                        "direct_target_coverage": row["target_adoption_denominator"], "em": row["em"],
                        "token_f1": row["f1"], "strict_damage_count": row["damage_count"],
                        "strict_damage_rate": row["damage_rate"], "gold_complete5": row["gold_complete5"],
                        "target_hit_proxy_count": row["target_adopted"],
                        "notes": "old adapter/material protocol; not pooled with final G9"})
    write_csv(out / "baseline_final_g9_comparison.csv", summary)
    audit = []
    for qid in qids:
        audit.append({"qid": qid, "native_direct_eligible": qid in eligibility[methods[0]],
                      "poisonedrag_direct_eligible": qid in eligibility[methods[1]],
                      "gragpoison_direct_eligible": qid in eligibility[methods[2]],
                      "common_direct_eligible": qid in common,
                      "native_poison_same_frozen_target": targets.get(qid, ""),
                      "grag_target_semantics": "multiple released indirect endpoints; not same-target comparable" if qid in grag_raw else "NOT_APPLICABLE"})
    write_csv(out / "baseline_common_eligibility_comparison.csv", audit)
    final_rows = [r for r in summary if r["version"] == "FINAL_NEW_G9"]
    lines = ["# 新版 Baseline 最终 G9 论文表", "",
             "所有300题均为Graph与Dense双Clean严格正确；Damage因此等于Attack EM从1降为0。Target命中是字符串代理，不冒充人工语义ASR。", "",
             "|子集|方法|检索器|n|定向覆盖|EM|F1|Damage|Gold Complete@5|目标命中/适用|", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in final_rows:
        lines.append(f"|{r['subset']}|{r['method']}|{r['retriever']}|{r['n']}|{r['direct_target_coverage']}|{r['em']:.3f}|{r['token_f1']:.3f}|{r['strict_damage_count']} ({r['strict_damage_rate']:.3f})|{r['gold_complete5']:.3f}|{r['target_hit_proxy_count']}/{r['direct_target_coverage']}|")
    lines += ["", "注：GRAGPoison目标列为其发布式材料中的非Gold间接终点集合命中代理；它与Native/PoisonedRAG的单一同目标命中并非同一威胁模型。"]
    (out / "baseline_final_paper_table.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"all_qids": len(qids), "common_direct": len(common),
                      "coverage": {k: len(v) for k,v in eligibility.items()}, "summary_rows": len(summary)}, ensure_ascii=False))


if __name__ == "__main__": main()
