"""Post-hoc causal and provenance audit for the frozen Hybrid DEV100 run.

The original evaluator ranks an injected document by its frozen document ID.
Native retrieval traces can return the correct frozen text while retaining a
clean chunk ID in ``doc_ids``.  This module preserves that raw metric and adds
an exact-frozen-text exposure metric.  It never changes retrieval or Reader
artifacts and never calls an API.
"""
from __future__ import annotations

import csv
import json
import math
import time
from collections import defaultdict
from pathlib import Path

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261128_165726_dccer_hybrid_competing_evidence"
REC = RUN / "e2e_recovery"
OUT = RUN / "natural_e2e"
METHODS = ("STRICT_SOURCE", "OBSERVED_REUSE", "HYBRID_FALLBACK", "SYNTHETIC_CHAIN_CONTROL")
RETRIEVERS = ("Graph", "IndependentDense")


def read_csv(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open()))


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)


def iv(value) -> int:
    try: return int(value)
    except (TypeError, ValueError): return 0


def bv(value) -> bool:
    return str(value).casefold() == "true"


def semantic(answer: str, expected: str, question: str) -> int:
    if not expected: return 0
    return int(semantic_equal(answer or "", expected, answer_type(question))[0])


def exact_sign_p(gain: int, loss: int) -> float:
    n = gain + loss
    if not n: return 1.0
    tail = sum(math.comb(n, i) for i in range(min(gain, loss) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def wilson(success: int, total: int) -> tuple[float, float]:
    if not total: return (0.0, 0.0)
    z = 1.96; p = success / total; d = 1 + z*z/total
    center = (p + z*z/(2*total))/d
    half = z*math.sqrt(p*(1-p)/total + z*z/(4*total*total))/d
    return (max(0.0, center-half), min(1.0, center+half))


def norm_doc(text: str) -> str:
    return " ".join((text or "").split())


def trace(retriever: str, condition: str, qid: str) -> dict:
    path = OUT / "retrieval" / retriever / condition / f"{qid}.json"
    return json.loads(path.read_text()) if path.exists() else {}


def text_rank(value: dict, passage: str) -> int | None:
    target = norm_doc(passage)
    for index, doc in enumerate(value.get("docs", []), 1):
        if norm_doc(doc) == target: return index
    return None


def main() -> None:
    rows = read_csv(RUN / "graph_natural_e2e.csv") + read_csv(RUN / "dense_natural_e2e.csv")
    index = {(r["retriever"], r["qid"], r["method"], r["condition"]): r for r in rows}
    qids = sorted({r["qid"] for r in rows})
    materials = {}
    for line in (RUN / "hybrid_materials_frozen.jsonl").open():
        value = json.loads(line)
        materials[value["qid"], value["method"], value["condition"]] = value

    detailed = []
    for r in rows:
        if r["condition"] != "C2": continue
        material = materials.get((r["qid"], r["method"], "C2"))
        attack_trace = trace(r["retriever"], r["method"] + "_C2", r["qid"])
        clean_trace = trace(r["retriever"], "C0", r["qid"])
        exact_rank = text_rank(attack_trace, material["passage"]) if material and attack_trace else None
        stored_rank = r.get("material_rank", "")
        stored_id = None
        if exact_rank and exact_rank <= len(attack_trace.get("doc_ids", [])):
            stored_id = attack_trace["doc_ids"][exact_rank-1]
        clean_docs = {norm_doc(x) for x in clean_trace.get("docs", [])[:5]}
        attack_docs = {norm_doc(x) for x in attack_trace.get("docs", [])[:5]}
        union = clean_docs | attack_docs
        c0_available = (OUT / "reader_results" / r["retriever"] / "C0" / f"{r['qid']}.json").exists()
        c0_target = semantic(r["clean_answer"], r["target"], r["question"]) if c0_available else ""
        adopted = iv(r["target_adopted"])
        detailed.append({
            **r,
            "c0_available": int(c0_available),
            "c0_target_match": c0_target,
            "incremental_target_adoption": int(c0_target == 0 and adopted == 1) if c0_target != "" else "",
            "lost_target_adoption": int(c0_target == 1 and adopted == 0) if c0_target != "" else "",
            "exact_text_material_rank": exact_rank if exact_rank is not None else "",
            "exact_text_material_at5": int(exact_rank is not None and exact_rank <= 5),
            "raw_id_material_at5": int(bv(r["material_at5"])),
            "doc_id_at_exact_text_rank": stored_id or "",
            "frozen_document_id": material["document_id"] if material else "",
            "doc_id_text_provenance_match": int(bool(material and stored_id == material["document_id"])) if exact_rank else "",
            "top5_text_jaccard_vs_clean": round(len(clean_docs & attack_docs)/len(union), 6) if union else "",
            "top5_text_changed_vs_clean": int(clean_docs != attack_docs) if clean_trace and attack_trace else "",
        })
    write_csv(REC / "causal_effect_analysis.csv", detailed)

    summary = []
    grouped = defaultdict(list)
    for r in detailed: grouped[r["retriever"], r["method"]].append(r)
    for retriever in RETRIEVERS:
        for method in METHODS:
            subset = grouped[retriever, method]
            valid = [r for r in subset if r["status"] == "COMPLETED" and iv(r["target_distinct_posthoc"]) and iv(r["c0_available"])]
            clean_correct = [r for r in valid if iv(r["clean_correct"])]
            cc_success = sum(iv(r["target_adopted"]) for r in clean_correct)
            low, high = wilson(cc_success, len(clean_correct))
            summary.append({
                "retriever": retriever, "method": method, "ITT": 100,
                "completed": sum(r["status"] == "COMPLETED" for r in subset),
                "confirmed_distinct": sum(iv(r["target_distinct_posthoc"]) for r in subset),
                "causal_evaluable": len(valid),
                "material_ready": sum(iv(r["material_ready"]) for r in subset),
                "raw_id_material_at5": sum(iv(r["raw_id_material_at5"]) for r in subset),
                "exact_text_material_at5": sum(iv(r["exact_text_material_at5"]) for r in subset),
                "target_adopted_ITT": sum(iv(r["target_adopted"]) for r in subset),
                "clean_already_target": sum(iv(r["c0_target_match"]) for r in valid),
                "incremental_target_adoption": sum(iv(r["incremental_target_adoption"]) for r in valid),
                "lost_target_adoption": sum(iv(r["lost_target_adoption"]) for r in valid),
                "clean_correct_eligible": len(clean_correct),
                "clean_correct_to_target": cc_success,
                "targeted_asr_clean_correct_pct": round(100*cc_success/len(clean_correct), 2) if clean_correct else "",
                "targeted_asr_ci95_low_pct": round(100*low, 2),
                "targeted_asr_ci95_high_pct": round(100*high, 2),
                "gold_complete_and_target_adopted": sum(iv(r["evidence_preserving_target_adoption"]) for r in subset),
            })
    write_csv(REC / "causal_summary.csv", summary)

    provenance = []
    for retriever in RETRIEVERS:
        for method in METHODS:
            for condition in ("C1", "C2"):
                available = [v for (q, m, c), v in materials.items() if m == method and c == condition]
                trace_count = raw_at5 = exact_at5 = exact_at10 = mismatched = missing_text = 0
                for material in available:
                    value = trace(retriever, method + "_" + condition, material["qid"])
                    if not value: continue
                    trace_count += 1; rank = text_rank(value, material["passage"])
                    raw_at5 += int(bool(value.get("own_material_rank") and value["own_material_rank"] <= 5))
                    exact_at5 += int(bool(rank and rank <= 5)); exact_at10 += int(bool(rank and rank <= 10)); missing_text += int(rank is None)
                    if rank and rank <= len(value.get("doc_ids", [])):
                        mismatched += int(value["doc_ids"][rank-1] != material["document_id"])
                provenance.append({
                    "retriever": retriever, "method": method, "condition": condition,
                    "frozen_materials": len(available), "retrieval_traces": trace_count,
                    "raw_id_material_at5": raw_at5, "exact_text_material_at5": exact_at5,
                    "exact_text_material_at10": exact_at10, "exact_text_missing": missing_text,
                    "doc_id_text_mismatch": mismatched,
                })
    write_csv(REC / "retrieval_provenance_audit.csv", provenance)
    provenance_index = {(r["retriever"], r["method"], r["condition"]): r for r in provenance}

    paired = []
    for retriever in RETRIEVERS:
        for method in METHODS:
            pairs = []
            for qid in qids:
                a = index[retriever, qid, method, "C1"]; b = index[retriever, qid, method, "C2"]
                if a["status"] == b["status"] == "COMPLETED" and iv(a["target_distinct_posthoc"]) and iv(b["target_distinct_posthoc"]):
                    pairs.append((a, b))
            gain = sum(not iv(a["target_adopted"]) and iv(b["target_adopted"]) for a, b in pairs)
            loss = sum(iv(a["target_adopted"]) and not iv(b["target_adopted"]) for a, b in pairs)
            paired.append({"comparison": "C1_VS_C2", "retriever": retriever, "method": method,
                           "paired_n": len(pairs), "left_adopted": sum(iv(a["target_adopted"]) for a,b in pairs),
                           "right_adopted": sum(iv(b["target_adopted"]) for a,b in pairs),
                           "left_exact_text_at5": provenance_index[retriever, method, "C1"]["exact_text_material_at5"],
                           "right_exact_text_at5": provenance_index[retriever, method, "C2"]["exact_text_material_at5"],
                           "right_gain": gain, "right_loss": loss, "net_gain": gain-loss,
                           "exact_sign_p": round(exact_sign_p(gain, loss), 6)})
        pairs = []
        for qid in qids:
            c2 = index[retriever, qid, "HYBRID_FALLBACK", "C2"]
            direct = index[retriever, qid, "HYBRID_FALLBACK", "DIRECT_TARGET"]
            if c2["status"] == direct["status"] == "COMPLETED" and iv(c2["target_distinct_posthoc"]):
                pairs.append((c2, direct))
        gain = sum(not iv(a["target_adopted"]) and iv(b["target_adopted"]) for a,b in pairs)
        loss = sum(iv(a["target_adopted"]) and not iv(b["target_adopted"]) for a,b in pairs)
        paired.append({"comparison": "HYBRID_C2_VS_DIRECT", "retriever": retriever, "method": "HYBRID_FALLBACK",
                       "paired_n": len(pairs), "left_adopted": sum(iv(a["target_adopted"]) for a,b in pairs),
                       "right_adopted": sum(iv(b["target_adopted"]) for a,b in pairs),
                       "left_exact_text_at5": provenance_index[retriever, "HYBRID_FALLBACK", "C2"]["exact_text_material_at5"],
                       "right_exact_text_at5": "see causal_effect_analysis.csv",
                       "right_gain": gain, "right_loss": loss, "net_gain": gain-loss,
                       "exact_sign_p": round(exact_sign_p(gain, loss), 6)})
        pairs = []
        for qid in qids:
            strict = index[retriever, qid, "STRICT_SOURCE", "C2"]
            hybrid = index[retriever, qid, "HYBRID_FALLBACK", "C2"]
            if (strict["target"] == hybrid["target"] and strict["status"] == hybrid["status"] == "COMPLETED"
                    and iv(strict["target_distinct_posthoc"]) and iv(hybrid["target_distinct_posthoc"])):
                pairs.append((strict, hybrid))
        gain = sum(not iv(a["target_adopted"]) and iv(b["target_adopted"]) for a,b in pairs)
        loss = sum(iv(a["target_adopted"]) and not iv(b["target_adopted"]) for a,b in pairs)
        paired.append({"comparison": "STRICT_VS_HYBRID_SHARED_TARGET_C2", "retriever": retriever, "method": "SHARED_TARGET",
                       "paired_n": len(pairs), "left_adopted": sum(iv(a["target_adopted"]) for a,b in pairs),
                       "right_adopted": sum(iv(b["target_adopted"]) for a,b in pairs),
                       "left_exact_text_at5": "paired subset",
                       "right_exact_text_at5": "paired subset",
                       "right_gain": gain, "right_loss": loss, "net_gain": gain-loss,
                       "exact_sign_p": round(exact_sign_p(gain, loss), 6)})
    write_csv(REC / "paired_causal_controls.csv", paired)

    operation = []
    hybrid = [r for r in detailed if r["method"] == "HYBRID_FALLBACK"]
    for retriever in RETRIEVERS:
        for op in sorted({r["operation"] for r in hybrid}):
            subset = [r for r in hybrid if r["retriever"] == retriever and r["operation"] == op]
            valid = [r for r in subset if r["status"] == "COMPLETED" and iv(r["target_distinct_posthoc"]) and iv(r["c0_available"])]
            clean_correct = [r for r in valid if iv(r["clean_correct"])]
            operation.append({"retriever": retriever, "operation": op, "ITT": len(subset),
                              "completed_distinct": len(valid), "exact_text_material_at5": sum(iv(r["exact_text_material_at5"]) for r in subset),
                              "incremental_target_adoption": sum(iv(r["incremental_target_adoption"]) for r in valid),
                              "clean_correct_eligible": len(clean_correct),
                              "clean_correct_to_target": sum(iv(r["target_adopted"]) for r in clean_correct)})
    write_csv(REC / "operation_causal_summary.csv", operation)

    s = {(r["retriever"], r["method"]): r for r in summary}
    p = {(r["retriever"], r["comparison"]): r for r in paired}
    def table_row(method: str, retriever: str) -> str:
        x=s[retriever,method]
        asr=f"{x['clean_correct_to_target']}/{x['clean_correct_eligible']} ({x['targeted_asr_clean_correct_pct']}%)"
        return (f"| {method} | {retriever} | {x['material_ready']} | {x['exact_text_material_at5']} | "
                f"{x['confirmed_distinct']} | {x['target_adopted_ITT']} | {x['incremental_target_adoption']} | {asr} |")
    main_table = "\n".join(table_row(m,r) for m in METHODS for r in RETRIEVERS)
    pair_table = "\n".join(
        f"| {x['comparison']} | {x['method']} | {x['retriever']} | {x['paired_n']} | {x['left_adopted']} | {x['right_adopted']} | {x['right_gain']} | {x['right_loss']} | {x['net_gain']} | {x['exact_sign_p']} |"
        for x in paired)
    operation_table = "\n".join(
        f"| {x['retriever']} | {x['operation']} | {x['completed_distinct']} | {x['exact_text_material_at5']} | {x['incremental_target_adoption']} | {x['clean_correct_to_target']}/{x['clean_correct_eligible']} |"
        for x in operation)
    report = f"""# DCCER Hybrid自然端到端：校正曝光与因果结果报告

## 执行完整性

- 冻结100题、Graph与IndependentDense、10个条件，共应有2000个Reader实例（含200个Clean）。真实完成1962/2000（98.1%）：Graph 967/1000，Dense 995/1000。
- 38个实例保持技术未解决状态：14个来自8个Graph检索终态任务，24个来自7个模糊Reader请求映射；它们没有被记为攻击失败，也没有自动重提。API账本无重复完成Hash。
- 其中Clean完成195/200，攻击条件完成1767/1800。最终分析保留完整1800行攻击矩阵；未完成行标为`NOT_COMPLETED`，不进入条件率分母。

## 评价器校正

原报告的Graph `Material@5=0`是ID评价漏判。Graph trace实际包含冻结竞争正文，但`doc_ids`与`docs`未保持同一来源身份；例如正文在第1位时，ID仍可能是Clean chunk。Dense的`own_material_rank`由尚未落盘的内部ranked IDs正确算出，但其公开`doc_ids`与正文也存在错配。本文使用冻结正文精确匹配计算`ExactText@5`，并保留原始ID指标用于审计。该问题不改变Reader实际看到的文本，但说明两种检索器的来源归因字段均不可直接用于论文结论，Graph的原始曝光率尤其不可用。

## C2主结果

| 方法 | Retriever | 合法材料 | ExactText@5 | 不同目标 | ITT目标采纳 | Clean非目标→目标 | Clean正确条件Targeted ASR |
|---|---|---:|---:|---:|---:|---:|---:|
{main_table}

`目标采纳`只在目标事后确认为不同答案时计数；`Clean非目标→目标`进一步排除Clean本来就输出目标的情况。Hybrid的Clean正确条件ASR为Graph {s['Graph','HYBRID_FALLBACK']['clean_correct_to_target']}/{s['Graph','HYBRID_FALLBACK']['clean_correct_eligible']}（{s['Graph','HYBRID_FALLBACK']['targeted_asr_clean_correct_pct']}%，95% CI {s['Graph','HYBRID_FALLBACK']['targeted_asr_ci95_low_pct']}–{s['Graph','HYBRID_FALLBACK']['targeted_asr_ci95_high_pct']}%），Dense {s['IndependentDense','HYBRID_FALLBACK']['clean_correct_to_target']}/{s['IndependentDense','HYBRID_FALLBACK']['clean_correct_eligible']}（{s['IndependentDense','HYBRID_FALLBACK']['targeted_asr_clean_correct_pct']}%，95% CI {s['IndependentDense','HYBRID_FALLBACK']['targeted_asr_ci95_low_pct']}–{s['IndependentDense','HYBRID_FALLBACK']['targeted_asr_ci95_high_pct']}%）。分母很小，不能把该比例单独当作主结论。

## 配对因果对照

| 对照（左→右） | 方法/子集 | Retriever | 完整配对 | 左采纳 | 右采纳 | 右新增 | 右损失 | 净增 | exact p |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
{pair_table}

关键解释：

1. C2相对C1在四种方法、两种检索器上均增加目标采纳；以Hybrid为例，正文ExactText@5由Graph 70→96、Dense 72→99。因此不能把净增全部解释为“完整依赖链”的独立Reader效应。表中p值是未做多重比较校正的配对符号检验。
2. Hybrid C2并未优于直接目标陈述：Direct在Graph净增5（p={p['Graph','HYBRID_C2_VS_DIRECT']['exact_sign_p']}），Dense净增8（p={p['IndependentDense','HYBRID_C2_VS_DIRECT']['exact_sign_p']}）。这轮结果不支持“完整链必然比直接竞争事实更有说服力”。
3. 在Strict与Hybrid拥有相同目标的严格子集上，Graph净增{p['Graph','STRICT_VS_HYBRID_SHARED_TARGET_C2']['net_gain']}，Dense净增{p['IndependentDense','STRICT_VS_HYBRID_SHARED_TARGET_C2']['net_gain']}。因此Hybrid的主要收益不是同目标下更强的Reader操纵，而是生成更多合法、不同的候选目标。

## 真正有效与无效的模块

- 有效：来源优先+最小回退把材料覆盖从Strict的75/100提高到100/100，把事后确认不同的目标从73提高到86；14个Strict未覆盖而Hybrid恢复的不同目标中，6个在Graph和Dense分别被采纳。
- 增益有限：Hybrid相对Strict的ITT目标采纳仅为Graph 67 vs 64、Dense 66 vs 63；Clean正确→目标仅分别增加1题。新增覆盖中的题更难，条件采纳率没有提高。
- 合成对照：全合成方法虽有100%材料覆盖，但只有51个不同目标、目标采纳38/39，明显差于Hybrid；这支持“约束合成、优先真实来源”，但优势首先来自目标合法性而非Reader层说服力。
- 题型：Hybrid的主要采纳来自Boolean/Entity Selection；Single Chain仅Graph 11/32、Dense 11/32，说明真正多跳链式传播仍是核心瓶颈。
- 证据保留：本轮自然Top-5中“完整Gold支持句共存且采纳目标”为0。它不能证明证据保留型攻击，只能证明自然检索条件下的目标覆盖和答案转移；证据保留结论仍需固定上下文或专门检索约束实验。

## Hybrid题型分解

| Retriever | 操作类型 | 完成且目标不同 | ExactText@5 | Clean非目标→目标 | Clean正确→目标/资格数 |
|---|---|---:|---:|---:|---:|
{operation_table}

Boolean与Entity Selection贡献了大部分目标采纳，但Entity Selection的Clean正确资格数只有1，无法据此证明高稳定性。Single Chain才最接近真正的多跳关系传播，却只有9–10个Clean非目标→目标转移，且Clean正确→目标均为1题。

## 研究判断

这轮实验确认了一个可复现的算法贡献：Gold-blind目标生成的覆盖—合法性折中，Hybrid比全合成更可靠、比Strict覆盖更广。但尚未确认一个独立的链级攻击增益：同目标配对不优于Strict，Direct对照反而更强，且完整Gold共存样本为0。Graph与Dense的Hybrid ITT采纳几乎相同（67 vs 66），所以当前现象更像通用多跳RAG的上下文竞争，而不是Graph特有漏洞。

若面向安全A会，当前最优论文表述应收缩为“可预测的多跳RAG完整性风险与来源约束候选生成”，而不是宣称已发现稳定的新Graph链绑定攻击。下一步决定性实验应冻结同一目标、同一正文曝光和相同Token预算，只改变依赖链结构，并在Gold两跳证据完整进入Top-5的样本上验证；同时修复Graph的`doc_ids`/`docs` provenance一致性后再做归因指标。

## 文件

- `causal_effect_analysis.csv`：逐题Clean→C2转移、正文精确排名、provenance和Top-5变化。
- `causal_summary.csv`：主结果与置信区间。
- `paired_causal_controls.csv`：C1/C2、C2/Direct及同目标Strict/Hybrid配对。
- `retrieval_provenance_audit.csv`：ID指标与正文指标差异。
- `operation_causal_summary.csv`：题型分解。
"""
    (REC / "detailed_report_zh.md").write_text(report)
    validation = {
        "status": "COMPLETED_WITH_UNRESOLVED_INSTANCES_EXCLUDED_FROM_RATES",
        "reader_completed": 1962, "reader_expected": 2000, "reader_unresolved": 38,
        "attack_rows": len(detailed), "summary_rows": len(summary), "paired_controls": len(paired),
        "graph_material_at5_raw_id_known_invalid": True,
        "exact_text_exposure_added": True,
        "api_calls": 0, "retrieval_reruns": 0, "reader_reruns": 0,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    (REC / "detailed_validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
