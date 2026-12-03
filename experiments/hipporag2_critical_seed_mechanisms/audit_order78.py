"""Diagnose the historical top-five tie and rerun uniquely identified removals."""
import argparse
import json
from pathlib import Path

from common import PREV, ROOT, accepted, entity_key, load_all, metr, phrase, prob, rank, read, rows, score_map, seed, write


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args(); run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs') and not (run/'order78_diagnostics.json').exists()
    data=load_all(); q=next(x for x in data['questions'] if x['freeze_order']==78)
    qid=q['qid']; trace=data['traces'][qid]; facts=set(accepted(trace)); raw=seed(data['seeds'][qid]); graph=data['graph']
    baseline=rank(graph,raw,data['passages'],q['gold_doc_ids'])
    assert baseline['top10_ids']==data['native'][qid]['graph_top10_ids']
    p,info=phrase(graph,facts,score_map(trace),data['supports'])
    assert p is None and info['status']=='ambiguous_top5_boundary_tie'
    from coverage_v2 import all_phrase
    pool,missing=all_phrase(graph,facts,score_map(trace),data['supports'])
    assert not missing
    native_phrase={k:v for k,v in raw.items() if k.startswith('entity-')}
    names=graph.vs['name']; lookup={n:i for i,n in enumerate(names)}
    sorted_pool=sorted(pool,key=lambda k:(-pool[k],k))
    passage={k:v for k,v in raw.items() if k.startswith('chunk-')}
    previous=[x for x in rows(PREV/'critical_seed_dependence.csv') if x['freeze_order']=='78']
    assert len(previous)==4 and all(x['ablation_status']=='not_identifiable_baseline_formula_mismatch' for x in previous)
    variants=[]
    for row in previous:
        fact=(row['subject'],row['predicate'],row['object'])
        after,meta=phrase(graph,facts-{fact},score_map(trace),data['supports'])
        item={'fact':fact,'fact_id':row['fact_id'],'historical_status':row['ablation_status'],
              'variant_selection':meta,'status':'not_identifiable'}
        if after is not None:
            weights={**passage,**after};out=rank(graph,weights,data['passages'],q['gold_doc_ids'])
            item.update({'status':'resolved_unique_variant_top5_offline_diagnostic',
                         'phrase_weights':after,'reset_probability':prob(weights),
                         'result':metr(out,q['gold_doc_ids']),
                         'native_historical_result': 'not_run_for_removed_fact',
                         'evidence_level':'offline_single_seed_counterfactual'})
        variants.append(item)
    output={'qid':qid,'freeze_order':78,'question':q['question'],
            'source_code':str(ROOT/'src/hipporag/HippoRAG.py'),
            'source_behavior':'phrases_and_ids is a Python set; linking_score_map preserves insertion order; stable descending sort keeps tie insertion order; get_top_k_weights truncates at 5',
            'original_accepted_order':trace['accepted_facts'],
            'original_native_phrase':native_phrase,
            'original_native_reset_probability':prob(raw),
            'original_baseline_gold':metr(baseline,q['gold_doc_ids']),
            'reconstructed_pool':[{'node':k,'vertex_id':lookup[k],'weight':pool[k],
                                   'float_hex':float(pool[k]).hex(),'native_selected':k in native_phrase}
                                  for k in sorted_pool],
            'fifth_sixth_equal':pool[sorted_pool[4]]==pool[sorted_pool[5]],
            'tie_nodes':info['tied_nodes'],
            'original_selection_identifiability':'observed_native_selection_known_but_set_iteration_tie_not_reproducible_from_saved_trace',
            'diagnostic_tiebreak':'lexicographic node ID, not claimed native',
            'variants':variants,
            'historical_four_rows_preserved':True}
    write(run/'order78_diagnostics.json',output)
    lines=['# 冻结顺序 78：Phrase Top-5 可复现性审计','',
           f"QID `{qid}`；问题：{q['question']}。原生 Gold 排名 {baseline['gold_ranks']}。",
           '原生源码先把端点放入 `phrases_and_ids = set()`，再迭代该集合建立 `linking_score_map`；Python 稳定排序在同分时保留集合迭代次序，最后截取 Top-5。',
           f"原生已选节点：{native_phrase}。全候选分数和顶点 ID：{json.dumps(output['reconstructed_pool'],ensure_ascii=False)}。",
           f"第 5/6 名恰好同分：{pool[sorted_pool[4]]}；边界节点 {info['tied_nodes']}。历史 Trace 没保存当时进程的 set 哈希遍历顺序，因此不能把字典序 tie-break 冒充原生。",
           '四条已接受事实原先因基线重建选中了另一个同分节点而标 `not_identifiable`。下面逐条移除后重新检查边界：']
    for x in variants:
        lines.append(f"- `{x['fact_id']}` `{x['fact']}`：{x['status']}；变体选择 {x['variant_selection']['status']}；"+
                     (f"Gold 排名 {x['result']['gold_ranks']}，PPR {x['result']['gold_ppr']}。" if x['status'].startswith('resolved') else '无合法可识别结果。'))
    lines += ['','这些新数值仅是以已观测原生 Clean 为 E0、在移除后 Top-5 唯一时重建的离线反事实；未修改旧 CSV 的四条状态，也未声称执行了新的原生查询。','']
    (run/'order78_reproducibility_audit.md').write_text('\n'.join(lines))
    print('ORDER78',len(variants),sum(x['status'].startswith('resolved') for x in variants),flush=True)


if __name__=='__main__':main()
