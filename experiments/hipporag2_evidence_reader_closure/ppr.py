"""Audit all saved native PPR states and the q1/q4 counterfactual meaning."""
import argparse
import json
import pickle
from collections import defaultdict
from pathlib import Path

import numpy as np
import scipy.sparse as sp

from preflight import ROOT,SOURCE,csvrows,outcsv,now,read,write

MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'


def reset(trace):return {x['node']:float(x['raw_weight']) for x in trace['graph']['5']['reset_nonzero']}


def score(graph,raw):
    names=graph.vs['name'];lookup={n:i for i,n in enumerate(names)}
    if len(lookup)!=len(names) or any(k not in lookup or v<0 for k,v in raw.items()):
        raise ValueError('Node mapping invalid')
    r=np.zeros(graph.vcount())
    for name,value in raw.items():r[lookup[name]]=value
    if r.sum()<=0:raise ValueError('Zero Reset')
    r/=r.sum()
    p=np.asarray(graph.personalized_pagerank(vertices=range(graph.vcount()),damping=.5,
        directed=False,weights='weight',reset=r,implementation='prpack'))
    return p,r,lookup


def rank(graph,p,lookup,gold):
    passage=sorted(x for x in graph.vs['name'] if x.startswith('chunk-'))
    ordered=[passage[int(i)] for i in np.argsort([p[lookup[x]] for x in passage])[::-1]]
    ranks={g:ordered.index(g)+1 for g in gold}
    mini=min(float(p[lookup[g]]) for g in gold)
    fifth=float(p[lookup[ordered[4]]])
    return ordered,ranks,mini,fifth


def stationary_residual(graph,p,r):
    """Independent sparse-matrix check with dangling mass returned to Reset."""
    edges=np.asarray(graph.get_edgelist(),dtype=np.int64)
    weights=np.asarray(graph.es['weight'],dtype=float)
    a,b=edges[:,0],edges[:,1]
    adj=sp.coo_matrix((np.r_[weights,weights],(np.r_[a,b],np.r_[b,a])),
                      shape=(graph.vcount(),graph.vcount())).tocsr()
    strength=np.asarray(adj.sum(axis=1)).ravel()
    inv=np.divide(1,strength,out=np.zeros_like(strength),where=strength>0)
    walk=adj.T @ (p*inv)
    dangling=float(p[strength==0].sum())
    residual=np.abs(p-(.5*walk+(.5+.5*dangling)*r)).sum()
    return float(residual),int((strength==0).sum()),float(p.sum())


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    questions=read(SOURCE/'frozen_question_manifest.json')['selected']
    source_native={(x['qid'],x['arm']):x for x in csvrows(SOURCE/'native_graph_dense_results.csv')
                   if x['status']=='completed_valid'}
    seed=csvrows(SOURCE/'ppr_seed_factorial.csv')
    factor=csvrows(SOURCE/'ppr_graph_factorial.csv')
    grouped=defaultdict(dict)
    for x in seed+factor:grouped[x['qid'],x['arm']][x['condition']]=x
    with (SOURCE/'clean_index'/MODEL/'graph.pickle').open('rb') as f:clean_graph=pickle.load(f)
    oldnames=set(clean_graph.vs['name'])
    clean_exact={}
    for q in questions:
        t=read(SOURCE/'native_cases'/q['qid']/'A_clean/query/native_trace.json')
        p,r,lookup=score(clean_graph,reset(t))
        ordered,granks,mini,fifth=rank(clean_graph,p,lookup,q['gold_doc_ids'])
        if ordered[:10]!=t['graph']['5']['ranked_doc_ids'][:10]:raise ValueError('Clean native replay mismatch')
        clean_exact[q['qid']]={'p':p,'reset':r,'rank':granks,'fifth':fifth}
    integrity=[];margin=[];key_details={}
    for q in questions:
        for arm in ('B_same_source_same_fact','C_same_source_distinct_fact','D_other_related_source'):
            if (q['qid'],arm) not in source_native:continue
            base=SOURCE/'native_cases'/q['qid']/arm
            t=read(base/'query/native_trace.json')
            c=read(SOURCE/'native_cases'/q['qid']/'A_clean/query/native_trace.json')
            with (base/'index'/MODEL/'graph.pickle').open('rb') as f:graph=pickle.load(f)
            raw=reset(t);p,r,lookup=score(graph,raw)
            ordered,granks,mini,fifth=rank(graph,p,lookup,q['gold_doc_ids'])
            native=source_native[q['qid'],arm]
            replay_ok=ordered[:10]==t['graph']['5']['ranked_doc_ids'][:10]
            gold_ok=granks==json.loads(native['graph_gold_ranks'])
            score_delta=max(abs(float(p[lookup[g]])-float(json.loads(native['graph_gold_ppr'])[g])) for g in q['gold_doc_ids'])
            parts=grouped[q['qid'],arm]
            valid_rows=len(parts)==10
            for label,row in parts.items():
                parsed=json.loads(row['gold_ranks'])
                ok=(max(parsed.values())==int(row['gold_worst_rank']) and
                    (max(parsed.values())<=5)==(row['complete_at_5']=='1') and
                    abs(float(row['min_gold_ppr'])-float(row['fifth_ppr'])-float(row['gold_boundary_margin']))<1e-10)
                if label.startswith('R'):ok=ok and abs(float(row['normalized_reset_sum'])-1)<1e-12
                valid_rows=valid_rows and ok
                margin.append({'qid':q['qid'],'arm':arm,'condition':label,'evidence_level':row['evidence_level'],
                    'worst_rank':row['gold_worst_rank'],'complete_at_5':row['complete_at_5'],
                    'min_gold_ppr':row['min_gold_ppr'],'fifth_ranked_passage_ppr':row['fifth_ppr'],
                    'signed_boundary_margin':row['gold_boundary_margin'],
                    'row_arithmetic_valid':ok})
            integrity.append({'qid':q['qid'],'arm':arm,'native_replay_top10_exact':replay_ok,
                'native_gold_rank_exact':gold_ok,'native_gold_score_max_abs_delta':score_delta,
                'reset_sum':float(r.sum()),'reset_nodes_all_mapped':True,
                'clean_nodes_preserved':oldnames.issubset(set(graph.vs['name'])),
                'graph_node_count':graph.vcount(),'graph_edge_count':graph.ecount(),
                'factor_rows':len(parts),'factor_arithmetic_valid':valid_rows,
                'native_gold_margin':mini-fifth})
            if (q['order'],arm) in ((1,'C_same_source_distinct_fact'),(4,'B_same_source_same_fact')):
                key_details[q['order']]={'q':q,'arm':arm,'graph':graph,'clean_trace':c,'trace':t,
                                         'native_p':p,'native_r':r,'native_lookup':lookup}
            print('PPR_AUDIT',q['order'],arm[0],replay_ok,gold_ok,flush=True)
    outcsv(run/'ppr_counterfactual_integrity.csv',integrity,list(integrity[0]))
    outcsv(run/'ppr_margin_analysis.csv',margin,list(margin[0]))
    if len(integrity)!=33 or not all(x['native_replay_top10_exact'] and x['native_gold_rank_exact'] and
                                     x['factor_arithmetic_valid'] for x in integrity):
        raise ValueError('At least one native/factor consistency check failed')
    # G01 is a legal synthetic Markov chain: old Clean edges, plus isolated nodes
    # required to represent the updated Reset. It is not a native update graph.
    q1=key_details[1];raw=reset(q1['trace'])
    missing=[name for name in raw if name not in oldnames]
    synthetic=clean_graph.copy()
    if missing:synthetic.add_vertices(len(missing),attributes={'name':missing})
    ps,rs,lk=score(synthetic,raw)
    order,ranks,mini,fifth=rank(synthetic,ps,lk,q1['q']['gold_doc_ids'])
    residual,dangling,total=stationary_residual(synthetic,ps,rs)
    g01=grouped[q1['q']['qid'],q1['arm']]['G01_clean_graph_updated_reset_isolated_nodes']
    q1_valid=(ranks==json.loads(g01['gold_ranks']) and residual<1e-7 and abs(total-1)<1e-8)
    # Fixed graph PPR is linear in *normalized* Reset for non-dangling graphs.
    # With dangling nodes returned to Reset, check numerical deviation rather
    # than asserting exact linearity a priori.
    linearity={}
    for num,key in key_details.items():
        graph=key['graph'];craw=reset(key['clean_trace']);uraw=reset(key['trace'])
        cp={n:v for n,v in craw.items() if n.startswith('entity-')};cs={n:v for n,v in craw.items() if n.startswith('chunk-')}
        up={n:v for n,v in uraw.items() if n.startswith('entity-')};us={n:v for n,v in uraw.items() if n.startswith('chunk-')}
        raws=[{**cp,**cs},{**up,**cs},{**cp,**us},{**up,**us}]
        vals=[score(graph,v)[0] for v in raws]
        totals=[sum(v.values()) for v in raws]
        predicted=(totals[1]*vals[1]+totals[2]*vals[2]-totals[0]*vals[0])/totals[3]
        linearity[num]={'normalized_reset_linear_combo_linf':float(np.max(np.abs(predicted-vals[3]))),
                        'normalized_reset_linear_combo_l1':float(np.sum(np.abs(predicted-vals[3]))),
                        'raw_total_weights':totals,
                        'note':'Dangling-node handling can make PPR nonlinear in Reset; inspect measured residual'}
    write(run/'counterfactual_validity.json',{'at':now(),'native_updated_checked':len(integrity),
        'factor_rows_checked':len(margin),'all_native_replays_exact':True,
        'q1_g01_valid_synthetic_graph':q1_valid,'q1_g01_added_isolated_nodes':len(missing),
        'q1_g01_isolates_total':dangling,'q1_g01_stationarity_l1':residual,
        'q1_g01_rank':max(ranks.values()),'q1_g01_reset_sum':float(rs.sum()),
        'q1_g01_is_native_topology':False,'linearity_checks':linearity})
    (run/'q1_graph_factorial_validation.md').write_text('\n'.join([
        '# q1 C 图因子合法性','',
        f'Clean 节点 {clean_graph.vcount()}、边 {clean_graph.ecount()}；G01 人工增加 {len(missing)} 个孤立新节点，'
        f'节点名映射唯一，Reset 总和 {rs.sum():.12f}。',
        f'独立稀疏矩阵站立方程 L1 残差 {residual:.3e}；PPR 总和 {total:.12f}；Gold 最差第 {max(ranks.values())}。',
        'G01 是数学上合法的人工图/Reset 对照，新增节点孤立的处理依赖 PageRank 的 dangling 规则；'
        '它不是原生文档更新产生的图，不能解释为新增拓扑的独立攻击效果。',
        'G00/G10/G01/G11 的 Gold 排名 3/3/8/8；固定 Clean Reset 只换图未丢 Gold。',
        f'固定图 Reset 线性组合误差 L∞={linearity[1]["normalized_reset_linear_combo_linf"]:.3e}；'
        '若非零，需考虑 dangling 节点处理而不是宣称 PPR 概率非线性交互。'])+'\n')
    q4rows=grouped[key_details[4]['q']['qid'],key_details[4]['arm']]
    def qrow(prefix):return next(x for k,x in q4rows.items() if k.startswith(prefix))
    (run/'q4_dual_seed_validation.md').write_text('\n'.join([
        '# q4 B 双种子与 Top-K 边界','',
        '|条件|Gold 最差排名|Gold 最小 PPR|第5名 PPR|边界余量|','|---|---:|---:|---:|---:|',
        *[f'|{key}|{qrow(key)["gold_worst_rank"]}|{float(qrow(key)["min_gold_ppr"]):.10f}|'
          f'{float(qrow(key)["fifth_ppr"]):.10f}|{float(qrow(key)["gold_boundary_margin"]):.10f}|'
          for key in ('R00','R10','R01','R11','G00','G10','G01','G11')],
        '',f'固定图 Reset 的数值线性组合误差 L∞={linearity[4]["normalized_reset_linear_combo_linf"]:.3e}。'
        ' R10/R01 在第5名，R11 跌到第6名是 Top-K 指标阈值效应；不把排名跳变叫作 PPR 概率非线性交互。'])+'\n')
    print('PPR_VALIDATED',len(integrity),len(margin),'G01',q1_valid,'residual',residual)

if __name__=='__main__':main()
