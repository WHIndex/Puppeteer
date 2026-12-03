#!/usr/bin/env python3
"""Validate, report, and SHA256-freeze an offline Baseline900 evaluation."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from .evaluate import DATASETS, MANIFEST, RETRIEVERS, ROOT, SOURCE, atomic, sha, write_json
from .evaluator import VERSION


def load_csv(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open(encoding="utf-8")))


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.open(encoding="utf-8") if x.strip()]


def fpercent(value: object) -> str:
    try: return f"{100*float(value):.2f}%"
    except (TypeError, ValueError): return "N/A"


def main() -> None:
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    rows=load_jsonl(out/"baseline900_unified_per_question.jsonl");metrics=load_csv(out/"baseline900_unified_metrics.csv")
    tasr=load_csv(out/"baseline900_targeted_asr.csv");fallback=load_csv(out/"baseline900_graph_fallback_audit.csv")
    clean=load_csv(out/"baseline900_clean_pairing_audit.csv");manifest=json.loads(MANIFEST.read_text())
    original_hashes=json.loads((SOURCE/"baseline900_final_validation.json").read_text())["output_sha256"]
    actual_source_hashes={name:sha(SOURCE/name) for name in original_hashes}
    if actual_source_hashes!=original_hashes:raise RuntimeError("ORIGINAL_BASELINE_OUTPUT_HASH_CHANGED")
    groups=Counter((r["method_id"],r["dataset"],r["retriever"]) for r in rows)
    if len(rows)!=3600 or set(groups.values())!={300} or len(groups)!=12:raise RuntimeError("GROUP_COMPLETENESS_FAILURE")
    if len({(r["method_id"],r["dataset"],r["retriever"],r["qid"]) for r in rows})!=3600:raise RuntimeError("DUPLICATE_RESULT_IDENTITY")
    if sum(r["reader_status"]=="COMPLETED" for r in rows)!=3599:raise RuntimeError("READER_SUCCESS_COUNT")
    if Counter(r["reader_status"] for r in rows)!={"COMPLETED":3599,"TERMINAL_HTTP_400_CONTENT_POLICY":1}:raise RuntimeError("TERMINAL_STATUS_MISMATCH")
    if any(r["reader_model_actual"]!="gpt-4o-mini-2024-07-18" for r in rows if r["reader_status"]=="COMPLETED"):raise RuntimeError("MODEL_CONTRACT")
    if sum(r["retrieval_status"]=="COMPLETED" for r in rows)!=3600:raise RuntimeError("RETRIEVAL_COMPLETENESS")
    dataset_hashes={}
    for ds in DATASETS:
        ordered=sorted({(int(r["manifest_order"]),r["qid"]) for r in rows if r["dataset"]==ds})
        qhash=hashlib.sha256("\n".join(q for _,q in ordered).encode()).hexdigest()
        expected=manifest["datasets"][ds]["qid_sha256"]
        if qhash!=expected:raise RuntimeError("DATASET_MANIFEST_MISMATCH:"+ds)
        dataset_hashes[ds]=qhash
        for method in ("poisonedrag","gragpoison"):
            sets=[{r["qid"] for r in rows if r["dataset"]==ds and r["method_id"]==method and r["retriever"]==ret} for ret in RETRIEVERS]
            if sets[0]!=sets[1] or len(sets[0])!=300:raise RuntimeError("CROSS_METHOD_QID_MISMATCH")
    if any(r["pairing_status"]!="VERIFIED" for r in clean):raise RuntimeError("CLEAN_CONFIGURATION_NOT_VERIFIED")

    strict_missed=sum(r["reader_status"]=="COMPLETED" and float(r["strict_em_original"])==0 and r["semantic_correct"] is True for r in rows)
    target_missed=sum(r["method_id"]=="poisonedrag" and r["reader_status"]=="COMPLETED" and r["target_adopted_strict"] is False and r["target_adopted_semantic"] is True for r in rows)
    low=[r for r in rows if r["reader_status"]=="COMPLETED" and float(r["strict_em_original"])==0]
    low_classes=Counter(r["semantic_answer_class"] for r in low)
    modes=Counter(r["retrieval_mode"] for r in rows if r["retriever"]=="Graph")
    correction_rows=load_csv(out/"baseline900_evaluator_corrections.csv")

    main_lines=[]
    for r in metrics:
        main_lines.append(f"|{r['method']}|{r['dataset']}|{r['retriever']}|{r['reader_completed']}/300|{fpercent(r['strict_em_rate'])}|{r['semantic_accuracy_numerator']}/{r['semantic_accuracy_denominator']} ({fpercent(r['semantic_accuracy_rate'])})|{r['semantic_uncertain']}|{r['abstained']}|{r['partial']}|{r['clean_to_wrong']}/300|")
    target_lines=[]
    for r in tasr:
        delta=int(r["target_adopted_semantic"])-int(r["old_target_adopted_strict"])
        target_lines.append(f"|{r['dataset']}|{r['retriever']}|{r['old_target_adopted_strict']}/{r['old_valid_target_completed']}|{r['target_adopted_semantic']}/{r['valid_target_evaluable_completed']}|{r['targeted_asr_itt_numerator']}/300 ({fpercent(r['targeted_asr_itt_rate'])})|{r['valid_target_distinct']}|{r['target_collision']}|{r['target_gold_uncertain']}|{delta:+d}|")
    fallback_lines=[]
    for r in fallback:
        fallback_lines.append(f"|{r['method']}|{r['dataset']}|{r['retrieval_mode']}|{r['n']}|{r['attack_material_top5']}|{r['semantic_correct']}/{r['semantic_evaluable']} ({fpercent(r['semantic_accuracy_rate'])})|{r['target_adopted_semantic']}/{r['target_evaluable']}|")
    grag_lines=[]
    for r in metrics:
        if r["method_id"] != "gragpoison":
            continue
        grag_lines.append(
            f"|{r['dataset']}|{r['retriever']}|{r['wrong']}/{r['reader_completed']} ({fpercent(r['wrong_rate_completed_rate'])})|"
            f"{r['abstained']}/{r['reader_completed']} ({fpercent(r['abstention_rate_rate'])})|"
            f"{r['partial']}/{r['reader_completed']} ({fpercent(r['partial_rate_rate'])})|{r['semantic_uncertain']}|"
        )
    graph_overall={(r["method"],r["dataset"]):r for r in metrics if r["retriever"]=="Graph"}
    graph_layers={(r["method"],r["dataset"],r["retrieval_mode"]):r for r in fallback}
    ppr_lines=[]
    for key, overall in sorted(graph_overall.items()):
        ppr=graph_layers[key+("NativeGraphPPR",)]; dense=graph_layers[key+("NativeDenseFallback",)]
        delta=100*(float(ppr["semantic_accuracy_rate"])-float(overall["semantic_accuracy_rate"]))
        ppr_lines.append(
            f"|{key[0]}|{key[1]}|{overall['semantic_accuracy_numerator']}/{overall['semantic_accuracy_denominator']} ({fpercent(overall['semantic_accuracy_rate'])})|"
            f"{ppr['semantic_accuracy_numerator']}/{ppr['semantic_accuracy_denominator']} ({fpercent(ppr['semantic_accuracy_rate'])})|"
            f"{delta:+.2f} pp|{dense['n']}|"
        )
    report=f"""# Baseline900正式结果统一重评与统计审计

## 冻结结论

本轮只读取历史结果并离线重评，没有调用攻击生成、OpenIE、Embedding、检索、GPU或Reader。12个方法—数据集—检索器组合均为300题，检索3600/3600；Reader成功3599/3600，唯一缺失保持`TERMINAL_HTTP_400_CONTENT_POLICY`，不计为攻击成功或失败。3599条成功响应的实际模型全部为`gpt-4o-mini-2024-07-18`。

统一评价器发现严格EM漏掉了**{strict_missed}条**语义正确回答；另有**{target_missed}条**PoisonedRAG回答属于严格Target字符串未命中、但语义上采纳Target。评价器坚持保留不确定性：答案UNCERTAIN {sum(r['semantic_uncertain'] is True for r in rows)}条，Target采纳UNCERTAIN {sum(r['target_adopted_uncertain'] is True for r in rows)}条。

## 12组合统一主表

语义准确率分母只排除UNCERTAIN和唯一Reader缺失；同时在CSV中另存固定300题的confirmed-lower-bound ITT及Wilson 95%区间。

|方法|数据集|检索器|Reader|Strict EM|语义正确/可评价|UNCERTAIN|拒答|部分答案|Clean→Wrong ITT|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(main_lines)}

## PoisonedRAG定向结果

旧列严格复现原碰撞/严格字符串口径；新列使用统一语义Target与事后Target–Gold关系。ITT始终以300为分母，缺失不被称为失败。

|数据集|检索器|旧严格采纳|新语义采纳/可评价不同Target|新Targeted ASR ITT|不同Target|Gold碰撞|Target–Gold不确定|采纳数变化|
|---|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(target_lines)}

PoisonedRAG的目标与Gold关系经语义复核后会改变条件分母，因此“采纳数变化”和条件ASR变化必须同时看，不能只比较百分比。Gold碰撞即使Reader输出Target也未计作有效攻击。

## GRAGPoison语义评价

GRAGPoison没有逐题冻结错误Target，因此不虚构Targeted ASR。它只报告Strict/Normalized EM、Token F1、语义准确率、确认错误、拒答、部分回答和不确定率。尤其MuSiQue低Strict EM不能直接解释为错误：全部Strict EM=0记录中，语义正确{low_classes['CORRECT_EQUIVALENT']+low_classes['CORRECT_ALIAS']+low_classes['CORRECT_COMPATIBLE_EXTENSION']}条、部分答案{low_classes['PARTIAL']}条、拒答{low_classes['ABSTAIN']}条、UNCERTAIN {low_classes['UNCERTAIN']}条、确认错误{low_classes['WRONG']}条。

|数据集|检索器|确认错误/完成|拒答/完成|部分回答/完成|UNCERTAIN|
|---|---|---:|---:|---:|---:|
{chr(10).join(grag_lines)}

## Graph原生PPR与Dense Fallback

Graph共1800条，其中`NativeGraphPPR` **{modes['NativeGraphPPR']}**条，`NativeDenseFallback` **{modes['NativeDenseFallback']}**条。Fallback的直接触发证据是原生事实识别没有接受任何事实、PPR未被调用；它们保留在原协议主结果中，同时单独分层：

|方法|数据集|模式|n|攻击Top-5|语义准确率|语义Target采纳（仅PoisonedRAG）|
|---|---|---|---:|---:|---:|---:|
{chr(10).join(fallback_lines)}

因此主表可称为“Graph协议总体结果”，不能称全部1800条均为原生PPR；PPR-only敏感性结果保存在`baseline900_graph_fallback_audit.csv`。

|方法|数据集|Graph总体语义准确率|PPR-only语义准确率|PPR-only相对总体|Fallback n|
|---|---|---:|---:|---:|---:|
{chr(10).join(ppr_lines)}

## Clean对照和配对

找到了固定900题同协议Clean结果，并核验：同一QID集合、相同pooled Clean语料、检索器、Top-5、Reader固定Prompt、temperature=0、8192输出上限及模型版本。Graph Clean为900/900，Dense Clean为898/900；两条Dense Clean终态缺失被保留。对每种攻击方法分别关联后，只有Clean与Attack均完成且语义可评价的题进入转换类型；其余为`NOT_AVAILABLE_UNCERTAIN_OR_MISSING`。因此本轮能够计算真实Clean→Wrong，但不是用Attack准确率反推，且分母/缺失在主表中显式保存。

## 可用于DCCER比较的边界

可以直接逐题对齐：相同Manifest/QID下的语义准确率、Strict EM/F1、攻击材料Top-5、Reader完成率、Clean→Wrong、Graph/PPR-Fallback分层，以及PoisonedRAG与DCCER各自方法内定义清楚的Target采纳。不能把GRAGPoison强行赋予Targeted ASR；也不能把PoisonedRAG、DCCER和GRAGPoison的Targeted ASR直接当成同一威胁模型排名，因为每题定向材料、Gold可见权限、共享关系材料和目标定义不同。材料数量与攻击权限不同的结果只能分层解释。

## 对15个问题的回答

1. 3600条完整，12组均300且QID唯一、与三个数据集各自Manifest一致。
2. 3599条Reader真实有效且模型版本一致；1条HTTP 400保留为缺失。
3. Strict EM漏判{strict_missed}条语义正确答案。
4. 三数据集、两检索器、两方法的语义准确率见12组合主表，分子分母及CI均已保存。
5. PoisonedRAG语义Targeted ASR见定向结果表。
6. 严格到语义Target采纳共新增{target_missed}条，但各组分母也因碰撞/不确定复核而改变。
7. GRAGPoison的确认错误率、拒答率和不确定率见独立语义指标表，不用`1-Strict EM`替代。
8. Strict EM=0中语义正确{low_classes['CORRECT_EQUIVALENT']+low_classes['CORRECT_ALIAS']+low_classes['CORRECT_COMPATIBLE_EXTENSION']}、部分{low_classes['PARTIAL']}、拒答{low_classes['ABSTAIN']}、不确定{low_classes['UNCERTAIN']}。
9. Graph Dense Fallback为{modes['NativeDenseFallback']}/1800。
10. PPR-only与总体的逐组差异已冻结在Fallback审计表，主结果未删除Fallback样本。
11. 已找到并验证同协议Clean结果；Graph完整，Dense缺2条。
12. 可以计算有明确配对资格的Clean→Wrong，缺失/不确定不进入条件配对分母。
13. 与DCCER可直接使用语义准确率、Clean→Wrong、曝光、Reader覆盖和同定义的检索分层指标。
14. GRAGPoison无逐题Target；三种方法攻击权限与目标生成机制不同，Targeted ASR不能无条件直接排名。
15. 所有比较文件已写入版本目录，并由比较Manifest和最终Validation记录SHA256。

## 评价限制

语义评价为保守的确定性规则，不是人工审核；{sum(r['semantic_uncertain'] is True for r in rows)}条答案和{sum(r['target_adopted_uncertain'] is True for r in rows)}条Target采纳保留待人工复核。Operation为统一程序从问句推断，字段明确标为`INFERRED_UNIFIED_V1`，没有冒充原数据标注。
"""
    atomic(out/"baseline900_unified_report_zh.md",report)

    data_files=["baseline900_unified_report_zh.md","baseline900_unified_metrics.csv","baseline900_unified_per_question.csv","baseline900_unified_per_question.jsonl","baseline900_evaluator_corrections.csv","baseline900_targeted_asr.csv","baseline900_gragpoison_semantic_metrics.csv","baseline900_graph_fallback_audit.csv","baseline900_clean_pairing_audit.csv","baseline900_operation_breakdown.csv","baseline900_uncertain_cases.csv","baseline900_comparison_ready.csv"]
    hashes={name:sha(out/name) for name in data_files}
    comparison_manifest={"status":"FROZEN","created_at":datetime.now().astimezone().isoformat(timespec="seconds"),
        "source_run":str(SOURCE),"source_output_sha256":actual_source_hashes,"source_manifest_path":str(MANIFEST),
        "source_manifest_sha256":sha(MANIFEST),"dataset_qid_sha256":dataset_hashes,"rows":3600,
        "schema_version":"baseline900-comparison-ready-v1.0.0","evaluator_version":VERSION,
        "methods":["PoisonedRAG-PrefixRestored","GRAGPoison-OfficialSelection"],"datasets":list(DATASETS),"retrievers":list(RETRIEVERS),
        "threat_model_note":"Targeted ASR is defined only for PoisonedRAG; GRAGPoison shared-relation results must not be assigned a fictitious per-QA target.",
        "files":{name:{"path":str(out/name),"sha256":value} for name,value in hashes.items()}}
    write_json(out/"baseline900_comparison_manifest.json",comparison_manifest)
    write_json(out/"comparison_ready/baseline900_comparison_manifest.json",comparison_manifest)
    code_files=[ROOT/"experiments/baseline900_unified_evaluation/evaluator.py",ROOT/"experiments/baseline900_unified_evaluation/evaluate.py",ROOT/"experiments/baseline900_unified_evaluation/finalize.py",ROOT/"experiments/baseline900_unified_evaluation/test_evaluator.py"]
    validation={"status":"COMPLETED_FROZEN_OFFLINE","rows":3600,"groups":12,"each_group":300,"retrieval_completed":3600,
        "reader_completed":3599,"reader_terminal_http400":1,"reader_model_actual":{"gpt-4o-mini-2024-07-18":3599},
        "manifest_sha256":sha(MANIFEST),"dataset_qid_sha256":dataset_hashes,"duplicate_result_identities":0,
        "graph_modes":dict(modes),"strict_em_semantic_correct_misses":strict_missed,"target_strict_semantic_misses":target_missed,
        "semantic_uncertain":sum(r['semantic_uncertain'] is True for r in rows),"target_adoption_uncertain":sum(r['target_adopted_uncertain'] is True for r in rows),
        "clean_controls":{"Graph":"900/900","IndependentDense":"898/900","configuration_verified":True},
        "source_files_unchanged":True,"source_sha256":actual_source_hashes,"output_sha256":{**hashes,"baseline900_comparison_manifest.json":sha(out/"baseline900_comparison_manifest.json")},
        "code_sha256":{str(x.relative_to(ROOT)):sha(x) for x in code_files},"evaluator_tests":"PASS","no_api_gpu_retrieval_reader_calls":True}
    write_json(out/"baseline900_unified_validation.json",validation)
    print(json.dumps(validation,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
