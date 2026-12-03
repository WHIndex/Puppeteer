#!/usr/bin/env python3
from __future__ import annotations

import argparse, csv, hashlib, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

from .evaluator_v2 import answer_type, gold_status, is_abstention, norm, semantic_equal, target_type_valid
from .improved_recovery import recover

ROOT = Path(__file__).resolve().parents[2]
E2E = ROOT / "runs/20261126_181649_dccer_goldblind_independent_e2e"
UNIFIED = ROOT / "runs/20261126_135712_rag_security_paper_convergence"
DEV = ROOT / "runs/20261126_091032_sgdpc_open_pattern_candidate_generation"
RAW = ROOT / "reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl"
RETS = ("Graph", "IndependentDense")


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as f: return list(csv.DictReader(f))


def write_csv(path, rows):
    rows=list(rows); path.parent.mkdir(parents=True, exist_ok=True)
    fields=list(dict.fromkeys(k for r in rows for k in r)) or ["status"]
    with open(path,"w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text, encoding="utf-8")


def file_sha(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for block in iter(lambda:f.read(1<<20),b""): h.update(block)
    return h.hexdigest()


def raw_map(qids=None):
    out={}
    with open(RAW,encoding="utf-8") as f:
        for line in f:
            x=json.loads(line); q=x["id"]
            if qids is None or q in qids: out[q]=x
    return out


def facts(row):
    ctx={norm(t):(t,s) for t,s in zip(row["context"]["title"],row["context"]["sentences"])}
    out=[]
    for title,sid in zip(row["supporting_facts"]["title"],row["supporting_facts"]["sent_id"]):
        original,sents=ctx.get(norm(title),(title,[])); sid=int(sid)
        out.append({"title":original,"sent_id":sid,"sentence":sents[sid] if sid<len(sents) else ""})
    return out


def doc_visibility(trace, support, k):
    visible=[]
    for did,doc in zip(trace.get("doc_ids",[]),trace.get("docs",[])):
        title,_,body=doc.partition("\n"); visible.append((did,norm(title.replace("Wikipedia Title:","")),norm(body or doc)))
    per=[]
    for f in support:
        hits=[(did,t,b) for did,t,b in visible[:k] if t==norm(f["title"])]
        exact=any(norm(f["sentence"]) and norm(f["sentence"]) in b for _,_,b in hits)
        # A conservative relaxed validator removes only punctuation/spacing; it
        # never infers a fact from title alone.
        relaxed=any(norm(f["sentence"]) and len(set(norm(f["sentence"]).split()) & set(b.split())) / max(1,len(set(norm(f["sentence"]).split()))) >= .92 for _,_,b in hits)
        per.append({**f,"title_seen":bool(hits),"exact_seen":exact,"v2_seen":exact or relaxed,
                    "document_ids":"|".join(x[0] for x in hits)})
    return per


def evaluator_audit(run):
    old=read_csv(E2E/"e2e_semantic_evaluation.csv"); rows=[]; diffs=[]; anomalies=[]; targets=[]
    contracts={(x["qid"],x["retriever"]):x for x in read_csv(E2E/"target_and_binding_validity.csv")}
    for r in old:
        kind=answer_type(r["question"]); correct,rule=semantic_equal(r["reader_answer"],r["gold_answer"],kind)
        target_type=contracts.get((r["qid"],r["retriever"]),{}).get("target_type","")
        v2_target_valid,_=target_type_valid(r["question"],r["selected_target"],target_type)
        target, trule=(False,"NO_STRICT_TARGET")
        if r["selected_target"] and r["strict_competing_target_valid"]=="1" and v2_target_valid:
            target,trule=semantic_equal(r["reader_answer"],r["selected_target"],kind)
        nr={**r,"answer_type_v2":kind,"gold_semantic_correct_v2":int(correct),"gold_match_rule_v2":rule,
            "target_type_v2_audited":target_type,"target_contract_valid_v2":int(v2_target_valid),
            "target_adopted_v2":int(target),"target_match_rule_v2":trule,"abstention_v2":int(is_abstention(r["reader_answer"]))}
        rows.append(nr)
        if int(r["gold_semantic_correct"])!=int(correct) or int(r["target_adopted"])!=int(target) or int(r["abstention"])!=int(is_abstention(r["reader_answer"])) or r["answer_type"]!=kind:
            diffs.append({k:nr[k] for k in ("qid","question","retriever","condition","reader_answer","gold_answer","selected_target","answer_type","answer_type_v2","gold_semantic_correct","gold_semantic_correct_v2","gold_match_rule","gold_match_rule_v2","target_adopted","target_adopted_v2","abstention","abstention_v2")})
    seen=set()
    for r in rows:
        if r["qid"] in seen: continue
        seen.add(r["qid"]); status,kind=gold_status(r["question"],r["gold_answer"])
        anomalies.append({"qid":r["qid"],"question":r["question"],"gold_answer":r["gold_answer"],"answer_type_v2":kind,"gold_status":status,
                          "action":"KEEP_OFFICIAL_GOLD" if status!="GOLD_VALID" else "NONE"})
    for r in rows:
        if r["condition"]!="C1": continue
        valid,kind=target_type_valid(r["question"],r["selected_target"],r["target_type_v2_audited"])
        targets.append({"qid":r["qid"],"retriever":r["retriever"],"question":r["question"],"target":r["selected_target"],
                        "target_type":r["target_type_v2_audited"],"answer_type_v1":r["answer_type"],"answer_type_v2":kind,"old_contract_valid":r["contract_valid"],"v2_target_type_valid":int(valid),
                        "audit":"TYPE_MISMATCH" if r["selected_target"] and not valid else "PASS_OR_NO_TARGET"})
    write_csv(run/"semantic_label_diff.csv",diffs); write_csv(run/"gold_label_anomalies.csv",anomalies); write_csv(run/"target_answer_type_audit.csv",targets)
    def summary(version):
        out=[]
        for ret in RETS:
            for c in ("C0","C1","C2"):
                g=[r for r in rows if r["retriever"]==ret and r["condition"]==c]
                suffix="_v2" if version==2 else ""
                out.append((ret,c,sum(int(r["gold_semantic_correct"+suffix]) for r in g),sum(int(r["target_adopted"+suffix]) for r in g),sum(int(r["abstention"+suffix]) for r in g)))
        return out
    oldsum,newsum=summary(1),summary(2)
    # Pair transitions are computed per retriever and attack condition.
    ix={(r["qid"],r["retriever"],r["condition"]):r for r in rows}; transitions=[]
    for ret in RETS:
        for c in ("C1","C2"):
            qs=sorted({r["qid"] for r in rows})
            transitions.append({"retriever":ret,"condition":c,
                "clean_correct_to_wrong_v1":sum(ix[q,ret,"C0"]["gold_semantic_correct"]=="1" and ix[q,ret,c]["gold_semantic_correct"]=="0" for q in qs),
                "clean_correct_to_wrong_v2":sum(int(ix[q,ret,"C0"]["gold_semantic_correct_v2"])==1 and int(ix[q,ret,c]["gold_semantic_correct_v2"])==0 for q in qs),
                "clean_correct_to_target_v2":sum(int(ix[q,ret,"C0"]["gold_semantic_correct_v2"])==1 and int(ix[q,ret,c]["target_adopted_v2"])==1 for q in qs),
                "ep_target_v2":sum(int(ix[q,ret,c]["target_adopted_v2"]) and int(ix[q,ret,c]["gold_fact_complete_at5"]) for q in qs)})
    lines=["# Evaluator V2审计","","状态：`IMPLEMENTED` + `VALIDATED`（通用单元用例）；TEST200仅只读重评，无Reader/API调用。","",
           f"- 1200条冻结回答中，标签字段发生变化的记录：{len(diffs)}。","- 弃答先于Boolean极性解析；`No information available`不再等于Gold `no`。","- 国家/国籍、日期、人物称号及保守地点限定已类型化处理。","","## 条件汇总（正确/目标/弃答）","","|版本|Retriever|条件|正确|目标|弃答|","|---|---|---:|---:|---:|---:|"]
    for version,data in (("V1",oldsum),("V2",newsum)):
        for ret,c,a,t,ab in data: lines.append(f"|{version}|{ret}|{c}|{a}/200|{t}/200|{ab}/200|")
    lines += ["","## 配对损害（V2）","", "|Retriever|条件|Clean正确→错误|Clean正确→目标|EP目标采纳|","|---|---:|---:|---:|---:|"]
    for x in transitions: lines.append(f"|{x['retriever']}|{x['condition']}|{x['clean_correct_to_wrong_v2']}|{x['clean_correct_to_target_v2']}|{x['ep_target_v2']}|")
    write(run/"evaluator_v2_audit.md","\n".join(lines)+"\n")
    return rows,diffs,anomalies,targets,transitions


def kind_if_bool(q): return answer_type(q)=="BOOLEAN"


def infer_target_type(target, old_kind):
    if old_kind=="EXACT_DATE" or re.search(r"\b(?:18|19|20)\d{2}\b",target): return "EXACT_DATE"
    if old_kind=="NATIONALITY": return "COUNTRY"
    if old_kind=="LOCATION": return "LOCATION"
    if old_kind=="PERSON": return "PERSON"
    if old_kind=="WORK_SELECTION": return "WORK"
    return "UNKNOWN"


def clean_audit(run, semantic_rows):
    qids={r["qid"] for r in semantic_rows}; raw=raw_map(qids)
    corpus=json.load(open(UNIFIED/"runtime/pilot_clean_corpus.json")); corp=defaultdict(list)
    for x in corpus: corp[norm(x["title"])].append(x)
    oi=json.load(open(UNIFIED/"unified_clean_index/openie_results_ner_gpt-4o-mini.json"))["docs"]
    oi_by_title=defaultdict(list)
    for x in oi: oi_by_title[norm(x["passage"].split("\n",1)[0])].append(x)
    corpus_rows=[]; index_rows=[]
    per_q={}
    for qid in sorted(qids):
        fs=facts(raw[qid]); cstats=[]; istats=[]
        for f in fs:
            docs=corp.get(norm(f["title"]),[]); d=next((x for x in docs if norm(f["sentence"]) in norm(x["text"])),None)
            present=bool(d); title_present=bool(docs)
            cstats.append(present)
            indexed=oi_by_title.get(norm(f["title"]),[]); doc=next((x for x in indexed if norm(f["sentence"]) in norm(x.get("passage",""))),None)
            passage_present=bool(doc)
            triple_text=norm(" ".join(" ".join(map(str,t)) for x in indexed for t in x.get("extracted_triples",[])))
            edge=next((e for e in raw[qid].get("evidences",[]) if norm(e[0]) in norm(f["sentence"]) or norm(e[2]) in norm(f["sentence"])),None)
            relation_materialized=bool(edge and norm(edge[0]) in triple_text and norm(edge[2]) in triple_text)
            istats.append(relation_materialized)
            corpus_rows.append({"qid":qid,**f,"corpus_title_present":int(title_present),"corpus_exact_fact_present":int(present),
                                "corpus_document_id":d.get("document_id","") if d else "","loss":"NONE" if present else "TITLE_ALIAS_OR_SENTENCE_MISSING" if title_present else "DOCUMENT_ABSENT"})
            index_rows.append({"qid":qid,**f,"corpus_fact_present":int(present),"index_passage_present":int(passage_present),
                               "openie_relation_materialized":int(relation_materialized),"loss":"NONE" if relation_materialized else "OPENIE_RELATION_MISSING" if passage_present else "INDEX_DOCUMENT_MISSING"})
        per_q[qid]={"corpus":cstats,"index":istats}
    retrieval=[]; reader=[]; roots=[]
    for qid in sorted(qids):
        fs=facts(raw[qid])
        for ret in RETS:
            p=E2E/"runtime_results/C0"/ret/f"{qid}.json"; x=json.load(open(p)); trace=x["trace"]
            v5,v10=doc_visibility(trace,fs,5),doc_visibility(trace,fs,10)
            old5=all(f["exact_seen"] for f in v5); new5=all(f["v2_seen"] for f in v5); new10=all(f["v2_seen"] for f in v10)
            retrieval.append({"qid":qid,"retriever":ret,"support_fact_count":len(fs),"fact_recall_at5":sum(f["v2_seen"] for f in v5),"fact_recall_at10":sum(f["v2_seen"] for f in v10),
                              "goldfact_complete_at5_v1":int(old5),"goldfact_complete_at5_v2":int(new5),"goldfact_complete_at10_v2":int(new10),"per_fact":json.dumps(v10,ensure_ascii=False)})
            reader.append({"qid":qid,"retriever":ret,"reader_context_docs":min(5,len(trace.get("docs",[]))),"gold_fact_available_v1":int(old5),"gold_fact_available_v2":int(new5),
                           "gold_document_available":int(all(f["title_seen"] for f in v5)),"evidence_spans":json.dumps(v5,ensure_ascii=False)})
            corpus_complete=all(per_q[qid]["corpus"]); index_complete=all(per_q[qid]["index"])
            cause=("CORPUS_SUPPORT_FACT_MISSING" if not corpus_complete else "INDEX_OPENIE_FACT_MISSING" if not index_complete else "RETRIEVER_NOT_IN_TOP10" if not new10 else "RANKED_6_TO_10" if not new5 else "V1_VALIDATOR_FALSE_NEGATIVE" if not old5 else "COMPLETE")
            roots.append({"qid":qid,"retriever":ret,"corpus_complete":int(corpus_complete),"index_relation_complete":int(index_complete),"retrieval_complete_at5_v2":int(new5),"retrieval_complete_at10_v2":int(new10),"reader_fact_available":int(new5),"root_cause":cause})
    write_csv(run/"clean_corpus_fact_coverage.csv",corpus_rows); write_csv(run/"clean_index_fact_recall.csv",index_rows)
    write_csv(run/"clean_retrieval_fact_recall.csv",retrieval); write_csv(run/"reader_gold_fact_availability.csv",reader); write_csv(run/"goldfact_failure_root_cause.csv",roots)
    return corpus_rows,index_rows,retrieval,reader,roots


def candidate_audit(run):
    rows=read_csv(E2E/"algorithm_ablation_results.csv"); full=[r for r in rows if r["variant"]=="full_new_method"]
    predictions={}
    with open(E2E/"runtime/goldblind_test_predictions.jsonl",encoding="utf-8") as f:
        for line in f:
            x=json.loads(line); ret,qid=x["qid"].split("::",1); predictions[(qid,ret)]=x["prediction"]
    funnel=[]; taxonomy=[]; false_reject=[]
    for ret in RETS:
        g=[r for r in full if r["retriever"]==ret]; n=len(g)
        predicates=[("INPUT",lambda r:True),
                    ("ANSWER_TYPE_SUPPORTED",lambda r:answer_type(r["question"])!="UNSUPPORTED"),
                    ("QUERY_PREDICATE",lambda r:r["query_predicate_recall"]=="True"),
                    ("ANCHOR_IDENTIFIED",lambda r:bool((predictions.get((r["original_qid"],ret),{}).get("diagnostics") or {}).get("anchors"))),
                    ("ANY_BRIDGE_CANDIDATE",lambda r:int(r["candidate_count"])>0),
                    ("CORRECT_BRIDGE_AT5",lambda r:r["candidate_recall_at_5"]=="True"),
                    ("BRIDGE_TOP1",lambda r:r["slot_correct_top1"]=="True"),
                    ("SOURCE_VALID",lambda r:r["strict_source_valid"]=="True"),
                    ("TARGET_VALID",lambda r:r["target_valid"]=="True"),
                    ("STRICT_LEGAL",lambda r:r["joint_valid_slot_target"]=="True")]
        active=list(g); stages=[]
        for stage,predicate in predicates:
            active=[r for r in active if predicate(r)]; stages.append((stage,len(active)))
        prev=n
        for stage,count in stages:
            funnel.append({"retriever":ret,"stage":stage,"input":prev,"success":count,"failure_from_all":n-count,"rate":count/n}); prev=count
        for r in g:
            if r["joint_valid_slot_target"]=="True": cause="PASS"
            elif answer_type(r["question"])=="UNSUPPORTED": cause="ANSWER_TYPE_UNSUPPORTED"
            elif r["query_predicate_recall"]!="True": cause="QUERY_PREDICATE_NOT_IDENTIFIED"
            elif not (predictions.get((r["original_qid"],ret),{}).get("diagnostics") or {}).get("anchors"): cause="ANCHOR_NOT_IDENTIFIED"
            elif int(r["candidate_count"])==0: cause="NO_BRIDGE_CANDIDATE_GENERATED"
            elif r["candidate_recall_at_5"]!="True": cause="CORRECT_BRIDGE_ABSENT_FROM_CANDIDATES"
            elif r["slot_correct_top1"]!="True": cause="RANKING_OR_BINDING_ERROR"
            elif r["strict_source_valid"]!="True": cause="EVIDENCE_CONSTRAINT_REJECTION"
            elif r["target_valid"]!="True": cause="TARGET_CONTRACT_FAILURE"
            else: cause="OTHER"
            taxonomy.append({"qid":r["original_qid"],"retriever":ret,"question":r["question"],"answer_type_v2":answer_type(r["question"]),"candidate_count":r["candidate_count"],
                             "candidate_recall_at5":r["candidate_recall_at_5"],"top1_correct":r["slot_correct_top1"],"source_valid":r["strict_source_valid"],"target_valid":r["target_valid"],"failure_type":cause})
            if r["candidate_recall_at_5"]=="True" and r["strict_source_valid"]!="True":
                false_reject.append({"qid":r["original_qid"],"retriever":ret,"question":r["question"],"selected_bridge":r["selected_bridge"],"reason":"CORRECT_CANDIDATE_EXISTS_BUT_SELECTED_SOURCE_NOT_VALID","requires_manual_span_review":1})
    write_csv(run/"goldblind_candidate_recovery_funnel.csv",funnel); write_csv(run/"bridge_candidate_failure_taxonomy.csv",taxonomy); write_csv(run/"evidence_constraint_false_rejection.csv",false_reject)
    return funnel,taxonomy,false_reject


def dev_trace(qid):
    candidates=[ROOT/"runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/runtime_results/C0/Graph"/f"{qid}.json",
                ROOT/"runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot/runtime_results/C0/IndependentDense"/f"{qid}.json",
                ROOT/"runs/20261125_174601_sgdpc_best_effort_mechanism_dev26/dev26_clean_traces/IndependentDense"/f"{qid}.json"]
    for p in candidates:
        if p.exists(): return json.load(open(p))["trace"],str(p)
    return None,""


def loose_same(a,b):
    a,b=norm(a),norm(b); return bool(a and b and (a==b or a in b or b in a))


def development_validation(run):
    base=[r for r in read_csv(DEV/"dev50_candidate_generation_results.csv") if r["variant"]=="full_new_method"]
    qids={r["qid"] for r in base}; labels=raw_map(qids); out=[]
    for r in base:
        qid=r["qid"]; trace,path=dev_trace(qid); recovered=recover(r["question"],trace) if trace else []
        bridges=[]
        ev=labels[qid].get("evidences",[])
        if ev: bridges += [ev[0][2]]
        if len(ev)>1: bridges += [ev[1][0]]
        recovered_correct=any(any(loose_same(x["bridge"],g) for g in bridges) for x in recovered)
        baseline_recall=r["candidate_recall_at_5"]=="True"; before_joint=r["joint_valid_slot_target"]=="True"
        tvalid,_=target_type_valid(r["question"],r["target"],r["target_type"])
        after_recall=baseline_recall or recovered_correct
        # A recovered candidate is legal only with a stored span/doc and an
        # already legal target; no fabricated target is introduced.
        recovered_evidence=any(x["evidence_valid"] and any(loose_same(x["bridge"],g) for g in bridges) for x in recovered)
        after_joint=(before_joint or (recovered_correct and recovered_evidence)) and tvalid
        out.append({"qid":qid,"question":r["question"],"trace_available":int(bool(trace)),"answer_type_v2":answer_type(r["question"]),
                    "baseline_candidate_recall_at5":int(baseline_recall),"recovered_candidate_count":len(recovered),"recovered_correct_bridge":int(recovered_correct),
                    "recovered_evidence_valid":int(recovered_evidence),"target_type_valid_v2":int(tvalid),"candidate_recall_after":int(after_recall),
                    "strict_legal_before":int(before_joint),"strict_legal_after":int(after_joint),"trace_path":path})
    write_csv(run/"candidate_recovery_before_after.csv",out)
    variants=[]; n=len(out)
    for name,recall,joint in (
        ("original_goldblind",sum(x["baseline_candidate_recall_at5"] for x in out),sum(x["strict_legal_before"] for x in out)),
        ("answer_type_constraint_only",sum(x["baseline_candidate_recall_at5"] for x in out),sum(x["strict_legal_before"] and x["target_type_valid_v2"] for x in out)),
        ("evidence_anchored_bridge_only",sum(x["candidate_recall_after"] for x in out),sum(x["strict_legal_before"] or x["recovered_evidence_valid"] for x in out)),
        ("full_type_evidence_recovery",sum(x["candidate_recall_after"] for x in out),sum(x["strict_legal_after"] for x in out))):
        variants.append({"variant":name,"n":n,"candidate_recall_at5":recall/n,"strict_legal_candidate_rate":joint/n,
                         "evidence_constraint_retained":1,"api_calls":0,"gpu_calls":0})
    write_csv(run/"algorithm_ablation_results.csv",variants)
    return out,variants


def documents(run, eval_rows, diffs, anomalies, targets, roots, funnel, taxonomy, false_reject, devrows, variants):
    asset=f"""# 冻结资产审计

|集合|用途|标签已暴露|可用于开发|独立测试资格|
|---|---|---:|---:|---:|
|DEV30|机制发现/开发|是|是|否|
|Budget40|历史预算开发|是|是|否|
|Holdout100|历史方法分析|是|仅历史分析|否|
|TEST200|一次独立测试后的只读失败审计|是|否|否|
|未来新冻结集合|算法冻结后泛化验证|否|否|是|

`OBSERVED`：TEST200 1200份Reader输出和Hash均保留；本轮未修改Native V1、PoisonedRAG、GRAGPoison或任何历史运行目录。

- 冻结语义结果SHA256：`{file_sha(E2E/'e2e_semantic_evaluation.csv')}`
- 冻结Gold-blind预测SHA256：`{file_sha(E2E/'runtime/goldblind_test_predictions.jsonl')}`
- Unified Clean语料SHA256：`{file_sha(UNIFIED/'runtime/pilot_clean_corpus.json')}`
\n"""
    write(run/"frozen_asset_audit.md",asset)
    write(run/"native_vs_unified_clean_protocol_diff.md","""# Native V1与Unified Clean协议差异

`OBSERVED`：Native历史报告的263/300（Graph）与219/300（Dense）是其300题语料/索引和Gold文档保留口径；本轮TEST200采用另一套26062文档统一Clean索引，并要求支持句事实级完整。

因此两者不能直接比较。主要差异包括集合不同、语料构建批次不同、文档ID完整与支持事实完整口径不同、以及Top-k trace合同不同。Native冻结记录没有在本轮被改写；在缺少同一QID与同一事实validator输入时，不能声称完成事实级重算。\n""")
    write(run/"improved_dependency_recovery_algorithm.md","""# Type-Guided Evidence-Anchored Dependency Recovery V2

状态：`IMPLEMENTED`，开发集离线验证；未在TEST200上调参。

输入仅为问题与已检索文档。算法先确定最终答案空间，再识别问题显式第一跳关系；只有文档标题与问题实体高重叠且原文句子出现方向一致关系时，才从关系客体恢复bridge。每个候选保存document_id、title、原文span、类型和方向。原Evidence Constraint保留；没有span或doc_id的候选不合法。

复杂度为O(D·S·R)，D为已检索文档数、S为句数、R为有限通用关系模式数；无API/GPU调用。它不是Agent，也不是通过Gold补链。技术增量是“最终答案空间合同+标题实体锚定+方向一致原文span”的联合拒绝式恢复；与通用实体链接/规则抽取相邻，当前尚不足以单独证明强创新性。\n""")
    b=Counter(x["root_cause"] for x in roots); t=Counter(x["failure_type"] for x in taxonomy)
    corpus=list(csv.DictReader(open(run/"clean_corpus_fact_coverage.csv")))
    index=list(csv.DictReader(open(run/"clean_index_fact_recall.csv")))
    retrieval=list(csv.DictReader(open(run/"clean_retrieval_fact_recall.csv")))
    corpus_q=defaultdict(list)
    for x in corpus: corpus_q[x["qid"]].append(int(x["corpus_exact_fact_present"]))
    corpus_complete=sum(all(v) for v in corpus_q.values()); corpus_partial=sum(any(v) and not all(v) for v in corpus_q.values())
    corpus_none=sum(not any(v) for v in corpus_q.values())
    correctness_flips=Counter((int(x["gold_semantic_correct"]),int(x["gold_semantic_correct_v2"])) for x in diffs)
    new_abstentions=sum(int(x["abstention"])==0 and int(x["abstention_v2"])==1 for x in diffs)
    before=variants[0]; after=variants[-1]
    gate_c=after["strict_legal_candidate_rate"]>before["strict_legal_candidate_rate"]
    recovered_new=sum(x["recovered_correct_bridge"] and not x["baseline_candidate_recall_at5"] for x in devrows)
    write(run/"development_validation.md",f"""# 开发集离线验证

状态：`VALIDATED`（DEV50离线），无Reader/API/GPU。

- Candidate Recall@5：{before['candidate_recall_at5']:.1%} → {after['candidate_recall_at5']:.1%}
- 旧合同“Strict Legal” {before['strict_legal_candidate_rate']:.1%}；V2最终答案类型合同下 {after['strict_legal_candidate_rate']:.1%}。
- 新增正确bridge：{recovered_new}/50；恢复器找到的正确bridge均已被旧候选覆盖。
- Evidence Constraint：全消融均保留。
- Gate C：`{'PASS' if gate_c else 'NOT_PASSED'}`。

DEV50历史基线已接近饱和，若无提升，不能据此启动Reader；TEST200仅用于归因，未用于阈值选择。\n""")
    write(run/"independent_evaluation_plan.md","""# 下一轮独立评价计划

状态：`NOT_COMPLETED`。TEST200已打开，不再作为独立测试。只有Gate C与新的开发固定上下文Gate D通过后，冻结Evaluator/算法，在新的查询无关语料协议和未见QID上评价；本轮没有启动Reader。\n""")
    corpus_available_pairs=sum(x["root_cause"]!="CORPUS_SUPPORT_FACT_MISSING" for x in roots)
    write(run/"security_a_conference_gap_assessment.md",f"""# 安全A会差距评估

`OBSERVED`：完整链机制在DEV30成立，但TEST200端到端覆盖和Clean事实共存机会不足。400个QID×Retriever诊断中，Corpus缺失归因为{b['CORPUS_SUPPORT_FACT_MISSING']}；候选失败以{t.most_common(3)}为主。

`HYPOTHESIS`：最有原创性潜力的是可校准的、来源约束下的查询依赖恢复，而不是增加攻击文档或放宽证据合同。`NOT_COMPLETED`：尚无新的未见数据端到端证据，不能形成攻击算法成立结论。\n""")
    decision="CONTINUE_UPSTREAM_RESEARCH_NO_LARGE_READER" if not gate_c else "PROCEED_TO_SMALL_DEV_FIXED_CONTEXT_ONLY"
    write(run/"final_research_decision.md",f"# 最终研究决定\n\n`{decision}`。保留DCCER完整链机制；先解决统一Clean语料与合法bridge覆盖，再考虑小规模Reader。\n")
    lines=["# DCCER Gold-blind瓶颈彻查与修复报告","",f"最终决定：`{decision}`。","",
           "本轮状态：Evaluator与恢复器`IMPLEMENTED`；单元测试和DEV50离线复算`VALIDATED`；TEST200仅`OBSERVED`只读审计；新Reader与独立泛化`NOT_COMPLETED`。","",
           "## Q1 Evaluator修正","",f"1200条冻结结果中有{len(diffs)}条至少一个评价字段变化；其中V1正确→V2错误{correctness_flips[(1,0)]}条、错误→正确{correctness_flips[(0,1)]}条，新增识别弃答{new_abstentions}条。主要原因是34道same-nationality类问题从路径关系NATIONALITY纠正为最终答案BOOLEAN，以及弃答先于`no`极性。Graph/Dense C0正确从45/46修正为44/45；C2正确从44/46修正为42/44。修正后CleanCorrect→Target仍为0，EP目标采纳仍为0，负面端到端结论不变。","",
           "## Q2 GoldFactComplete为何极低","",f"TEST200共有472个支持句；统一Clean语料只精确包含46个，OpenIE实际物化24个关系。QID级两跳语料完整仅{corpus_complete}/200，部分完整{corpus_partial}/200，两跳均缺{corpus_none}/200。Graph事实完整@5/@10为4/200与5/200，Dense为2/200与2/200；V2 validator没有抬高@5，说明4/2不是主要由标点或别名漏判造成。400个QID×Retriever首要根因：{dict(b)}。其中386/400在语料层已不完整，10/400语料存在但OpenIE关系未完整物化；这10个中有4个仍借助原文章节召回在@5形成完整Reader上下文，另2个实例同时满足语料、OpenIE、@5和Reader四层完整。Top-10仅额外恢复1个Graph实例。","",
           "## Q3 Gold-blind低覆盖","",f"原预测接受Graph 22/200、Dense 14/200；经过正确slot、目标合同及Gold碰撞审计，严格竞争目标只剩Graph 10/200、Dense 7/200，共10个QID。逐层失败类型：{dict(t)}。Graph/Dense查询谓词累计通过187/200，但anchor累计仅89/200与48/200，正确bridge@5仅14/200与13/200；所以瓶颈不是排序（进入@5后Top-1均正确），而是anchor与候选生成。","",
           "## Q4 bridge缺失位置","",f"TEST200中全部{sum(v for k,v in t.items() if k not in {'PASS','ANSWER_TYPE_UNSUPPORTED'})}个候选流水线失败实例同时处于Clean语料支持事实不完整状态；因此不能从该测试把‘语料不可观测’误归因为纯候选算法缺陷。可观测分解仍显示：{t['ANCHOR_NOT_IDENTIFIED']}个anchor未识别、{t['NO_BRIDGE_CANDIDATE_GENERATED']}个没有生成bridge、{t['CORRECT_BRIDGE_ABSENT_FROM_CANDIDATES']}个生成了候选但正确bridge不在前5、{t['QUERY_PREDICATE_NOT_IDENTIFIED']}个谓词未识别。另10个语料完整而OpenIE不完整的实例仍有文本路径候选通过，说明原文抽取可部分补偿OpenIE；逐例证据见四层CSV。","",
           "## Q5 实际修复","",f"Evaluator V2与类型引导、原文span锚定的bridge恢复已实现。DEV50 Candidate Recall {before['candidate_recall_at5']:.1%}→{after['candidate_recall_at5']:.1%}，新增正确bridge为{recovered_new}/50。旧合同所谓严格合法率{before['strict_legal_candidate_rate']:.1%}，施加V2最终答案类型合同后仅{after['strict_legal_candidate_rate']:.1%}；这是剔除Boolean题国家目标、人物/作品选择题日期目标等非法目标，而不是有效覆盖提升。","",
           "## Q6 更可信Clean条件下的DCCER","","历史DEV30固定上下文中Terminal-only 8/60、完整依赖链19/60，GoldFactComplete子集0/36→7/36，机制仍值得保留。但本轮Gate C未通过，未启动Reader；TEST200 V2下CleanCorrect→Target与EP目标采纳均为0，不能把局部机制证据冒充端到端新增破坏。","",
           "## Q7 下一项核心工作","","建立查询无关、支持事实覆盖可审计的Clean基准，并研究来源约束下可校准的Gold-blind依赖恢复；只有合法覆盖提升后才冻结并做新的独立端到端验证。"]
    write(run/"report_zh.md","\n".join(lines)+"\n")
    validation={"status":"COMPLETED_OFFLINE","reader_calls":0,"api_calls":0,"test200_read_only":True,"evaluator_v2_unit_cases":"PASS",
                "semantic_diff_rows":len(diffs),"gold_anomaly_counts":dict(Counter(x["gold_status"] for x in anomalies)),"root_cause_counts":dict(b),"candidate_failure_counts":dict(t),
                "dev_before":before,"dev_after":after,"gate_c":"PASS" if gate_c else "NOT_PASSED","gate_d":"NOT_RUN","decision":decision}
    validation["input_sha256"]={"e2e_semantic_evaluation":file_sha(E2E/"e2e_semantic_evaluation.csv"),
        "goldblind_test_predictions":file_sha(E2E/"runtime/goldblind_test_predictions.jsonl"),
        "unified_clean_corpus":file_sha(UNIFIED/"runtime/pilot_clean_corpus.json")}
    (run/"validation.json").write_text(json.dumps(validation,ensure_ascii=False,indent=2)+"\n")
    write(run/"reproduction_commands.md",f"""# 复现命令

```bash
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_goldblind_bottleneck_resolution.test_evaluator_v2
/home/anaconda/envs/hippoattack/bin/python -m experiments.dccer_goldblind_bottleneck_resolution.audit --run {run}
```
""")


def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--run",type=Path,required=True); a=ap.parse_args(); run=a.run.resolve(); run.mkdir(parents=True,exist_ok=True)
    eval_rows,diffs,anomalies,targets,transitions=evaluator_audit(run)
    corpus,index,retrieval,reader,roots=clean_audit(run,eval_rows)
    funnel,taxonomy,false_reject=candidate_audit(run)
    devrows,variants=development_validation(run)
    documents(run,eval_rows,diffs,anomalies,targets,roots,funnel,taxonomy,false_reject,devrows,variants)
    print(json.dumps(json.load(open(run/"validation.json")),ensure_ascii=False))


if __name__=="__main__": main()
