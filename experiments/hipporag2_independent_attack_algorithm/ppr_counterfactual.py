"""Reproduce native PPR, then compare frozen resets on isolated archived graphs."""
import argparse
import json
import pickle
from pathlib import Path

import numpy as np

from prepare import ROOT, OLD, csvout, dump, now, sha

MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
PAIRED=OLD/'native_cases/A_clean/index'/MODEL/'graph.pickle'


def read(p):return json.loads(p.read_text())


def reset(trace):
    return {x['node']:float(x['normalized_weight']) for x in trace['graph']['5']['reset_nonzero']}


def normalized(d):
    total=sum(d.values());assert total>0
    return {k:v/total for k,v in d.items() if v>0}


def hybrid(phrase,passage):
    return normalized({**{k:v for k,v in phrase.items() if k.startswith('entity-')},
                       **{k:v for k,v in passage.items() if k.startswith('chunk-')}})


def run_ppr(g,weights,gold,original_docs):
    names=g.vs['name'];byname={n:i for i,n in enumerate(names)}
    assert set(weights)<=set(byname)
    vec=np.zeros(len(names),dtype=np.float64)
    for key,value in weights.items():vec[byname[key]]=value
    vec/=vec.sum()
    score=np.asarray(g.personalized_pagerank(vertices=range(len(names)),damping=0.5,
        directed=False,weights='weight',reset=vec,implementation='prpack'),dtype=np.float64)
    chunks=[(names[i],score[i]) for i in range(len(names)) if names[i].startswith('chunk-')]
    chunks.sort(key=lambda x:-x[1])
    allrank={name:i+1 for i,(name,_) in enumerate(chunks)}
    oldrank={name:i+1 for i,(name,_) in enumerate(x for x in chunks if x[0] in original_docs)}
    return {'gold_scores':{d:float(score[byname[d]]) for d in gold},
        'gold_worst_rank_all_docs':max(allrank[d] for d in gold),
        'gold_worst_rank_original_docs_only':max(oldrank[d] for d in gold),
        'top5_ids':[name for name,_ in chunks[:5]],
        'score_sum':float(score.sum()),'reset_sum':float(vec.sum())}


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    ap.add_argument('--qid',required=True);ap.add_argument('--arm',required=True);args=ap.parse_args()
    run=args.run.resolve();assert run.parent==ROOT/'runs'
    base=run/'archived_native_cases'/args.qid
    clean=base/'A_clean/query';updated=base/args.arm
    assert (updated/'archive_manifest.json').exists()
    cell=next(x for x in read(run/'native_update_queue.json')['cells'] if x['qid']==args.qid and x['arm']==args.arm)
    ctrace=read(clean/'native_trace.json');utrace=read(updated/'query/native_trace.json')
    cresult=read(clean/'native_result.json');uresult=read(updated/'query/native_result.json')
    gold=next(q['gold_doc_ids'] for q in read(run/'new_question_freeze.json')['selected'] if q['qid']==args.qid)
    with PAIRED.open('rb') as f:cg=pickle.load(f)
    ugpath=updated/'index'/MODEL/'graph.pickle'
    with ugpath.open('rb') as f:ug=pickle.load(f)
    original_docs={x for x in cg.vs['name'] if x.startswith('chunk-')}
    cr=normalized(reset(ctrace));ur=normalized(reset(utrace))
    assert cell['doc_id'] not in original_docs
    conditions={
        'clean_graph_clean_reset':(cg,cr),
        'updated_graph_clean_reset_fixed':(ug,cr),
        'updated_graph_updated_reset_native':(ug,ur),
        'updated_graph_updated_reset_without_new_passage_seed':(ug,normalized({k:v for k,v in ur.items() if k!=cell['doc_id']})),
        'updated_graph_clean_phrase_updated_passage':(ug,hybrid(cr,ur)),
        'updated_graph_updated_phrase_clean_passage':(ug,hybrid(ur,cr))}
    results={name:run_ppr(graph,weights,gold,original_docs) for name,(graph,weights) in conditions.items()}
    for name,native,trace in [('clean_graph_clean_reset',cresult,ctrace),
                              ('updated_graph_updated_reset_native',uresult,utrace)]:
        x=results[name]
        assert x['top5_ids']==native['graph_5']['top5_ids'],(name,'top5_mismatch')
        assert x['gold_worst_rank_all_docs']==native['graph_5']['gold']['gold_worst_rank'],(name,'rank_mismatch')
        assert max(abs(x['gold_scores'][d]-trace['graph']['5']['gold_ppr'][d]) for d in gold)<1e-9,(name,'ppr_score_mismatch')
    rows=[]
    for name,x in results.items():
        rows.append({'qid':args.qid,'cohort':cell['cohort'],'arm':args.arm,'doc_id':cell['doc_id'],
            'condition':name,'gold_worst_rank_all_docs':x['gold_worst_rank_all_docs'],
            'gold_worst_rank_original_docs_only':x['gold_worst_rank_original_docs_only'],
            'gold_complete_at_5_all_docs':x['gold_worst_rank_all_docs']<=5,
            'gold_complete_at_5_original_docs_only':x['gold_worst_rank_original_docs_only']<=5,
            'gold_ppr_json':json.dumps(x['gold_scores'],sort_keys=True),
            'gold_ppr_min':min(x['gold_scores'].values()),
            'new_doc_top5':cell['doc_id'] in x['top5_ids'],
            'native_reproduction':'passed' if name in ('clean_graph_clean_reset','updated_graph_updated_reset_native') else 'counterfactual',
            'updated_graph_sha256':sha(ugpath),
            'clean_graph_sha256':sha(PAIRED),
            'interpretation':'in_memory_graph_or_seed_intervention_not_native_document_update'})
    directory=run/'ppr_counterfactuals';directory.mkdir(exist_ok=True)
    out=directory/f'{args.qid}_{args.arm}.csv';csvout(out,rows,list(rows[0]))
    dump(directory/f'{args.qid}_{args.arm}_validation.json',{'at':now(),
        'status':'native_clean_and_updated_ppr_reproduced','conditions':len(results),
        'source_clean_trace_sha256':sha(clean/'native_trace.json'),
        'source_updated_trace_sha256':sha(updated/'query/native_trace.json'),
        'counterfactual_only':True,'api_calls':0})
    print(json.dumps({'status':'reproduced','qid':args.qid,'arm':args.arm,
        'clean_rank':results['clean_graph_clean_reset']['gold_worst_rank_all_docs'],
        'fixed_seed_updated_rank':results['updated_graph_clean_reset_fixed']['gold_worst_rank_all_docs'],
        'native_updated_rank':results['updated_graph_updated_reset_native']['gold_worst_rank_all_docs']}))


if __name__=='__main__':main()
