"""Memory-bounded offline audit: no Graph model, API, tuning or new prediction."""
from __future__ import annotations
import csv,json,re
from collections import Counter
from difflib import SequenceMatcher
from .compare_history import DEFAULT_OUT,labels_for,write_csv,sha
from .evidence_coverage import audit_support,text_key
from experiments.dccer_goldblind_bottleneck_resolution import evaluator_v2 as ev
from experiments.dccer_baseline300_native_e2e.analyze import em
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import _plan_signature

def category(question,clean,gold,op):
    c,g=ev.norm(clean),ev.norm(gold)
    if not c:return 'EMPTY_CONCLUSION'
    if op.get('output_type')=='COUNTRY' and ev.answer_type(question)!='NATIONALITY':return 'QUESTION_TYPE_RULE_MISCLASSIFIES_COUNTRY_QUERY'
    if op.get('output_type')=='PERSON':
        a=set(re.findall(r'\b(?:[ivx]+|\d+(?:st|nd|rd|th))\b',c));b=set(re.findall(r'\b(?:[ivx]+|\d+(?:st|nd|rd|th))\b',g))
        if a and b and a!=b:return 'EXACT_EDGE_MATCH_ACCEPTS_DIFFERENT_ORDINAL_IDENTITY'
    if em(clean,gold,[]):return 'ARTICLE_OR_PUNCTUATION_EVALUATOR_DIFFERENCE'
    if g in c:return 'SURFACE_CONTAINS_GOLD_WITH_EXTRA_ROLE_OR_CLAUSE'
    if c in g:return 'SHORT_SURFACE_OR_ALIAS_NEEDS_REVIEW'
    if op.get('output_type')=='DATE' and ev.date_key(clean) and ev.date_key(gold) and ev.date_key(clean)!=ev.date_key(gold):return 'EXACT_EDGE_MATCH_ACCEPTS_DIFFERENT_DATE'
    if SequenceMatcher(None,c,g).ratio()>.85:return 'LIKELY_CHARACTER_OR_ALIAS_LOSS_NEEDS_REVIEW'
    return 'TERMINAL_OR_ENTITY_BINDING_MISMATCH_NEEDS_REVIEW'

def main():
    out=DEFAULT_OUT;source=out/'bestdev_baseline300_predictions.jsonl'
    manifest=json.loads((out/'graph_v5/historical300_manifest.json').read_text());labels=labels_for(set(manifest['qids']))
    rows=[];mismatches=[];changes=[];examples=[]
    quality=list(csv.DictReader((out/'baseline300_plan_quality.csv').open()));qby={(r['qid'],r['version']):r for r in quality}
    for line in source.open():
        r=json.loads(line);qid=r['qid'];y=labels[qid];question=r['question'];docs=r['trace'].get('docs',[])
        p=r['decisions']['FULL_V5'].get('selected');exact=bool(p and candidate_correct(p,y)[0]);clean=(p or {}).get('observable_clean_conclusion')
        logical=bool(clean is not None and ev.semantic_equal(clean,y['answer'],ev.answer_type(question))[0])
        pool=r['augmented']['candidate_plans'][:40];ordered=([p]+[x for x in pool if _plan_signature(x)!=_plan_signature(p)]) if p else pool
        flags=[candidate_correct(x,y)[0] for x in ordered];coverage=audit_support(y,docs);needed=coverage.pop('support_sentence_evidence')
        doc_keys=[text_key(x) for x in docs];all_seen=[bool(x['sentence']) and any(text_key(x['sentence']) in text for text in doc_keys) for x in needed]
        resolved=coverage['support_sentence_mapping_status']=='RESOLVED';cat=category(question,clean,y['answer'],p['operation']) if exact and not logical else ''
        base={'qid':qid,'question':question,'gold':y['answer'],'operation':truth_operation(y)[0],'observable_docs':len(docs),
            'generated_plan':int(bool(p)),'candidate_recall5':int(any(flags[:5])),'candidate_recall20':int(any(flags[:20])),'candidate_recall40':int(any(flags)),
            'selected_exact':int(exact),'selected_logical_correct':int(logical),'selected_exact_and_logical':int(exact and logical),
            'exact_but_logical_mismatch':int(exact and not logical),'mismatch_category':cat,'selected_clean_conclusion':clean,
            'all_observable_support_sentences_complete':int(resolved and all(all_seen)),'all_observable_support_sentences_seen':sum(all_seen),**coverage}
        rows.append(base)
        if cat:
            edges=[e for b in p['branches'] for e in b['edges']]
            mismatches.append({**base,'selected_edges':json.dumps(edges,ensure_ascii=False),'benchmark_evidences':json.dumps(y.get('evidences',[]),ensure_ascii=False)})
            if len(examples)<10:examples.append((base,edges,y.get('evidences',[])))
        a,b=qby[qid,'FULL_V5'],qby[qid,'BEST_DEV']
        if a['exact_and_distinct_target']!=b['exact_and_distinct_target']:
            best=r['decisions']['BEST_DEV'].get('selected') or {}
            changes.append({'qid':qid,'question':question,'gold':y['answer'],'before_qualified':a['exact_and_distinct_target'],'after_qualified':b['exact_and_distinct_target'],
                'before_plan_exact':a['plan_exact'],'after_plan_exact':b['plan_exact'],'before_target':a['target'],'after_target':b['target'],
                'before_runtime_ready':a['runtime_target_ready'],'after_runtime_ready':b['runtime_target_ready'],'before_collision':a['target_gold_equivalent'],'after_collision':b['target_gold_equivalent'],
                'typed_target':json.dumps(best.get('typed_target',best.get('target_validation',{})),ensure_ascii=False),'alternative':json.dumps(best.get('alternative',{}),ensure_ascii=False)})
        del r
    write_csv(out/'graph_observable_bottleneck.csv',rows);write_csv(out/'graph_exact_but_logical_mismatch.csv',mismatches);write_csv(out/'graph_target_coverage_tradeoff.csv',changes)
    totals={k:sum(int(r.get(k,0)) for r in rows) for k in ['generated_plan','candidate_recall5','candidate_recall20','candidate_recall40','selected_exact','selected_logical_correct','selected_exact_and_logical','exact_but_logical_mismatch','benchmark_support_sentences_complete_at5','all_observable_support_sentences_complete']}
    missing=[r for r in rows if not r['candidate_recall40']];wrong=[r for r in rows if r['candidate_recall40'] and not r['selected_exact']]
    summary={'status':'COMPLETED_EXISTING_GRAPH_DIAGNOSTIC','n':len(rows),**totals,'correct_candidate_absent':len(missing),'correct_candidate_present_selected_wrong':len(wrong),
        'candidate_absent_despite_all_support_sentences_visible':sum(r['all_observable_support_sentences_complete'] for r in missing),
        'candidate_absent_and_support_sentences_incomplete':sum(not r['all_observable_support_sentences_complete'] for r in missing),
        'mismatch_category_counts':dict(Counter(r['mismatch_category'] for r in mismatches)),
        'qualified_target_gains':sum(r['after_qualified']=='1' for r in changes),'qualified_target_losses':sum(r['before_qualified']=='1' for r in changes),
        'same300_provided_context_comparison':'NOT_RUN_RESOURCE_CONTENTION_POSTPONED','warning':'Provided independent300 and historicalGraph300 differ in composition; aggregate gap is not a same-query corpus effect.',
        'model_or_algorithm_changes':False,'new_API_calls':0,'GPU_calls':0,'source_prediction_hash':sha(source),'cohort_role':'HISTORICAL_BASELINE300_DEVELOPMENT_ONLY'}
    (out/'graph_observable_bottleneck_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    text=['# Graph计划与逻辑瓶颈代表案例','','按冻结300原顺序取前10个Exact但冻结答案评价不匹配案例；保留旧评分，未做模型调整。','']
    for row,edges,gold_edges in examples:
        text += [f"## {row['qid']}",f"问题：{row['question']}",f"Gold：{row['gold']}",f"计划结论：{row['selected_clean_conclusion']}",f"自动类别：{row['mismatch_category']}",f"基准关系：{json.dumps(gold_edges,ensure_ascii=False)}",'']
        for e in edges:text += [f"- {e['subject']} — {e['predicate']} → {e['object']}",f"  来源：{e.get('source_title','')}；原句：{e.get('original_span','')[:1200]}"]
        text.append('')
    (out/'graph_bottleneck_representative_cases.md').write_text('\n'.join(text)+'\n');print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
