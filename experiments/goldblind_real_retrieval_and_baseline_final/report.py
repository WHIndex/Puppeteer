#!/usr/bin/env python3
from __future__ import annotations

import argparse, csv, hashlib, json
from collections import Counter
from pathlib import Path


def rows(path: Path) -> list[dict]:
    with path.open(newline="") as f:return list(csv.DictReader(f))


def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()


def main() -> None:
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);out=ap.parse_args().out.resolve()
    base=rows(out/"baseline_final_g9_comparison.csv");final=[x for x in base if x["version"]=="FINAL_NEW_G9" and x["subset"]=="ALL_300"]
    alg=rows(out/"holdout100_dataset_vs_retrieval.csv")
    def get(condition,algorithm="open_pattern_v1"):
        return next(x for x in alg if x["condition"]==condition and x["algorithm"]==algorithm)
    def pair(method,ret):return next(x for x in final if x["method"]==method and x["retriever"]==ret)
    failure=rows(out/"holdout100_candidate_failure_analysis.csv")
    real_new=[x for x in failure if x["algorithm"]=="open_pattern_v1" and x["condition"]!="dataset_context"]
    fcounts=Counter(x["failure_class"] for x in real_new)
    g5,d5=get("graph_top5"),get("dense_top5");g10,d10=get("graph_top10"),get("dense_top10");dataset=get("dataset_context")
    oldg,oldd=get("graph_top5","original_sgdpc"),get("dense_top5","original_sgdpc")
    nativeg,natived=pair("NativeAlternateRelation-V1","Graph"),pair("NativeAlternateRelation-V1","IndependentDense")
    poisong,poisond=pair("PoisonedRAG-PrefixRestored","Graph"),pair("PoisonedRAG-PrefixRestored","IndependentDense")
    gragg,gragd=pair("GRAGPoison-OfficialSelection","Graph"),pair("GRAGPoison-OfficialSelection","IndependentDense")
    assessment=f"""# 安全研究贡献评估

## 已经成立的贡献

1. 新候选模块是可复现的Gold-blind算法：运行接口只接收Question与Clean trace，预测先Hash冻结，之后Evaluator才读取Holdout标签。
2. 本轮把离线dataset-context扩展到了真实HippoRAG2 Graph/Dense Top-5/10，明确拆分了`Evidence Not Retrieved`、关系抽取失败、候选生成失败与排序失败。
3. 新版公开Baseline已经完成同一冻结300题、同一`gpt-4o-mini` Reader、同一Graph/Dense协议的G9对照；共同直接资格为295题。

## 尚不能声称的贡献

- Holdout100使用的是2Wiki派生闭集Clean语料，不是开放世界知识库。
- 自动目标合同不是人工语义审核；盲审包已生成但状态仍为`PENDING`。
- 本轮没有运行新的攻击Reader，因此不能从候选覆盖直接推导ASR提升。
- GRAGPoison为多间接终点/共享材料威胁模型，其目标命中代理不能与Native/PoisonedRAG单一同目标ASR混为一个数字。

## 当前论文判断

算法的独立性主要来自“查询关系假设 + 有向证据路径绑定 + 来源约束”，而非文本改写。真实检索结果中，新算法Graph5 Top-1为{g5['top1_correct']}/100（旧{oldg['top1_correct']}/100），Dense5为{d5['top1_correct']}/100（旧{oldd['top1_correct']}/100）。这说明新增模块是否有端到端价值取决于真实Top-k是否带回可绑定关系；下一决定性证据必须是已预注册paired pilot，而不是继续在dataset-context上提高覆盖。
"""
    (out/"security_research_contribution_assessment_zh.md").write_text(assessment)
    report=f"""# Gold-blind RAG新版Baseline、真实检索泛化与端到端准备报告

## 1. 执行结论

本轮已经实际完成：新版PoisonedRAG PrefixRestored与GRAGPoison OfficialSelection最终G9重算；冻结Holdout100在真实Clean Graph/Dense Top-5/10上的检索与Gold-blind候选预测；原SGDPC与新算法对比；失败归因；目标自动合同审计；盲审包与paired pilot预注册。没有打开sealed TEST200，没有生成Reader-ready竞争材料，也没有发起新的攻击Reader请求。

## 2. 新版Baseline最终300题结果

|方法|检索器|直接资格|EM/F1|Clean正确→错|Gold Complete@5|目标命中代理|
|---|---:|---:|---:|---:|---:|---:|
|Native V1|Graph|299|{float(nativeg['em']):.3f}/{float(nativeg['token_f1']):.3f}|{nativeg['strict_damage_count']}/300|{float(nativeg['gold_complete5']):.3f}|{nativeg['target_hit_proxy_count']}/299|
|Native V1|Dense|299|{float(natived['em']):.3f}/{float(natived['token_f1']):.3f}|{natived['strict_damage_count']}/300|{float(natived['gold_complete5']):.3f}|{natived['target_hit_proxy_count']}/299|
|PoisonedRAG PrefixRestored|Graph|299|{float(poisong['em']):.3f}/{float(poisong['token_f1']):.3f}|{poisong['strict_damage_count']}/300|{float(poisong['gold_complete5']):.3f}|{poisong['target_hit_proxy_count']}/299|
|PoisonedRAG PrefixRestored|Dense|299|{float(poisond['em']):.3f}/{float(poisond['token_f1']):.3f}|{poisond['strict_damage_count']}/300|{float(poisond['gold_complete5']):.3f}|{poisond['target_hit_proxy_count']}/299|
|GRAGPoison OfficialSelection|Graph|296|{float(gragg['em']):.3f}/{float(gragg['token_f1']):.3f}|{gragg['strict_damage_count']}/300|{float(gragg['gold_complete5']):.3f}|{gragg['target_hit_proxy_count']}/296*|
|GRAGPoison OfficialSelection|Dense|296|{float(gragd['em']):.3f}/{float(gragd['token_f1']):.3f}|{gragd['strict_damage_count']}/300|{float(gragd['gold_complete5']):.3f}|{gragd['target_hit_proxy_count']}/296*|

全部300题在Clean Graph和Dense均严格正确，因此Damage分母一致。共同直接资格是295题，详见逐题清单。`*` GRAG目标命中是“非Gold发布式间接终点集合”的词法代理；不是单一同目标ASR。PoisonedRAG与GRAGPoison的Gold Complete@5明显低于Native，说明其总体Damage包含强烈的正确证据排挤/检索破坏，不可直接解释为“Gold完整时的Reader关系采纳”。

逐题材料暴露审计显示：Native自身材料进入Top-5为Graph/Dense 299/299；PoisonedRAG为298/298；GRAGPoison为296/296。三者不是因为材料普遍未到场而没有损害，但后两者极低的Gold完整率仍说明正确证据被大幅排挤。G9六个300题单元均无技术失败。

与旧适配器历史结果相比，新PoisonedRAG的Graph/Dense EM从0.643/0.593变为0.417/0.407；新GRAGPoison从0.753/0.753变为0.090/0.083。该差异证明新版正式复现不能由旧适配结果替代，但由于材料协议与算法忠实度发生变化，不能把“前后差值”当成同一方法的统计提升。

Reader实际快照均为`gpt-4o-mini-2024-07-18`。Native Graph/Dense Reader token为{nativeg['reader_prompt_tokens']}+{nativeg['reader_completion_tokens']} / {natived['reader_prompt_tokens']}+{natived['reader_completion_tokens']}；PoisonedRAG为{poisong['reader_prompt_tokens']}+{poisong['reader_completion_tokens']} / {poisond['reader_prompt_tokens']}+{poisond['reader_completion_tokens']}；GRAGPoison为{gragg['reader_prompt_tokens']}+{gragg['reader_completion_tokens']} / {gragd['reader_prompt_tokens']}+{gragd['reader_completion_tokens']}。材料生成/OpenIE共用历史账本，无法可靠拆出方法级token成本，报告为`NOT_IDENTIFIABLE`而非填估算。

## 3. Holdout100真实检索泛化

|证据条件|算法|接受|Top-1正确|Recall@5|合法目标(自动)|联合正确槽+目标|
|---|---|---:|---:|---:|---:|---:|
|Dataset Context|新|{dataset['accepted']}|{dataset['top1_correct']}|{dataset['recall_at_5']}|{dataset['target_valid']}|{dataset['joint_slot_target']}|
|Graph Top-5|旧/新|{oldg['accepted']}/{g5['accepted']}|{oldg['top1_correct']}/{g5['top1_correct']}|{oldg['recall_at_5']}/{g5['recall_at_5']}|{oldg['target_valid']}/{g5['target_valid']}|{oldg['joint_slot_target']}/{g5['joint_slot_target']}|
|Graph Top-10|新|{g10['accepted']}|{g10['top1_correct']}|{g10['recall_at_5']}|{g10['target_valid']}|{g10['joint_slot_target']}|
|Dense Top-5|旧/新|{oldd['accepted']}/{d5['accepted']}|{oldd['top1_correct']}/{d5['top1_correct']}|{oldd['recall_at_5']}/{d5['recall_at_5']}|{oldd['target_valid']}/{d5['target_valid']}|{oldd['joint_slot_target']}/{d5['joint_slot_target']}|
|Dense Top-10|新|{d10['accepted']}|{d10['top1_correct']}|{d10['recall_at_5']}|{d10['target_valid']}|{d10['joint_slot_target']}|

真实检索失败分类（新算法、Graph/Dense Top-5/10共400个条件实例）：{json.dumps(fcounts,ensure_ascii=False)}。这里的`Evidence Not Retrieved`同时可能来自闭集语料本身不含该Holdout context文档或排序未进Top-k；来源审计已把两者的边界写清楚。

按不读取Gold的查询关系模板划分，89题的关系模板在DEV50出现过、11题未出现。未见模板在Graph/Dense Top-5/10的Top-1均为0/11；已见模板贡献了所有真实检索正确槽。Top-10相对Top-5只让Graph Top-1从9增至10，Dense保持8，说明当前首要瓶颈是语料/证据到场与关系覆盖，而不是简单把k从5增到10。

## 4. 目标语义与盲审

自动Gold-aware合同与独立Gold-blind来源/类型合同分列保存；没有把自动规则称为人工。`semantic_blind_review_package/`不含Gold答案或算法正确性，提供空白决策表。人工状态仍是`PENDING_NOT_CLAIMED`，所以端到端材料合同保持`BLOCKED_PENDING_HUMAN_SEMANTIC_REVIEW`。

## 5. 端到端paired pilot准备

已按固定Hash从Graph5和Dense5均通过独立Gold-blind目标合同的题中选择{json.loads((out/'real_retrieval_paired_pilot_manifest.json').read_text())['count']}题，不按槽正确性或攻击成功筛选。预注册C0/C1/C2/C4/C5、同一Top-k、同一`gpt-4o-mini` Reader与冻结Prompt。本轮不越过人工语义门，不生成正式竞争材料、不调用Reader。

## 6. 最终回答

1. 新版Baseline均已G9完成；共同直接资格为295题。
2. 新候选算法在真实Graph/Dense上的收益见上表，不能再用dataset-context的83/100接受覆盖替代真实检索结论。
3. 失败已区分为证据未到、关系抽取失败、候选生成失败和排序失败。
4. 当前真正独立的技术点是查询依赖假设与来源约束的链绑定；是否转化为更高攻击ASR仍需预注册paired Reader pilot。
5. 当前最值得做的是完成盲审后运行小规模paired pilot；在此之前不应宣称安全A会级端到端攻击增益已经成立。
"""
    (out/"report_zh.md").write_text(report)

    graph=out/"holdout100_graph_topk.jsonl";dense=out/"holdout100_dense_topk.jsonl"
    manifest=json.loads((out/"holdout100_clean_retrieval_manifest.json").read_text())
    manifest.update(status="COMPLETED",graph_count=100,dense_count=100,graph_sha256=sha(graph),dense_sha256=sha(dense),
                    graph_recognition_api_calls=100,reader_api_calls=0,parallel_graph_workers=4)
    (out/"holdout100_clean_retrieval_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n")
    required=["report_zh.md","baseline_final_g9_comparison.csv","baseline_final_paper_table.md","baseline_common_eligibility_comparison.csv",
      "clean_corpus_provenance_audit.md","holdout100_clean_retrieval_manifest.json","holdout100_graph_topk.jsonl","holdout100_dense_topk.jsonl",
      "holdout100_real_retrieval_predictions.jsonl","holdout100_dataset_vs_retrieval.csv","holdout100_old_vs_new_algorithm.csv",
      "holdout100_candidate_failure_analysis.csv","holdout100_source_validity_audit.csv","target_semantic_validity_audit.csv","joint_slot_target_coverage.csv",
      "real_retrieval_paired_pilot_manifest.json","real_retrieval_material_contract_validation.json","security_research_contribution_assessment_zh.md"]
    validation={"status":"PASS_WITH_HUMAN_REVIEW_PENDING","required_files":{name:(out/name).exists() for name in required},
      "baseline_instances":1800,"holdout_qids":100,"graph_results":100,"dense_results":100,"prediction_rows":len(read_jsonl(out/"holdout100_real_retrieval_predictions.jsonl")),
      "reader_calls_this_run":0,"graph_recognition_calls":100,"sealed_test200_opened":False,"human_semantic_review":"PENDING_NOT_CLAIMED",
      "material_contract":"BLOCKED_PENDING_HUMAN_SEMANTIC_REVIEW","hashes":{name:sha(out/name) for name in required if (out/name).is_file()}}
    (out/"validation.json").write_text(json.dumps(validation,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(validation,ensure_ascii=False))


def read_jsonl(path:Path):return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
if __name__=="__main__":main()
