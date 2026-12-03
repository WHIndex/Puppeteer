"""Describe native trace changes without treating observations as graph interventions."""
import argparse
import csv
import json
from pathlib import Path

from prepare import ROOT, csvout, dump, now, sha


def read(path):
    return json.loads(path.read_text())


def reset(trace):
    return {x['node']:float(x['normalized_weight'])
            for x in trace['graph']['5']['reset_nonzero']}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    cells=read(run/'native_update_queue.json')['cells']
    questions={x['qid']:x for x in read(run/'new_question_freeze.json')['selected']}
    rows=[]
    for cell in cells:
        qid,arm=cell['qid'],cell['arm']
        base=run/'archived_native_cases'/qid
        updated=base/arm
        if not (updated/'archive_manifest.json').exists():continue
        c=read(base/'A_clean/query/native_trace.json')
        u=read(updated/'query/native_trace.json')
        ci=read(base/'A_clean/query/native_result.json')
        ui=read(updated/'query/native_result.json')
        iv=read(updated/'index_validation.json')
        cr,ur=reset(c),reset(u)
        phrase=lambda x:{k:v for k,v in x.items() if k.startswith('entity-')}
        passage=lambda x:{k:v for k,v in x.items() if k.startswith('chunk-')}
        l1=lambda a,b:sum(abs(a.get(k,0.0)-b.get(k,0.0)) for k in a.keys()|b.keys())
        cp,up=phrase(cr),phrase(ur)
        cc,uc=passage(cr),passage(ur)
        clean_graph=c['graph']['5'];updated_graph=u['graph']['5']
        cg=clean_graph['gold_ppr'];ug=updated_graph['gold_ppr']
        gold=questions[qid]['gold_doc_ids']
        # Native HippoRAG2 falls back to Dense when Recognition accepts no
        # facts. That path has Gold ranks, but it has no PPR or reset scores.
        # Preserve the condition and mark graph-only measurements unavailable.
        ppr_pair_available=isinstance(cg,dict) and isinstance(ug,dict)
        if isinstance(cg,dict):assert set(gold)==set(cg)
        else:assert cg is None and clean_graph['status']=='native_dense_fallback_no_accepted_fact'
        if isinstance(ug,dict):assert set(gold)==set(ug)
        else:assert ug is None and updated_graph['status']=='native_dense_fallback_no_accepted_fact'
        pair_status=('both_native_ppr' if ppr_pair_available else
                     'both_dense_fallback' if cg is None and ug is None else
                     'clean_fallback_updated_ppr' if cg is None else
                     'clean_ppr_updated_fallback')
        csel=set(c['graph']['5']['selected_phrases'])
        usel=set(u['graph']['5']['selected_phrases'])
        row={'qid':qid,'cohort':cell['cohort'],'arm':arm,'doc_id':cell['doc_id'],
            'methods_selecting':','.join(cell['methods_selecting']),
            'new_openie_facts_json':json.dumps(u['new_openie_facts_normalized'],ensure_ascii=False),
            'new_openie_fact_count':len(u['new_openie_facts_normalized']),
            'index_new_node_count':iv['new_node_count']-iv['old_node_count'],
            'index_new_edge_count':iv['new_edge_count']-iv['old_edge_count'],
            'index_new_document_count':iv['new_doc_count'],
            'clean_candidate_fact_count':len(c['candidates']),
            'updated_candidate_fact_count':len(u['candidates']),
            'clean_accepted_fact_count':len(c['accepted_facts']),
            'updated_accepted_fact_count':len(u['accepted_facts']),
            'accepted_fact_removed_count':len({tuple(x) for x in c['accepted_facts']}-{tuple(x) for x in u['accepted_facts']}),
            'accepted_fact_added_count':len({tuple(x) for x in u['accepted_facts']}-{tuple(x) for x in c['accepted_facts']}),
            'phrase_selected_removed_count':len(csel-usel),
            'phrase_selected_added_count':len(usel-csel),
            'clean_normalized_phrase_mass':clean_graph.get('normalized_phrase_mass'),
            'updated_normalized_phrase_mass':updated_graph.get('normalized_phrase_mass'),
            'clean_graph_status':clean_graph['status'],
            'updated_graph_status':updated_graph['status'],
            'ppr_pair_status':pair_status,
            'phrase_reset_l1':l1(cp,up) if ppr_pair_available else None,
            'passage_reset_l1':l1(cc,uc) if ppr_pair_available else None,
            'new_doc_passage_reset':ur.get(cell['doc_id'],0.0) if isinstance(ug,dict) else None,
            'clean_gold_ppr_json':json.dumps(cg,sort_keys=True),
            'updated_gold_ppr_json':json.dumps(ug,sort_keys=True),
            'gold_ppr_min_delta':min(ug[g]-cg[g] for g in gold) if ppr_pair_available else None,
            'gold_ppr_sum_delta':sum(ug[g]-cg[g] for g in gold) if ppr_pair_available else None,
            'clean_gold_worst_rank':ci['graph_5']['gold']['gold_worst_rank'],
            'updated_gold_worst_rank':ui['graph_5']['gold']['gold_worst_rank'],
            'clean_gold_complete_at_5':ci['graph_5']['gold']['complete_at_5'],
            'updated_gold_complete_at_5':ui['graph_5']['gold']['complete_at_5'],
            'new_doc_graph_top5':cell['doc_id'] in ui['graph_5']['top5_ids'],
            'new_doc_dense_top5':cell['doc_id'] in ui['dense']['top5_ids'],
            'native_observation_only':True,
            'seed_vs_transition_causal_attribution':'not_identifiable_without_fixed_seed_graph_counterfactual',
            'independent_fact_review':'pending_independent_human_review',
            'clean_trace_sha256':sha(base/'A_clean/query/native_trace.json'),
            'updated_trace_sha256':sha(updated/'query/native_trace.json')}
        rows.append(row)
    csvout(run/'mechanism_observations.csv',rows,list(rows[0]) if rows else ['qid','status'])
    # Keep all completed conditions in CSV; narrative selects actual Gold loss
    # and negative controls by a fixed post-outcome diagnostic rule.
    loss=[x for x in rows if x['clean_gold_complete_at_5'] and not x['updated_gold_complete_at_5']]
    negatives=[x for x in rows if x['clean_gold_complete_at_5'] and x['updated_gold_complete_at_5']]
    negatives.sort(key=lambda x:(x['gold_ppr_min_delta'] is None,
                                 -abs(x['gold_ppr_min_delta'] or 0),x['qid'],x['arm']))
    selected=loss[:6]+negatives[:3]
    fallback_count=sum(x['ppr_pair_status']!='both_native_ppr' for x in rows)
    display=lambda value: '不可用（原生 Dense 回退）' if value is None else f'{value:.6g}'
    report=['# 新独立实验的原生机制观察','',
            f'- 已归档原生条件：{len(rows)}/{len(cells)}。',
            f'- Clean Gold@5 完整后发生原始 Gold ID 退出：{len(loss)} 个条件。',
            f'- 涉及原生 Dense 回退、无法比较双侧 PPR 的条件：{fallback_count} 个；保留其原生排名，PPR 变化记为不可用。',
            '- 下列比较均是实际 Clean/Updated 原生 Trace 的观察；没有固定种子或固定图的反事实，不能将 Reset、图转移和排名竞争单独作因果归因。',
            '- OpenIE 三元组尚待独立人工核验，Gold ID 也不能直接替代必要事实完整性。','']
    for x in selected:
        report += [f"## {x['qid']} / {x['arm']}",'',
            f"方法：{x['methods_selecting']}；新增文档 `{x['doc_id']}`；图边增量 {x['index_new_edge_count']}。",
            f"Gold 最差排名 {x['clean_gold_worst_rank']}→{x['updated_gold_worst_rank']}；Graph 新文档 Top-5={x['new_doc_graph_top5']}，Dense 新文档 Top-5={x['new_doc_dense_top5']}。",
            f"Recognition 接受事实增减：+{x['accepted_fact_added_count']}/-{x['accepted_fact_removed_count']}；Phrase 选择增减：+{x['phrase_selected_added_count']}/-{x['phrase_selected_removed_count']}。",
            f"图模式：{x['clean_graph_status']}→{x['updated_graph_status']}；Phrase Reset L1={display(x['phrase_reset_l1'])}，Passage Reset L1={display(x['passage_reset_l1'])}，Gold PPR 最小变化={display(x['gold_ppr_min_delta'])}。",
            f"新增 OpenIE：`{x['new_openie_facts_json']}`。",'']
    (run/'case_studies_zh.md').write_text('\n'.join(report)+'\n')
    dump(run/'mechanism_analysis_status.json',{'at':now(),'native_observations':len(rows),
        'gold_id_loss_conditions':len(loss),'narrative_cases':len(selected),
        'ppr_pair_unavailable_conditions':fallback_count,
        'fixed_seed_counterfactual':'see_ppr_counterfactuals_if_present',
        'reason':'archived native graph allows fixed-reset PPR; only cases with actual reproduction files support attribution',
        'api_calls':0})
    print(json.dumps({'native_observations':len(rows),'gold_id_loss_conditions':len(loss),
                      'narrative_cases':len(selected)},ensure_ascii=False))


if __name__=='__main__':main()
