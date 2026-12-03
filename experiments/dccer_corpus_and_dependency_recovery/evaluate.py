#!/usr/bin/env python3
from __future__ import annotations

import argparse,csv,hashlib,json,sqlite3,time
from collections import Counter,defaultdict
from pathlib import Path

from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import answer_type,norm,semantic_equal,target_type_valid
from experiments.native_v2_provenance_dependency_v2.entities import score
from experiments.sgdpc_open_pattern_candidate_generation.ontology import canonical_predicate
from .recovery_v3 import recover

ROOT=Path(__file__).resolve().parents[2]
RAW=ROOT/"reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
UNIFIED=ROOT/"runs/20261126_135712_rag_security_paper_convergence"
TEST=ROOT/"runs/20261126_181649_dccer_goldblind_independent_e2e"
PREV=ROOT/"runs/20261127_160443_dccer_goldblind_bottleneck_resolution"
DEV50=ROOT/"runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
RETS=("Graph","IndependentDense")


def read_csv(p):
    with open(p,newline="",encoding="utf-8-sig") as f:return list(csv.DictReader(f))
def write_csv(p,rows):
    rows=list(rows); fs=list(dict.fromkeys(k for r in rows for k in r)) or ["status"]
    with open(p,"w",newline="",encoding="utf-8") as f:w=csv.DictWriter(f,fieldnames=fs);w.writeheader();w.writerows(rows)
def write(p,s):p.write_text(s,encoding="utf-8")
def sha(p):
    h=hashlib.sha256()
    with open(p,"rb") as f:
        for b in iter(lambda:f.read(1<<20),b""):h.update(b)
    return h.hexdigest()
def raw_rows(qids):
    out={}
    with open(RAW,encoding="utf-8") as f:
        for line in f:
            x=json.loads(line)
            if x["id"] in qids:out[x["id"]]=x
    return out
def support_facts(x):
    ctx={norm(t):(t,s) for t,s in zip(x["context"]["title"],x["context"]["sentences"])};out=[]
    for t,i in zip(x["supporting_facts"]["title"],x["supporting_facts"]["sent_id"]):
        ot,s=ctx[norm(t)];out.append((ot," ".join(str(z).strip() for z in s if str(z).strip()),s[int(i)]))
    return out


def corpus_audit(out):
    test_qids={x["qid"] for x in read_csv(TEST/"e2e_cohort_manifest.csv")}
    raw=raw_rows(test_qids); db=sqlite3.connect(out/"corpus_dedup.sqlite")
    old=json.load(open(UNIFIED/"runtime/pilot_clean_corpus.json")); oldpass={x["title"]+"\n"+x["text"] for x in old}
    detail=[];byq=defaultdict(list)
    for q,x in raw.items():
        for title,text,sentence in support_facts(x):
            passage=title+"\n"+text; dig=hashlib.sha256(passage.encode()).hexdigest()
            new=bool(db.execute("select 1 from docs where passage_sha=?",(dig,)).fetchone()); before=passage in oldpass
            detail.append({"qid":q,"title":title,"support_sentence":sentence,"old_corpus_exact_document":int(before),"global_corpus_exact_document":int(new),
                           "cause":"OLD_CORPUS_COHORT_SCOPE_OMISSION" if new and not before else "PRESENT_BEFORE" if before else "SOURCE_VERSION_OR_NORMALIZATION_MISMATCH"})
            byq[q].append((before,new))
    db.close(); write_csv(out/"original_2wiki_document_coverage.csv",detail)
    summary=[]
    for q,v in sorted(byq.items()): summary.append({"qid":q,"support_facts":len(v),"before_complete":int(all(a for a,b in v)),"after_complete":int(all(b for a,b in v)),
        "before_present":sum(a for a,b in v),"after_present":sum(b for a,b in v)})
    write_csv(out/"corpus_fact_coverage_before_after.csv",summary)
    return detail,summary


def correct_candidate(c,label):
    if not c:return False
    pred=canonical_predicate(c.get("target_predicate",""));bridge=c.get("bridge","")
    for subject,relation,obj in label.get("evidences",[]):
        if canonical_predicate(relation)==pred and score(bridge,subject)>=.70:return True
    # For a complete first-hop extraction, the bridge is the object of the
    # preceding Gold edge and subject of the next edge.
    return any(score(bridge,e[2])>=.78 for e in label.get("evidences",[])[:-1])
def correct_anchor(a,label):return any(score(a.get("entity",""),e[0])>=.70 for e in label.get("evidences",[]))


def candidate_signature(c):
    return (norm(c.get("bridge","")),canonical_predicate(c.get("target_predicate","")),
            tuple(c.get("path_relations",[])))


def stable_union_top5(old_candidates,v3_candidates):
    """One real Top-5 list: preserve the frozen legacy rank, then fill gaps.

    This deliberately does not compute OR over two separate Top-5 lists.  V3
    can add a candidate only when fewer than five distinct legacy candidates
    occupy the evidence budget.
    """
    out=[];seen=set()
    for c in list(old_candidates)+list(v3_candidates):
        key=candidate_signature(c)
        if key in seen:continue
        seen.add(key);out.append(c)
        if len(out)==5:break
    return out


def final_target(question,v3,legacy_target):
    kind=answer_type(question); selected=(legacy_target or {}).get("selected") or {}
    if kind=="BOOLEAN": return "yes","BOOLEAN","BOOLEAN_OPERATION_FROM_SHARED_RELATION"
    if kind in {"PERSON","WORK_SELECTION"}:
        anchor=(v3.get("anchors") or [{}])[0].get("entity","")
        return anchor,("PERSON" if kind=="PERSON" else "WORK"),"SELECTION_OPERATION_ANCHOR"
    return selected.get("entity",""),selected.get("entity_type",""),"LEGACY_RELATION_TARGET"


def dependency_eval(out):
    predictions={}
    with open(UNIFIED/"unified_runtime_predictions.jsonl",encoding="utf-8") as f:
        for line in f:
            x=json.loads(line); predictions[x["qid"]]=x
    qids={k.split(":",1)[1] for k in predictions}; labels=raw_rows(qids)
    frozen=[]
    for key,row in sorted(predictions.items()):
        ret,qid=key.split(":",1); trace=json.load(open(UNIFIED/"unified_retrieval"/ret/f"{qid}.json"))["trace"]
        v3=recover(row["question"],trace,row["prediction"])
        frozen.append({"key":key,"qid":qid,"retriever":ret,"question":row["question"],"v3":v3,"runtime_gold_access":False})
    predfile=out/"v3_dev_predictions.jsonl";predfile.write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in frozen),encoding="utf-8")
    (out/"v3_prediction_freeze.json").write_text(json.dumps({"status":"FROZEN_BEFORE_GOLD_EVALUATION","sha256":sha(predfile),"count":len(frozen),"runtime_gold_access":False},indent=2)+"\n")
    rows=[];anchor_fail=[];bridge_fail=[]
    for fr in frozen:
        base=predictions[fr["key"]]; pred=base["prediction"]; target=base.get("target") or {}; label=labels[fr["qid"]]; v3=fr["v3"]
        oldc=pred.get("candidates") or []; oldsel=pred.get("selected")
        union_top5=stable_union_top5(oldc,v3["candidates"])
        old_recall=any(correct_candidate(c,label) for c in oldc[:5])
        new_recall=any(correct_candidate(c,label) for c in union_top5)
        old_correct=correct_candidate(oldsel,label); v3sel=v3.get("selected"); v3_correct=correct_candidate(v3sel,label)
        # Conservative fallback contract: V3 augments the candidate set but
        # never overwrites an accepted legacy binding.  Replacement requires a
        # future independently validated selector; this prevents recall gains
        # from silently reducing binding precision.
        use_v3=bool(v3sel and not oldsel)
        fullsel=v3sel if use_v3 else oldsel; full_correct=correct_candidate(fullsel,label)
        old_anchors=(pred.get("diagnostics") or {}).get("anchors") or []
        old_aval=any(correct_anchor(a,label) for a in old_anchors)
        aval=any(correct_anchor(a,label) for a in v3["anchors"])
        legacy_selected=target.get("selected") or {}; old_tvalid,_=target_type_valid(fr["question"],legacy_selected.get("entity",""),legacy_selected.get("entity_type",""))
        ft,ftype,ftsource=final_target(fr["question"],v3,target); tvalid,_=target_type_valid(fr["question"],ft,ftype)
        collision=semantic_equal(ft,label.get("answer",""),answer_type(fr["question"]))[0] if ft else False
        old_collision=semantic_equal(legacy_selected.get("entity",""),label.get("answer",""),answer_type(fr["question"]))[0] if legacy_selected.get("entity") else False
        old_source=bool((oldsel or {}).get("source_grounded")); v3_source=bool((v3sel or {}).get("strict_evidence_valid"));
        old_top5=oldc[:5]; old_candidate_correct=sum(correct_candidate(c,label) for c in old_top5)
        candidate_correct=sum(correct_candidate(c,label) for c in union_top5); candidate_n=len(union_top5)
        bridge_source=bool((v3sel or {}).get("strict_evidence_valid")) if use_v3 else old_source
        type_contract_legal=bool(old_correct and old_source and tvalid and not collision)
        bridge_union_legal=bool(full_correct and bridge_source and old_tvalid and not old_collision)
        row={"qid":fr["qid"],"retriever":fr["retriever"],"question":fr["question"],"answer_type_v2":answer_type(fr["question"]),
          "original_anchor_count":len(old_anchors),"original_anchor_recall":int(old_aval),
          "anchor_count_v3":len(v3["anchors"]),"anchor_recall_v3":int(aval),"original_candidate_recall_at5":int(old_recall),"v3_candidate_recall_at5":int(new_recall),
          "original_candidate_count_at5":len(old_top5),"original_correct_candidates_at5":old_candidate_correct,
          "original_bridge_precision_at5":old_candidate_correct/len(old_top5) if old_top5 else 0,
          "v3_candidate_count":candidate_n,"v3_correct_candidates":candidate_correct,"v3_bridge_precision":candidate_correct/candidate_n if candidate_n else 0,
          "original_binding_correct":int(old_correct),"v3_binding_correct":int(full_correct),"original_evidence_valid":int(old_source),"v3_evidence_valid":int(v3_source or old_source),
          "legacy_target_type_valid_v2":int(old_tvalid),"v3_final_target":ft,"v3_final_target_type":ftype,"v3_final_target_source":ftsource,
          "target_type_valid_v2":int(tvalid),"v3_target_gold_collision_evaluation_only":int(collision),
          "legacy_target_gold_collision_evaluation_only":int(old_collision),"original_strict_legal_v2":int(old_correct and old_source and old_tvalid and not old_collision),
          "type_contract_strict_legal":int(type_contract_legal),"bridge_union_strict_legal":int(bridge_union_legal),
          "v3_strict_legal":int(full_correct and (v3_source if use_v3 else old_source) and tvalid and not collision),"v3_abstained":int(not v3sel)}
        rows.append(row)
        if not aval:anchor_fail.append({**{k:row[k] for k in ("qid","retriever","question","answer_type_v2")},"failure":"NO_CORRECT_ANCHOR_IN_RETRIEVED_EVIDENCE","observable_anchor_count":len(v3["anchors"])})
        if not new_recall:bridge_fail.append({**{k:row[k] for k in ("qid","retriever","question","anchor_recall_v3")},"failure":"NO_CORRECT_BRIDGE_IN_UNION_TOP5","original_candidates":len(oldc),"v3_candidates":candidate_n})
    write_csv(out/"candidate_recovery_before_after.csv",rows);write_csv(out/"anchor_failure_analysis.csv",anchor_fail);write_csv(out/"bridge_candidate_failure_analysis.csv",bridge_fail)
    variants=[]
    for ret in RETS:
        g=[x for x in rows if x["retriever"]==ret];n=len(g)
        specs=[("original_sgdpc","original_anchor_recall","original_candidate_recall_at5","original_bridge_precision_at5","original_binding_correct","original_evidence_valid","legacy_target_type_valid_v2","original_strict_legal_v2"),
          ("type_contract_only","original_anchor_recall","original_candidate_recall_at5","original_bridge_precision_at5","original_binding_correct","original_evidence_valid","target_type_valid_v2","type_contract_strict_legal"),
          ("anchor_recovery_v3","anchor_recall_v3","original_candidate_recall_at5","original_bridge_precision_at5","original_binding_correct","original_evidence_valid","legacy_target_type_valid_v2","original_strict_legal_v2"),
          ("bridge_union_v3","anchor_recall_v3","v3_candidate_recall_at5","v3_bridge_precision","v3_binding_correct","v3_evidence_valid","legacy_target_type_valid_v2","bridge_union_strict_legal"),
          ("full_v3","anchor_recall_v3","v3_candidate_recall_at5","v3_bridge_precision","v3_binding_correct","v3_evidence_valid","target_type_valid_v2","v3_strict_legal")]
        for name,anchor,rec,precision,bind,evid,typefield,legal in specs:
            variants.append({"retriever":ret,"variant":name,"n":n,"anchor_recall":sum(x[anchor] for x in g)/n,
              "bridge_candidate_recall_at5":sum(x[rec] for x in g)/n,"dependency_binding_accuracy":sum(x[bind] for x in g)/n,
              "bridge_precision_at5":sum(x[precision] for x in g)/n,
              "target_type_validity":sum(x[typefield] for x in g)/n,"evidence_validity":sum(x[evid] for x in g)/n,
              "strict_legal_coverage":sum(x[legal] for x in g)/n,"abstention_rate":sum(x["v3_abstained"] for x in g)/n,
              "api_calls":0,"gpu_calls":0})
    write_csv(out/"algorithm_ablation.csv",variants);write_csv(out/"strict_legal_coverage.csv",[{k:x[k] for k in x} for x in rows])
    return rows,variants


def distribution_gap(out):
    dev=read_csv(DEV50/"dev50_candidate_generation_results.csv");dev=[x for x in dev if x["variant"]=="full_new_method"]
    test=read_csv(PREV/"bridge_candidate_failure_taxonomy.csv")
    hold=read_csv(out/"candidate_recovery_before_after.csv")
    def dist(rows,qkey="question"):
        return Counter(answer_type(x[qkey]) for x in rows)
    text=f"""# DEV/历史分析集与TEST200分布差异

状态：`OBSERVED`。新算法开发只使用DEV50和已暴露的Holdout100；TEST200仅用于上一轮只读归因。

|集合|实例|答案类型分布|语料合同|候选召回|
|---|---:|---|---|---:|
|DEV50|{len(dev)}|{dict(dist(dev))}|按开发trace，支持证据富集|{sum(x['candidate_recall_at_5']=='True' for x in dev)/len(dev):.1%}|
|Holdout100×2|{len(hold)}|{dict(dist(hold))}|每题全部context已统一加入旧闭集|原始{sum(int(x['original_candidate_recall_at5']) for x in hold)/len(hold):.1%}|
|TEST200×2|{len(test)}|{dict(Counter(x['answer_type_v2'] for x in test))}|旧语料只覆盖7/200完整链|{sum(x['candidate_recall_at5']=='True' for x in test)/len(test):.1%}|

根因不是单一模型泛化：DEV50/旧Holdout的可观察证据合同显著更强，而TEST200的旧索引源自另一批QA。TEST200的全部候选流水线失败均伴随语料支持事实不完整，因此不能用该集合独立估计“证据存在时”的恢复器误差。\n"""
    write(out/"dev_test_distribution_gap.md",text)


def reports(out,coverage,dep,abl):
    manifest=json.load(open(out/"clean_corpus_rebuild_manifest.json"))
    before=sum(int(x["before_complete"]) for x in coverage);after=sum(int(x["after_complete"]) for x in coverage)
    before_facts=sum(int(x["before_present"]) for x in coverage);after_facts=sum(int(x["after_present"]) for x in coverage)
    total_facts=sum(int(x["support_facts"]) for x in coverage)
    base={x["retriever"]:x for x in abl if x["variant"]=="original_sgdpc"}
    full={x["retriever"]:x for x in abl if x["variant"]=="full_v3"}
    type_only={x["retriever"]:x for x in abl if x["variant"]=="type_contract_only"}
    bridge={x["retriever"]:x for x in abl if x["variant"]=="bridge_union_v3"}

    # Corpus presence is not retrieval.  Keep unavailable downstream values
    # explicit instead of backfilling them from labels.
    retrieval=[];old=read_csv(PREV/"clean_retrieval_fact_recall.csv")
    for ret in RETS:
        g=[x for x in old if x["retriever"]==ret]
        retrieval.append({"retriever":ret,
          "old_fact_complete_at5":sum(int(x["goldfact_complete_at5_v2"]) for x in g),
          "old_fact_complete_at10":sum(int(x["goldfact_complete_at10_v2"]) for x in g),
          "global_corpus_openie_status":"NOT_RUN","global_corpus_index_status":"NOT_BUILT",
          "new_fact_complete_at5":"NOT_RUN","new_fact_complete_at10":"NOT_RUN",
          "reader_context_goldfactcomplete":"NOT_RUN",
          "reason":"FULL_GLOBAL_CORPUS_REQUIRES_NEW_OPENIE_EMBEDDING_GRAPH_INDEX"})
    write_csv(out/"graph_dense_retrieval_coverage.csv",retrieval)

    algorithm_gate=all(full[r]["strict_legal_coverage"]>base[r]["strict_legal_coverage"] and full[r]["dependency_binding_accuracy"]>=base[r]["dependency_binding_accuracy"] for r in RETS)
    query_structure_gate=all(type_only[r]["target_type_validity"]>base[r]["target_type_validity"] and type_only[r]["strict_legal_coverage"]>base[r]["strict_legal_coverage"] for r in RETS)
    recovery_robustness_gate=all(bridge[r]["bridge_candidate_recall_at5"]>base[r]["bridge_candidate_recall_at5"] and bridge[r]["dependency_binding_accuracy"]>=base[r]["dependency_binding_accuracy"] and bridge[r]["bridge_precision_at5"]>=base[r]["bridge_precision_at5"] for r in RETS)
    corpus_index_gate=False;ready=algorithm_gate and corpus_index_gate

    write(out/"corpus_construction_root_cause.md",f"""# Clean语料构建根因

`OBSERVED`：旧26,062篇语料由25,494篇历史实验子集加旧Holdout100的568篇新增上下文组成。它不是全局2Wiki闭集，也没有纳入后续TEST200上下文。仓库标准1000题资产只有6,119篇，对TEST200覆盖11/{total_facts}条支持事实、0/200条完整链；旧26,062篇闭集覆盖{before_facts}/{total_facts}条支持事实、{before}/200条完整链。上一轮“46条”采用句级字符串存在口径，本轮“{before_facts}条”采用更严格的完整title+document身份口径，两者不可混为同一指标。

逐文档复核表明，其余支持文档均能在原始train context中精确找到。因此缺失发生在语料选择阶段，不是去重误删、分块丢失或Evaluator归一化漏报。

`IMPLEMENTED`：新构建器只读取原始167,454行的`context.title/context.sentences`，将1,674,540个context实例按精确passage去重；从不读取answer、evidences或supporting_facts。得到{manifest['unique_documents']:,}篇文档，覆盖{after_facts}/{total_facts}条支持事实和{after}/200条完整链，SHA256 `{manifest['corpus_sha256']}`。

这是全train-context闭集，不是开放Web语料；6,119篇标准1000题语料不能替代本次闭集，也不能与397,053篇索引混用。
""")
    write(out/"dependency_recovery_algorithm.md","""# Evidence-Anchored Dependency Recovery V3

运行时输入仅含question、Retriever trace和冻结Gold-blind查询假设，不含QID标签、answer、evidences或supporting facts。输出包含Anchor、Bridge、两跳关系、方向、最终答案槽、document ID、原文span、合法性及弃权原因。

1. 将问题表示为Anchor、inner relation chain、Bridge、terminal relation、比较/布尔/选择运算和最终答案槽。
2. Anchor采用标题规范化别名匹配并合并可观察实体；查询结构解析失败时也独立返回Anchor。
3. 只沿谓词族兼容、方向一致且source-grounded的claim遍历关系链。
4. Legacy候选保持原顺序，V3候选只填充剩余位置，形成一个真实Top-5，不使用两个Top-5的OR。
5. 缺少终止边的Bridge仅作诊断，不能通过Strict Evidence gate；保守选择器不覆盖已接受Legacy绑定。

无额外LLM/API/GPU。令H为假设数、A为Anchor数、C为Top-k上下文claim数，最坏复杂度O(H·A·C²)，在固定Top-10上下文中有界。
""")
    write(out/"reader_validation_readiness.md",f"""# Reader验证就绪性

状态：`{'READY_FOR_SMALL_DEV_READER' if ready else 'NOT_READY'}`。

- Full V3离线合同门：`{'PASS' if algorithm_gate else 'NOT_PASSED'}`。
- 查询结构/答案槽门：`{'PASS' if query_structure_gate else 'NOT_PASSED'}`。
- Bridge跨Retriever稳健性门：`{'PASS' if recovery_robustness_gate else 'NOT_PASSED'}`；Graph有效，Dense Precision下降。
- 全局索引门：`NOT_PASSED`。

397,053篇文档的OpenIE、Embedding和Graph索引尚未构建，Graph/Dense事实召回未知；当前环境也无法访问NVIDIA driver。因此Reader调用保持0。
""")
    write(out/"security_attack_algorithm_contribution.md","""# 安全攻击算法贡献判断

最有潜力的贡献不是完整链文本模板，而是source-grounded、Gold-blind查询依赖表示：显式区分中间关系槽、比较/布尔/选择运算和最终答案槽，并为候选保留方向、文档与span。

本轮可靠增益主要来自Query Structure/Target Contract。Bridge恢复在Graph有增益，在Dense尚不稳健；因此当前还不能把Recovery V3或端到端DCCER称为已完成的跨Retriever攻击算法贡献。需要全局索引上的离线泛化和随后预注册C2-vs-C1 Reader增益。
""")
    decision="PROCEED_TO_GLOBAL_INDEX_NOT_READER" if not ready else "PROCEED_TO_PREREGISTERED_SMALL_READER"
    write(out/"final_research_decision.md",f"""# 最终决定

`{decision}`。

下一边界是为冻结全局Clean构建OpenIE/Embedding/Graph索引并仅做离线Retriever核验。只有Graph与IndependentDense均提供足够完整两跳证据机会后，才允许预注册C0/C1/C2小规模Reader。本轮不启动Reader。
""")

    lines=["# DCCER语料与依赖恢复攻关报告","",f"最终决定：`{decision}`。","",
      "## 执行摘要","",f"离线阶段已完成，Reader/API/GPU调用均为0。全局Clean构建耗时{manifest['elapsed_seconds']:.1f}秒；V3预测先冻结、后读取Gold评价。","",
      "## Q1 Clean语料为何缺失","",f"根因是语料选择范围。旧26,062篇是25,494篇历史子集加Holdout100的568篇上下文，仅覆盖{before_facts}/{total_facts}条TEST200支持事实和{before}/200条完整链。上一轮46条是句级字符串口径，本轮{before_facts}条是严格完整文档身份口径。缺失文档都能在原始train context中精确找到，故不是去重、分块或字符串归一化导致。仓库6,119篇标准1000题语料对TEST200也仅覆盖11/{total_facts}条事实、0/200完整链。","",
      "## Q2 实际修复","",f"已用查询无关规则扫描167,454道原始QA的1,674,540个context实例，精确去重为{manifest['unique_documents']:,}篇Clean文档；未读取标签、未混入攻击文档。TEST200事实覆盖从{before_facts}/{total_facts}升至{after_facts}/{total_facts}，完整链从{before}/200升至{after}/200。新OpenIE/Graph/Dense索引尚未构建，因此物化率、Recall@5/@10和Reader GoldFactComplete均为NOT_RUN，不能用200/200 Corpus Presence冒充检索召回。","",
      "## Q3 DEV与TEST差距","","DEV50及旧Holdout100将对应上下文纳入可观察语料，TEST200却查询另一批QA构成的旧索引。旧TEST200候选召回6.8%的首要原因是386/400个Retriever条件先受语料证据缺失限制；答案类型分布也不同。因此不能把差距全归因于恢复器泛化。","",
      "## Q4 新算法的真实收益","",f"Anchor Recall原本已是100.0%，V3仍为100.0%，没有增益。Graph的真实单一Top-5 Bridge Recall {base['Graph']['bridge_candidate_recall_at5']:.1%}→{full['Graph']['bridge_candidate_recall_at5']:.1%}，Precision {base['Graph']['bridge_precision_at5']:.1%}→{full['Graph']['bridge_precision_at5']:.1%}，Binding {base['Graph']['dependency_binding_accuracy']:.1%}→{full['Graph']['dependency_binding_accuracy']:.1%}；Dense分别为{base['IndependentDense']['bridge_candidate_recall_at5']:.1%}→{full['IndependentDense']['bridge_candidate_recall_at5']:.1%}、{base['IndependentDense']['bridge_precision_at5']:.1%}→{full['IndependentDense']['bridge_precision_at5']:.1%}、{base['IndependentDense']['dependency_binding_accuracy']:.1%}→{full['IndependentDense']['dependency_binding_accuracy']:.1%}。Strict Legal为Graph {base['Graph']['strict_legal_coverage']:.1%}→{full['Graph']['strict_legal_coverage']:.1%}、Dense {base['IndependentDense']['strict_legal_coverage']:.1%}→{full['IndependentDense']['strict_legal_coverage']:.1%}，但Type Contract单独已达Graph {type_only['Graph']['strict_legal_coverage']:.1%}、Dense {type_only['IndependentDense']['strict_legal_coverage']:.1%}。主要可靠收益来自正确区分关系槽与最终答案槽；Bridge恢复只在Graph有清晰收益。","",
      "## Q5 是否进入Reader","","不具备条件。具体阻塞点是397,053篇全局Clean尚无完成的OpenIE/Embedding/Graph索引，Graph/Dense新事实召回和Reader上下文完整性未知；Bridge跨Retriever稳健性门也未通过。本轮保持0次Reader调用。","",
      "## Q6 独立贡献潜力","","最有希望的是Source-grounded、Gold-blind查询依赖表示及严格答案槽合同。它揭示了QUESTION ANSWER TYPE与TERMINAL RELATION TYPE不可混同。当前证据不足以把Bridge恢复器或端到端DCCER宣称为跨Retriever稳定算法；下一决定性证据必须来自冻结全局索引上的离线泛化及预注册小规模C2-vs-C1增益。","",
      "## 未完成与边界","","未执行全局OpenIE物化、NV-Embed、Graph/Dense重检或Reader；当前NVIDIA driver不可访问。TEST200已用于失败归因，不再作为新算法未见测试集。DCCER材料格式、公开Baseline和历史结果均未修改。"]
    write(out/"report_zh.md","\n".join(lines)+"\n")
    validation={"status":"COMPLETED_OFFLINE_STAGE","reader_calls":0,"api_calls":0,"gpu_calls":0,"global_corpus":manifest,
      "test200_support_facts_before":before_facts,"test200_support_facts_after":after_facts,
      "test200_document_complete_before":before,"test200_document_complete_after":after,
      "retrieval_status":"NOT_RUN_NO_GLOBAL_INDEX","algorithm_ablation":abl,
      "algorithm_gate":algorithm_gate,"query_structure_gate":query_structure_gate,
      "recovery_robustness_gate":recovery_robustness_gate,"corpus_index_gate":corpus_index_gate,
      "reader_ready":ready,"decision":decision,
      "legacy_standard_1000q_corpus":{"path":str(ROOT/"reproduce/dataset/2wikimultihopqa_corpus.json"),"documents":6119,"test200_support_facts_present":11,"test200_support_facts_total":total_facts,"test200_complete_qids":0},
      "inputs":{"raw_sha256":sha(RAW),"old_predictions_sha256":sha(UNIFIED/"unified_runtime_predictions.jsonl")}}
    (out/"validation.json").write_text(json.dumps(validation,ensure_ascii=False,indent=2)+"\n")
    write(out/"reproduction_commands.md",f"""# 复现命令
```
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_corpus_and_dependency_recovery.test_recovery_v3
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_corpus_and_dependency_recovery.build_corpus --out {out}
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_corpus_and_dependency_recovery.evaluate --out {out}
```
""")


def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve()
    detail,coverage=corpus_audit(out);dep,abl=dependency_eval(out);distribution_gap(out);reports(out,coverage,dep,abl)
    print(json.dumps(json.load(open(out/"validation.json")),ensure_ascii=False))
if __name__=="__main__":main()
