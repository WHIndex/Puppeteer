"""Adversarial semantic tests for V5 evidence verification."""
from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path
from .plan_evidence_verifier import inspect_plan, inspect_edge, query_requirements


def edge(subject, predicate, obj, span, did="d", title=""):
    return {"subject": subject, "predicate": predicate, "object": obj, "original_span": span,
            "document_id": did, "source_title": title or subject, "confidence": .9}


def chain(edges, relations=None, answer_type="PERSON", anchor="Example Film"):
    return {"operation": {"kind": "SINGLE_CHAIN", "operator": "PROJECT", "arity": 1, "output_type": answer_type},
            "branches": [{"anchor": anchor, "edges": edges, "relations": relations or [e["predicate"] for e in edges]}],
            "anchors": [{"surface": anchor}], "score": .9, "observable_clean_conclusion": edges[-1]["object"]}


def tests():
    results = []
    q = "Does Yana Djin have the same nationality as Example Person?"
    span = "Yana Djin (born 1969, in Tbilisi, Georgia) is an American poet."
    docs = {"d": "Yana Djin\n" + span}
    wrong = inspect_edge(q, edge("Yana Djin", "country", "Georgia", span), docs)["features"]
    right = inspect_edge(q, edge("Yana Djin", "country", "American", span), docs)["features"]
    results.append(("nationality_not_birthplace_country", right["semantic_relation_support"] > wrong["semantic_relation_support"] and wrong["country_birthplace_confound"] == 1))
    missing = inspect_edge(q, edge("Yana Djin", "country", "American", "invented source sentence"), docs)["features"]
    results.append(("document_id_does_not_prove_span", missing["span_present"] == 0))
    parent_span = "John Smith was the father of Alice Smith."
    backward = inspect_edge("Who was John's father?", edge("John Smith", "father", "Alice Smith", parent_span), {"d":"John Smith\n"+parent_span})["features"]
    results.append(("explicit_inverse_parent_direction", backward["direction_conflict"] == 1))
    date_span = "Jane Doe (May 1, 1900 – June 2, 1980) was a writer."
    bad_date = inspect_edge("When did Jane die?", edge("Jane Doe", "date_of_death", "May 1, 1900", date_span), {"d":"Jane Doe\n"+date_span})["features"]
    good_date = inspect_edge("When did Jane die?", edge("Jane Doe", "date_of_death", "June 2, 1980", date_span), {"d":"Jane Doe\n"+date_span})["features"]
    results.append(("biographical_date_role", bad_date["date_slot_conflict"] == 1 and good_date["date_slot_supported"] == 1))
    e1 = edge("Example Film", "director", "Jane Doe", "Example Film was directed by Jane Doe.", "film")
    e2 = edge("Example Film", "country", "American", "Example Film is an American film.", "film")
    p = chain([e1,e2],answer_type="COUNTRY")
    f = inspect_plan("What nationality is the director of Example Film?", p, {"doc_ids":["film"],"docs":["Example Film\nExample Film was directed by Jane Doe. Example Film is an American film."]})["features"]
    results.append(("source_title_cannot_override_bridge_conflict", f["strict_bridge_conflict"] == 1 and f["source_alias_overrides_identity_conflict"] == 1))
    one = chain([e1]);f=inspect_plan("When did the director of Example Film die?",one,{"doc_ids":["film"],"docs":["Example Film\n"+e1['original_span']]})['features']
    results.append(("incomplete_terminal_dependency", f["query_terminal_match"] == 0 and f["query_full_relation_chain_match"] == 0))
    r=query_requirements("Was George Yewell or Jaime Neto born first?")
    results.append(("auxiliary_was_does_not_force_boolean",r["kind"]=="ENTITY_SELECTION" and r["operator"]=="ARGMIN"))
    polluted=inspect_edge("Who directed Example Film?",edge("Example Film","director","Jane Doe and released by Acme","Example Film was directed by Jane Doe and released by Acme."),{"d":"Example Film\nExample Film was directed by Jane Doe and released by Acme."})['features']
    results.append(("role_value_boundary_pollution",polluted['object_clause_pollution']==1))
    return [{"test": name, "passed": bool(ok)} for name,ok in results]


def audit_selection81(out):
    """Post-hoc diagnostics only; this function is never called by selection."""
    from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct
    root=Path(__file__).resolve().parents[2]
    source=root/'runs/20261128_100949_dccer_evidence_dependency_recovery_v4/final_confirmation/final_confirmation_predictions.jsonl'
    rows=[json.loads(line) for line in source.open()];qids={x['qid'] for x in rows};labels={}
    with (root/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl').open() as handle:
        for line in handle:
            row=json.loads(line)
            if row['id'] in qids:labels[row['id']]=row
    details=[];counts=Counter();primary=Counter();suspect_good=0
    for row in rows:
        plans=row['variants']['FULL_V4_UNION']['candidate_plans'][:20]
        exact=[candidate_correct(plan,labels[row['qid']])[0] for plan in plans]
        if not exact or exact[0] or not any(exact):continue
        good_rank=exact.index(True);bad=inspect_plan(row['question'],plans[0],row['trace'])['features']
        good=inspect_plan(row['question'],plans[good_rank],row['trace'])['features']
        checks={
          'query_operator_or_terminal_incomplete':int(bad['query_operation_match']==0 or bad['query_operator_match']==0 or bad['query_terminal_match']==0 or bad['query_full_relation_chain_match']==0),
          'anchor_binding_or_edge_subject_query_mismatch':int(bad['anchor_first_subject_conflict']>0 or bad['first_subject_query_min']<good['first_subject_query_min']),
          'duplicated_comparison_subjects':int(bad['duplicate_comparison_subjects']>0),
          'strict_bridge_identity_conflict':int(bad['strict_bridge_conflict']>0),
          'source_title_alias_overrides_conflict':int(bad['source_alias_overrides_identity_conflict']>0),
          'country_incidental_mention_vs_explicit_attribute':int(bad['edge_country_literal_only_max']>good['edge_country_literal_only_max']),
          'weaker_proposition_support_than_correct_candidate':int(bad['edge_semantic_relation_support_mean']<good['edge_semantic_relation_support_mean']),
          'object_boundary_pollution':int(bad['edge_object_clause_pollution_max']>0),
          'inverse_kinship_direction':int(bad['direction_conflict_count']>0),
          'date_role_conflict':int(bad['edge_date_slot_conflict_max']>0),
        }
        for key,value in checks.items():counts[key]+=value
        first=next((key for key,value in checks.items() if value),'no_decisive_implemented_indicator');primary[first]+=1
        questionable=int(good['anchor_first_subject_conflict']>0 or good['strict_bridge_conflict']>0 or good['direction_conflict_count']>0)
        suspect_good+=questionable
        details.append({'qid':row['qid'],'question':row['question'],'operation':plans[0]['operation']['kind'],
         'correct_candidate_rank_by_frozen_evaluator':good_rank+1,'primary_observed_indicator':first,
         **checks,'bad_first_subjects':'|'.join(b['edges'][0]['subject'] for b in plans[0]['branches'] if b.get('edges')),
         'good_first_subjects':'|'.join(b['edges'][0]['subject'] for b in plans[good_rank]['branches'] if b.get('edges')),
         'evaluator_positive_has_verifier_conflict':questionable,
         'bad_features_json':json.dumps(bad,ensure_ascii=False,sort_keys=True),
         'good_features_json':json.dumps(good,ensure_ascii=False,sort_keys=True),
         'annotation_status':'AUTOMATED_POSTHOC_INDICATORS_NOT_HUMAN_GROUND_TRUTH','runtime_gold_access':0})
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    with (out/'root_cause_selection81.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(details[0]));writer.writeheader();writer.writerows(details)
    summary={'rows':len(details),'overlapping_indicators':dict(counts),'primary_indicator_priority_rule':dict(primary),
             'evaluator_positive_candidates_with_verifier_conflicts':suspect_good,'gold_used_only_posthoc':True,'api_calls':0,'reader_calls':0,
             'status':'AUTOMATED_DIAGNOSTICS_NOT_MANUAL_AUDIT'}
    (out/'root_cause_selection81_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    lines=['# V5：81道可挽回题的结构故障诊断','',
     '本表是冻结预测后的自动诊断，不是人工语义审核；多个指标可以重叠。正确候选仅指旧冻结 evaluator 判为 exact 的候选，未修改其标准。','',
     '| 可观察问题指标 | 题数 |','|---|---:|']
    titles={'query_operator_or_terminal_incomplete':'查询操作/终点/完整关系序列不匹配',
            'anchor_binding_or_edge_subject_query_mismatch':'分支Anchor或实际首边主体与问题实体不一致',
            'duplicated_comparison_subjects':'两个比较分支复用了同一主体',
            'strict_bridge_identity_conflict':'忽略来源标题时存在Bridge身份冲突',
            'source_title_alias_overrides_conflict':'来源标题错误覆盖了实体身份冲突',
            'country_incidental_mention_vs_explicit_attribute':'国家仅被提及而非被断言为所需属性',
            'weaker_proposition_support_than_correct_candidate':'原文谓词支持弱于正确候选',
            'object_boundary_pollution':'关系值带有其他事件/从句',
            'inverse_kinship_direction':'显式亲属方向反转', 'date_role_conflict':'出生/死亡日期角色混淆'}
    lines.extend(f'| {titles[k]} | {v} |' for k,v in counts.items())
    lines.extend(['','关键工程根因是 `bind_entities._alias_title` 可能用共享Source Title覆盖本来冲突的实体身份。例如电影→导演之后错误使用电影本身的国籍，或儿子→父亲之后再次使用儿子的出生日期。V5没有更改冻结V3/V4，而是暴露严格身份、标题覆盖冲突和首边主体绑定特征。','',
     '另一个根因是V4对country原句中的所有国家词保留候选，却未区分出生地、职业地和国籍。例如 “Yana Djin (born ... Georgia) is an American poet” 中 Georgia 与 American 不能等价地支持国籍边。','',
     f'注意：{suspect_good} 个旧evaluator判为正确的候选仍触发严格身份/方向冲突指标，需后续人工核验。旧edge_matches允许主体词面相似度≥0.67，例如不同村庄共享“Altai Krai”可能得到正标签；当前研究不改变评价标准，但应避免将该指标称为逐题人工确认的语义真值。'])
    (out/'selection81_diagnosis.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    return summary

if __name__ == "__main__":
    parser=argparse.ArgumentParser();parser.add_argument('--audit',action='store_true');parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    rows = tests(); print(json.dumps({"tests":rows,"passed":sum(r['passed'] for r in rows),"total":len(rows)},indent=2))
    assert all(r["passed"] for r in rows)
    if args.audit:
        if args.out is None:parser.error('--audit requires --out')
        print(json.dumps(audit_selection81(args.out),ensure_ascii=False,indent=2))
