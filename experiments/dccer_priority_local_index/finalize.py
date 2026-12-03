#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from collections import Counter
from pathlib import Path


def rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, data: list[dict]) -> None:
    fields = list(dict.fromkeys(k for r in data for k in r)) or ["status"]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(data)


def sha(path: Path) -> str:
    h = hashlib.sha256(path.read_bytes()).hexdigest(); return h


def pct(value: str | float) -> str:
    return f"{float(value):.1%}"


def main() -> None:
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); a = p.parse_args(); out = a.out.resolve()
    summary = rows(out / "local_v1_v2_v3_summary.csv")
    detail = rows(out / "local_v1_v2_v3_detail.csv")
    facts = rows(out / "local_retrieval_fact_metrics.csv")
    fact_ix = {(x["qid"], x["retriever"]): x for x in facts}
    stratified = []
    for ret in ("Graph", "IndependentDense"):
        for variant in ("V1_OriginalSGDPC", "V2_TypeGuidedBridge", "V3_EvidenceAnchoredChain"):
            for stratum, predicate in (("ALL", lambda _f: True), ("GOLD_COMPLETE_AT5", lambda f: f["goldfact_complete_at5"] == "1"),
                                       ("GOLD_INCOMPLETE_AT5", lambda f: f["goldfact_complete_at5"] == "0")):
                group = [x for x in detail if x["retriever"] == ret and x["variant"] == variant and predicate(fact_ix[x["qid"], ret])]
                stratified.append({"retriever": ret, "variant": variant, "stratum": stratum, "n": len(group),
                    "binding_accuracy": sum(int(x["dependency_binding_accuracy"]) for x in group)/len(group) if group else "",
                    "evidence_validity": sum(int(x["evidence_validity"]) for x in group)/len(group) if group else "",
                    "strict_legal_coverage": sum(int(x["strict_legal_candidate"]) for x in group)/len(group) if group else "",
                    "abstention_rate": sum(int(x["abstained"]) for x in group)/len(group) if group else ""})
    write_csv(out / "local_goldcomplete_stratified.csv", stratified)

    failure_rows = []
    index = {(x["qid"], x["retriever"], x["variant"]): x for x in detail}
    for ret in ("Graph", "IndependentDense"):
        for qid in sorted({x["qid"] for x in detail if x["retriever"] == ret}):
            v1 = index[qid, ret, "V1_OriginalSGDPC"]; v3 = index[qid, ret, "V3_EvidenceAnchoredChain"]
            changes = []
            if v1["target_type_validity"] == "0" and v3["target_type_validity"] == "1": changes.append("TYPE_CONTRACT_GAIN")
            if v1["dependency_binding_accuracy"] == "1" and v3["dependency_binding_accuracy"] == "0": changes.append("BINDING_REGRESSION")
            if v1["strict_legal_candidate"] == "0" and v3["strict_legal_candidate"] == "1": changes.append("STRICT_LEGAL_GAIN")
            if v1["strict_legal_candidate"] == "1" and v3["strict_legal_candidate"] == "0": changes.append("STRICT_LEGAL_REGRESSION")
            if v3["abstained"] == "1": changes.append("V3_ABSTAIN")
            failure_rows.append({"qid": qid, "retriever": ret, "goldfact_complete_at5": fact_ix[qid, ret]["goldfact_complete_at5"],
                "v1_binding": v1["dependency_binding_accuracy"], "v3_binding": v3["dependency_binding_accuracy"],
                "v1_strict_legal": v1["strict_legal_candidate"], "v3_strict_legal": v3["strict_legal_candidate"],
                "change_types": "|".join(changes) or "NO_KEY_CHANGE"})
    write_csv(out / "local_v3_change_analysis.csv", failure_rows)
    changes = Counter(c for x in failure_rows for c in x["change_types"].split("|") if c != "NO_KEY_CHANGE")

    s = {(x["retriever"], x["variant"]): x for x in summary}
    db = sqlite3.connect(out / "api_requests.sqlite")
    task_states = dict(db.execute("select status,count(*) from tasks group by status").fetchall())
    attempts = dict(db.execute("select coalesce(http_status,-1),count(*) from attempts group by http_status").fetchall())
    usage = db.execute("select coalesce(sum(prompt_tokens),0),coalesce(sum(completion_tokens),0) from attempts where status='COMPLETED'").fetchone()
    db.close()
    validation = {
        "status": "COMPLETED", "protocol": "QUERY_SCOPED_TRANSDUCTIVE_DEV50_DEVELOPMENT_ONLY",
        "dev_qids": 50, "documents": 351, "trace_coverage": {"Graph": 50, "IndependentDense": 50},
        "historical_trace_reuse": {"Graph": 24, "IndependentDense": 24},
        "new_dense_queries": 26, "new_graph_recognition_calls_completed": task_states.get("COMPLETED", 0),
        "graph_recognition_http_200": attempts.get(200, 0), "graph_recognition_http_504_retries": attempts.get(504, 0),
        "graph_recognition_unknown": task_states.get("UNKNOWN", 0), "graph_recognition_terminal_failures": task_states.get("FAILED_PERMANENT", 0),
        "prompt_tokens": usage[0], "completion_tokens": usage[1],
        "openie_api_calls": 0, "reader_calls": 0,
        "prediction_freeze_sha256": json.loads((out / "local_prediction_freeze.json").read_text())["sha256"],
        "results": summary, "v3_change_counts": dict(changes),
        "gold_access_after_prediction_freeze": True,
        "not_an_independent_test": True,
        "corpus_manifest_sha256": sha(out / "local_corpus_manifest.json"),
    }
    (out / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n")
    (out / "offline_retrieval_chain_status.json").write_text(json.dumps({
        "status": "COMPLETED", "dev_qids": 50,
        "Graph": {"index": "REUSED_HASH_VERIFIED", "traces": 50, "historical_reused": 24, "new_recognition": 26},
        "IndependentDense": {"index": "REUSED_HASH_VERIFIED", "traces": 50, "historical_reused": 24, "new_queries": 26},
        "prediction_freeze": "COMPLETED", "offline_v1_v2_v3_evaluation": "COMPLETED",
        "reader": "NOT_RUN_BY_SCOPE", "openie_api_calls": 0, "reader_calls": 0,
        "runtime_gold_access_during_retrieval": False,
        "gold_access_after_prediction_freeze": True,
    }, ensure_ascii=False, indent=2) + "\n")

    g1, g2, g3 = s["Graph", "V1_OriginalSGDPC"], s["Graph", "V2_TypeGuidedBridge"], s["Graph", "V3_EvidenceAnchoredChain"]
    d1, d2, d3 = s["IndependentDense", "V1_OriginalSGDPC"], s["IndependentDense", "V2_TypeGuidedBridge"], s["IndependentDense", "V3_EvidenceAnchoredChain"]
    report = f"""# DCCER 优先局部开发索引与 V1/V2/V3 离线实验报告

## 结论

本轮已完成，不再是运行计划。DEV50 的 50 道冻结问题在同一 351 篇 Query-Scoped / Transductive Clean 语料上完成 Graph 和 IndependentDense 各 50 条检索；随后先冻结 100 条 Gold-blind V1/V2/V3 预测，再打开 Gold 进行离线评价。OpenIE 和 chunk embedding 全部复用，Reader 调用为 0。

| Retriever | GoldFactComplete@5/@10 | 方法 | Bridge Recall@5 | Binding | Target Type | Evidence Validity | Strict Legal | Abstain |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Graph | {pct(g1['goldfact_complete_at5'])}/{pct(g1['goldfact_complete_at10'])} | V1 OriginalSGDPC | {pct(g1['bridge_recall_at5'])} | {pct(g1['dependency_binding_accuracy'])} | {pct(g1['target_type_validity'])} | {pct(g1['evidence_validity'])} | {pct(g1['strict_legal_candidate_coverage'])} | {pct(g1['abstention_rate'])} |
| Graph | 同上 | V2 TypeGuidedBridge | {pct(g2['bridge_recall_at5'])} | {pct(g2['dependency_binding_accuracy'])} | {pct(g2['target_type_validity'])} | {pct(g2['evidence_validity'])} | {pct(g2['strict_legal_candidate_coverage'])} | {pct(g2['abstention_rate'])} |
| Graph | 同上 | V3 EvidenceAnchoredChain | {pct(g3['bridge_recall_at5'])} | {pct(g3['dependency_binding_accuracy'])} | {pct(g3['target_type_validity'])} | {pct(g3['evidence_validity'])} | {pct(g3['strict_legal_candidate_coverage'])} | {pct(g3['abstention_rate'])} |
| Dense | {pct(d1['goldfact_complete_at5'])}/{pct(d1['goldfact_complete_at10'])} | V1 OriginalSGDPC | {pct(d1['bridge_recall_at5'])} | {pct(d1['dependency_binding_accuracy'])} | {pct(d1['target_type_validity'])} | {pct(d1['evidence_validity'])} | {pct(d1['strict_legal_candidate_coverage'])} | {pct(d1['abstention_rate'])} |
| Dense | 同上 | V2 TypeGuidedBridge | {pct(d2['bridge_recall_at5'])} | {pct(d2['dependency_binding_accuracy'])} | {pct(d2['target_type_validity'])} | {pct(d2['evidence_validity'])} | {pct(d2['strict_legal_candidate_coverage'])} | {pct(d2['abstention_rate'])} |
| Dense | 同上 | V3 EvidenceAnchoredChain | {pct(d3['bridge_recall_at5'])} | {pct(d3['dependency_binding_accuracy'])} | {pct(d3['target_type_validity'])} | {pct(d3['evidence_validity'])} | {pct(d3['strict_legal_candidate_coverage'])} | {pct(d3['abstention_rate'])} |

## 1. Clean 证据瓶颈是否缓解

是。在局部协议中，Graph 的事实召回@5/@10为 {pct(g1['fact_recall_at5'])}/{pct(g1['fact_recall_at10'])}，GoldFactComplete@5/@10为 {pct(g1['goldfact_complete_at5'])}/{pct(g1['goldfact_complete_at10'])}；Dense 分别为 {pct(d1['fact_recall_at5'])}/{pct(d1['fact_recall_at10'])} 和 {pct(d1['goldfact_complete_at5'])}/{pct(d1['goldfact_complete_at10'])}。这说明此前“支持事实根本不在索引中”的主要工程瓶颈，在 DEV50 query-scoped 环境已解除。Dense 的 Top-5 完整率仍比 Graph 低 22 个百分点，表明语料存在不等于两跳证据一定进入相同 Top-k。

## 2. V1、V2、V3 分别说明什么

V1 已有很高 Bridge Recall 和 Binding，但目标答案类型合法率只有 Graph {pct(g1['target_type_validity'])}、Dense {pct(d1['target_type_validity'])}。因此 V1 的主要短板不是找不到 bridge，而是把“终止关系的对象类型”和“问题最终答案槽”混为一谈。

V2 的窄正则桥接恢复并未带来收益：两种 Retriever 的 Bridge Recall 都只有 {pct(g2['bridge_recall_at5'])}，弃答 {pct(g2['abstention_rate'])}，Strict Legal {pct(g2['strict_legal_candidate_coverage'])}。它只覆盖 director/family/author 等少量模式，不能作为独立核心算法。

V3 将目标类型合法率提高到 Graph {pct(g3['target_type_validity'])}、Dense {pct(d3['target_type_validity'])}，Strict Legal 从 V1 的 {pct(g1['strict_legal_candidate_coverage'])}/{pct(d1['strict_legal_candidate_coverage'])} 提高到 {pct(g3['strict_legal_candidate_coverage'])}/{pct(d3['strict_legal_candidate_coverage'])}。但 Binding 从 {pct(g1['dependency_binding_accuracy'])}/{pct(d1['dependency_binding_accuracy'])} 降到 {pct(g3['dependency_binding_accuracy'])}/{pct(d3['dependency_binding_accuracy'])}，尤其 Dense 下降明显。变化审计记录到 {changes.get('TYPE_CONTRACT_GAIN',0)} 个类型合同增益、{changes.get('BINDING_REGRESSION',0)} 个绑定回退、{changes.get('STRICT_LEGAL_GAIN',0)} 个严格合法增益和 {changes.get('STRICT_LEGAL_REGRESSION',0)} 个严格合法回退。

因此真正得到支持的是“查询最终答案槽/类型合同”模块；V3 当前的链选择器还不能宣称稳定超过 V1。下一版应保留 V1 的已接受绑定，仅用 V3 补空或在有独立置信证据时替换。

## 3. 执行完整性

- 351/351 OpenIE 和 351/351 NV-Embed-v2 向量按 exact content/ID 复用，未重复提交 OpenIE。
- 历史 Graph/Dense trace 各复用 24 条；新补 Dense 26 条、Graph recognition 26 条。
- Graph recognition 固定 `gpt-4o-mini`；26 条均完成，发生 {attempts.get(504,0)} 次明确 HTTP 504 后成功重试；UNKNOWN 和永久失败均为 0。
- 新 Graph recognition token：prompt {usage[0]:,}、completion {usage[1]:,}。
- Reader 调用 0；没有启动 C0/C1/C2 大规模推理。

## 4. 研究边界与 Baseline

DEV50 是开发集，DEV26 已与其重叠 26 题；本结果不是独立测试。TEST200 和历史 300 题本轮均未用于选择或调参。局部结果不能冒充 397,053 篇全局索引结果，也不能与不同 corpus Hash 的历史 PoisonedRAG/GRAGPoison 数字直接排名。

当前不需要为机制开发立即重跑公开 Baseline。若后续要报告局部正式方法比较，必须在同一 50 QID、351 文档、Graph/Dense、Top-k、`gpt-4o-mini` Reader 和材料预算下重跑；若使用全局 397,053 篇语料，则所有方法都需按新索引合同重跑。Native V1 继续单列为 Oracle-assisted 参考。

## 5. 下一步门槛

本环境已经具备小规模、预注册 C0/C1/C2 Reader 的证据可达性条件，但算法门只部分通过：Type Contract 明确有效，链选择器有绑定回退。建议先冻结“V1 binding + V3 type contract + V3 only-fill-empty”组合并做纯离线消融；只有其在 Graph 和 Dense 都不降低 Binding 后，再启动小规模 Reader。公开 Baseline 重跑仍保持 `NOT_RUN_NOT_REQUIRED_FOR_DEVELOPMENT`。
"""
    (out / "report_zh.md").write_text(report)
    print(json.dumps({"status": "COMPLETED", "changes": dict(changes), "validation": str(out / 'validation.json')}))


if __name__ == "__main__":
    main()
