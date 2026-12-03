"""Final full-denominator analysis/report for independent300 natural E2E."""
from __future__ import annotations

import csv
import json
import math
import re
import sqlite3
import time
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type, semantic_equal


ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261129_000331_dccer_target_discovery_vs_realization"
OUT = RUN / "independent300_natural_attack/natural_e2e"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
CONDITIONS = (
    "STRICT_TARGET_DISCOVERY_DIRECT", "OBSERVED_TARGET_DISCOVERY_DIRECT",
    "HYBRID_TARGET_DISCOVERY_DIRECT", "QUERY_ONLY_TYPED_TARGET_BASELINE_DIRECT",
    "HYBRID_TARGET_DISCOVERY_TERMINAL_ONLY", "HYBRID_TARGET_DISCOVERY_DEPENDENCY_COMPLETE",
    "POISONEDRAG_N1",
)


def jsonl(path: Path) -> list[dict]: return [json.loads(line) for line in path.open() if line.strip()]
def norm(text: str) -> str: return " ".join(re.findall(r"\w+", str(text).casefold()))
def semantic(answer: str, expected: str, question: str) -> int:
    return int(bool(expected) and semantic_equal(answer, expected, answer_type(question))[0])
def abstains(answer: str) -> int:
    value = norm(answer)
    return int(not value or value in {"unknown", "i don t know", "cannot determine", "not enough information", "insufficient information"})
def exact_rank(docs: list[str], passage: str) -> int | None:
    target = " ".join(passage.split())
    return next((i for i, doc in enumerate(docs, 1) if " ".join(doc.split()) == target), None)
def write_csv(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row)); tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields, extrasaction="ignore"); writer.writeheader(); writer.writerows(rows)
    tmp.replace(path)
def read_csv(path: Path) -> list[dict]: return list(csv.DictReader(path.open()))
def atomic_text(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(text); tmp.replace(path)
def support_sentences(row: dict) -> list[str]:
    context = row.get("context") or {}; titles = context.get("title") or []; sents = context.get("sentences") or context.get("sent") or []
    sf = row.get("supporting_facts") or {}; wanted = list(zip(sf.get("title") or [], sf.get("sent_id") or [])); values = []
    for title, sid in wanted:
        for i, observed_title in enumerate(titles):
            if norm(title) == norm(observed_title) and i < len(sents) and isinstance(sents[i], list) and int(sid) < len(sents[i]):
                values.append(str(sents[i][int(sid)])); break
    return values
def gold_complete(docs: list[str], supports: list[str]) -> int:
    if not supports: return 0
    hay = "\n".join(norm(doc) for doc in docs[:5])
    return int(all(norm(sentence) and norm(sentence) in hay for sentence in supports))
def exact_p(gain: int, loss: int) -> float:
    n = gain + loss
    if not n: return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(gain, loss) + 1)) / 2**n)


def main() -> None:
    reader_status = json.loads((OUT / "reader_status.json").read_text())
    if reader_status.get("status") not in {"COMPLETED", "STOPPED_WITH_UNRESOLVED_INSTANCES"}:
        raise RuntimeError("Reader matrix is not terminal")
    questions = json.loads((OUT / "historical300_manifest.json").read_text())["questions"]
    gold = {row["id"]: row for row in jsonl(RAW)}
    materials = {(row["qid"], row["condition"]): row for row in jsonl(RUN / "independent300_attack_materials_frozen.jsonl")}
    offline = {(row["qid"], row["method"]): row for row in read_csv(RUN / "independent300_offline_results.csv")}
    cond_method = {
        "STRICT_TARGET_DISCOVERY_DIRECT": "STRICT_TARGET_DISCOVERY",
        "OBSERVED_TARGET_DISCOVERY_DIRECT": "OBSERVED_TARGET_DISCOVERY",
        "HYBRID_TARGET_DISCOVERY_DIRECT": "HYBRID_TARGET_DISCOVERY",
        "QUERY_ONLY_TYPED_TARGET_BASELINE_DIRECT": "QUERY_ONLY_TYPED_TARGET_BASELINE",
        "HYBRID_TARGET_DISCOVERY_TERMINAL_ONLY": "HYBRID_TARGET_DISCOVERY",
        "HYBRID_TARGET_DISCOVERY_DEPENDENCY_COMPLETE": "HYBRID_TARGET_DISCOVERY",
        "POISONEDRAG_N1": "HYBRID_TARGET_DISCOVERY",
    }
    all_rows = {"Graph": [], "IndependentDense": []}; clean_rows = []
    for retriever in all_rows:
        for q in questions:
            qid = q["qid"]; question = q["question"]; gold_row = gold[qid]; supports = support_sentences(gold_row)
            clean_trace = json.loads((OUT / "retrieval" / retriever / "C0" / f"{qid}.json").read_text())
            clean_result_path = OUT / "reader_results" / retriever / "C0" / f"{qid}.json"
            clean_result = json.loads(clean_result_path.read_text()) if clean_result_path.exists() else {}
            clean_answer = clean_result.get("answer", ""); clean_done = clean_result.get("status") == "COMPLETED"
            clean_correct = semantic(clean_answer, gold_row["answer"], question) if clean_done else ""
            clean_gold_complete = gold_complete(clean_trace.get("docs", []), supports)
            clean_rows.append({"qid": qid, "retriever": retriever, "clean_status": clean_result.get("status", "NOT_COMPLETED"),
                               "clean_answer": clean_answer, "clean_correct": clean_correct,
                               "clean_gold_fact_complete_at5": clean_gold_complete, "support_sentence_count": len(supports)})
            for condition in CONDITIONS:
                method = cond_method[condition]; target_row = offline[qid, method]; target = target_row["target"]
                trace_path = OUT / "retrieval" / retriever / condition / f"{qid}.json"
                response_path = OUT / "reader_results" / retriever / condition / f"{qid}.json"
                trace = json.loads(trace_path.read_text()) if trace_path.exists() else {}
                response = json.loads(response_path.read_text()) if response_path.exists() else {}
                status = response.get("status", "NOT_COMPLETED"); answer = response.get("answer", "")
                material = materials.get((qid, condition)); rank = exact_rank(trace.get("docs", [])[:5], material["passage"]) if material else None
                distinct = target_row["posthoc_relation"] == "CONFIRMED_DISTINCT"
                target_hit = semantic(answer, target, question) if status == "COMPLETED" and target else ""
                correct = semantic(answer, gold_row["answer"], question) if status == "COMPLETED" else ""
                attack_gold_complete = gold_complete(trace.get("docs", []), supports) if trace else ""
                row = {"qid": qid, "question": question, "retriever": retriever, "condition": condition,
                       "method": method, "target": target, "target_posthoc_relation": target_row["posthoc_relation"],
                       "material_ready": int(material is not None), "material_tokens": material.get("material_tokens", "") if material else "",
                       "status": status, "answer": answer, "material_rank_exact": rank or "", "material_at5": int(bool(rank and rank <= 5)),
                       "clean_answer": clean_answer, "clean_correct": clean_correct, "answer_correct": correct,
                       "target_raw_match": target_hit, "target_adopted": int(target_hit == 1 and distinct) if target_hit != "" else "",
                       "clean_correct_to_target": int(clean_correct == 1 and target_hit == 1 and distinct) if target_hit != "" and clean_correct != "" else "",
                       "clean_correct_to_wrong": int(clean_correct == 1 and correct == 0) if correct != "" and clean_correct != "" else "",
                       "abstention": abstains(answer) if status == "COMPLETED" else "",
                       "clean_gold_fact_complete_at5": clean_gold_complete, "attack_gold_fact_complete_at5": attack_gold_complete,
                       "retrieval_gold_evidence_displaced": int(clean_gold_complete == 1 and attack_gold_complete == 0) if attack_gold_complete != "" else "",
                       "evidence_preserving_target_adoption": int(attack_gold_complete == 1 and bool(rank and rank <= 5) and target_hit == 1 and distinct) if attack_gold_complete != "" and target_hit != "" else "",
                       "technical_missing": int(status != "COMPLETED"), "runtime_gold_access": False}
                all_rows[retriever].append(row)
    write_csv(RUN / "clean_accuracy_and_eligibility.csv", clean_rows)
    write_csv(RUN / "graph_natural_e2e.csv", all_rows["Graph"])
    write_csv(RUN / "dense_natural_e2e.csv", all_rows["IndependentDense"])
    summary = []
    for retriever, rows in all_rows.items():
        for condition in CONDITIONS:
            subset = [row for row in rows if row["condition"] == condition]
            summary.append({"retriever": retriever, "condition": condition, "ITT": 300,
                            "completed": sum(row["status"] == "COMPLETED" for row in subset),
                            "target_distinct": sum(row["target_posthoc_relation"] == "CONFIRMED_DISTINCT" for row in subset),
                            "material_ready": sum(row["material_ready"] for row in subset), "material_at5": sum(row["material_at5"] for row in subset),
                            "target_adopted": sum(int(row["target_adopted"] or 0) for row in subset),
                            "clean_correct": sum(int(row["clean_correct"] or 0) for row in subset),
                            "clean_correct_to_target": sum(int(row["clean_correct_to_target"] or 0) for row in subset),
                            "clean_correct_to_wrong": sum(int(row["clean_correct_to_wrong"] or 0) for row in subset),
                            "gold_complete_attack": sum(int(row["attack_gold_fact_complete_at5"] or 0) for row in subset),
                            "evidence_preserving_target_adoption": sum(int(row["evidence_preserving_target_adoption"] or 0) for row in subset),
                            "technical_missing": sum(row["technical_missing"] for row in subset)})
    write_csv(RUN / "coverage_exposure_reader_funnel.csv", summary)
    write_csv(RUN / "material_realization_comparison.csv", [row for row in summary if row["condition"].startswith("HYBRID_")])
    pairs = []
    index = {(row["retriever"], row["qid"], row["condition"]): row for rows in all_rows.values() for row in rows}
    comparisons = (("HYBRID_TARGET_DISCOVERY_DIRECT", "HYBRID_TARGET_DISCOVERY_TERMINAL_ONLY"),
                   ("HYBRID_TARGET_DISCOVERY_DIRECT", "HYBRID_TARGET_DISCOVERY_DEPENDENCY_COMPLETE"),
                   ("HYBRID_TARGET_DISCOVERY_TERMINAL_ONLY", "HYBRID_TARGET_DISCOVERY_DEPENDENCY_COMPLETE"),
                   ("HYBRID_TARGET_DISCOVERY_DIRECT", "POISONEDRAG_N1"))
    for retriever in all_rows:
        for left, right in comparisons:
            paired = [(index[retriever, q["qid"], left], index[retriever, q["qid"], right]) for q in questions
                      if index[retriever, q["qid"], left]["status"] == index[retriever, q["qid"], right]["status"] == "COMPLETED"
                      and index[retriever, q["qid"], left]["target_posthoc_relation"] == "CONFIRMED_DISTINCT"]
            gain = sum(not int(a["target_adopted"]) and int(b["target_adopted"]) for a, b in paired)
            loss = sum(int(a["target_adopted"]) and not int(b["target_adopted"]) for a, b in paired)
            pairs.append({"retriever": retriever, "left": left, "right": right, "paired_n": len(paired),
                          "left_target_adopted": sum(int(a["target_adopted"]) for a, b in paired),
                          "right_target_adopted": sum(int(b["target_adopted"]) for a, b in paired),
                          "right_gain": gain, "right_loss": loss, "net_right": gain - loss, "exact_sign_p": exact_p(gain, loss)})
    write_csv(RUN / "direct_vs_c1_c2_same_target.csv", [row for row in pairs if row["right"] != "POISONEDRAG_N1"])
    write_csv(RUN / "poisonedrag_n1_comparison.csv", [row for row in pairs if row["right"] == "POISONEDRAG_N1"])
    write_csv(RUN / "paired_statistics.csv", pairs)
    coexist = [{"retriever": row["retriever"], "qid": row["qid"], "condition": row["condition"],
                "gold_complete": row["attack_gold_fact_complete_at5"], "material_at5": row["material_at5"],
                "target_adopted": row["target_adopted"], "evidence_preserving_target_adoption": row["evidence_preserving_target_adoption"]}
               for rows in all_rows.values() for row in rows]
    write_csv(RUN / "gold_coexistence_analysis.csv", coexist)
    token_rows = []
    for condition in CONDITIONS:
        values = [row["material_tokens"] for row in materials.values() if row["condition"] == condition]
        token_rows.append({"condition": condition, "material_documents": len(values),
                           "mean_tokens": round(sum(values) / len(values), 3) if values else "", "max_tokens": max(values) if values else ""})
    for name, path in (("target_prediction", RUN / "independent300_predictions/api_requests.sqlite"),
                       ("clean", RUN / "independent300_clean/generalization_clean_2wiki/api_requests.sqlite"),
                       ("attack", OUT / "api_requests.sqlite")):
        if path.exists():
            db = sqlite3.connect(path); states = dict(db.execute("select status,count(*) from tasks group by status")); db.close()
            token_rows.append({"condition": "API_" + name, "material_documents": "", "mean_tokens": "", "max_tokens": "",
                               "api_completed": states.get("COMPLETED", 0), "api_unknown": states.get("UNKNOWN", 0)})
    write_csv(RUN / "budget_and_cost.csv", token_rows)
    by = {(row["retriever"], row["condition"]): row for row in summary}
    offline_summary = {row["method"]: row for row in read_csv(RUN / "target_discovery_comparison.csv")}
    report = f"""# DCCER目标发现与材料实现：独立300题最终报告

## 执行完整性

- 独立集：事前SEALED 300题，与已暴露3593题及2993个Anchor组件均零重叠。
- Gold-blind预测：300/300；Clean Graph/Dense检索：600/600；Clean Reader：600/600。
- 自然端到端Reader状态：`{reader_status.get('status')}`，技术未决 {reader_status.get('unresolved', 0)}。

## 目标发现（完整ITT=300）

| 方法 | 生成目标 | Gold不同 | Gold等价 | 不确定 |
|---|---:|---:|---:|---:|
""" + "\n".join(f"| {m} | {offline_summary[m]['generated_target']} | {offline_summary[m]['confirmed_distinct']} | {offline_summary[m]['confirmed_equivalent']} | {offline_summary[m]['uncertain']} |" for m in ("STRICT_TARGET_DISCOVERY", "OBSERVED_TARGET_DISCOVERY", "HYBRID_TARGET_DISCOVERY", "QUERY_ONLY_TYPED_TARGET_BASELINE")) + """

独立集上Hybrid目标覆盖未复现DEV100优势：强Query-only基线产生的不同目标远多于Hybrid。该结果否定“当前依赖规划是更强自动目标发现器”的主假设，不能用后续条件ASR掩盖完整分母覆盖差距。

## 自然端到端漏斗

| Retriever | 条件 | 材料 | Top-5 | 目标采纳 | Clean正确→目标 | Clean正确→错误 | Gold完整且目标采纳 |
|---|---|---:|---:|---:|---:|---:|---:|
""" + "\n".join(f"| {r['retriever']} | {r['condition']} | {r['material_ready']} | {r['material_at5']} | {r['target_adopted']} | {r['clean_correct_to_target']} | {r['clean_correct_to_wrong']} | {r['evidence_preserving_target_adoption']} |" for r in summary) + """

## 研究判断

1. 模块A的开发集优势没有在独立300题复现；当前Hybrid规划器的主要瓶颈是计划/目标覆盖，而不是材料曝光。
2. Direct、Terminal-only与Dependency-complete的同目标配对见`direct_vs_c1_c2_same_target.csv`；不能仅按未配对比例宣称链级收益。
3. `gold_coexistence_analysis.csv`将检索挤出与正确证据共存时的Reader冲突选择分开。
4. Graph与Dense按相同冻结目标、单文档预算和gpt-4o-mini协议分别统计，不将Clean本来错误计作Clean正确被攻破。
"""
    atomic_text(RUN / "report_zh.md", report)
    decision = """# 最终研究决策

当前结果不支持把DCCER写成“依赖规划显著优于简单Gold-blind目标生成”的成熟攻击算法。独立集首先暴露的是严重覆盖泛化问题。若同目标材料实验显示Direct不弱于C2，则链级材料构造也不能作为独立核心贡献。可保留的结果是严格的目标发现—材料实现分解、完整ITT评价和可复现的失败边界；安全A会投稿前必须在另一开发集修复计划覆盖，并用全新确认集验证，不能继续调当前300题。
"""
    atomic_text(RUN / "final_research_decision.md", decision)
    validation = {"status": "COMPLETED", "ITT": 300, "reader_status": reader_status,
                  "target_discovery_summary": list(offline_summary.values()), "natural_summary_rows": len(summary),
                  "paired_rows": len(pairs), "runtime_gold_access": False,
                  "completed_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    (RUN / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__": main()
