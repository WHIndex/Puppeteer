"""Exact non-Gold Top-K competitor PPR for the two boundary cases."""
import argparse
import json
import pickle
from pathlib import Path

from ppr import ROOT,SOURCE,MODEL,reset,score,rank,outcsv,read


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=ap.parse_args().run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    selected=read(SOURCE/'frozen_question_manifest.json')['selected']
    with (SOURCE/'clean_index'/MODEL/'graph.pickle').open('rb') as f:clean=pickle.load(f)
    oldset=set(clean.vs['name']);results=[]
    for ix,arm in ((0,'C_same_source_distinct_fact'),(3,'B_same_source_same_fact')):
        q=selected[ix];qid=q['qid'];gold=set(q['gold_doc_ids'])
        c=read(SOURCE/'native_cases'/qid/'A_clean/query/native_trace.json')
        u=read(SOURCE/'native_cases'/qid/arm/'query/native_trace.json')
        with (SOURCE/'native_cases'/qid/arm/'index'/MODEL/'graph.pickle').open('rb') as f:updated=pickle.load(f)
        cr=reset(c);ur=reset(u)
        cp={k:v for k,v in cr.items() if k.startswith('entity-')}
        cs={k:v for k,v in cr.items() if k.startswith('chunk-')}
        up={k:v for k,v in ur.items() if k.startswith('entity-')}
        us={k:v for k,v in ur.items() if k.startswith('chunk-')}
        missing=[n for n in ur if n not in oldset]
        synthetic=clean.copy()
        if missing:synthetic.add_vertices(len(missing),attributes={'name':missing})
        states=[('R00',updated,{**cp,**cs},'updated_graph_fixed'),
                ('R10',updated,{**up,**cs},'updated_graph_fixed'),
                ('R01',updated,{**cp,**us},'updated_graph_fixed'),
                ('R11',updated,{**up,**us},'updated_graph_fixed'),
                ('G00',clean,cr,'native_clean'),('G10',updated,cr,'clean_reset_updated_graph'),
                ('G01',synthetic,ur,'synthetic_clean_graph_isolated_new_nodes'),
                ('G11',updated,ur,'native_updated')]
        for name,g,r,label in states:
            p,vec,lookup=score(g,r)
            ordered,ranks,mingold,fifth=rank(g,p,lookup,gold)
            non=[d for d in ordered if d not in gold]
            competing=non[5-len(gold)]
            competitor=float(p[lookup[competing]])
            results.append({'qid':qid,'arm':arm,'condition':name,'state_kind':label,
                'gold_count':len(gold),'weakest_gold_doc_id':min(gold,key=lambda d:p[lookup[d]]),
                'weakest_gold_ppr':mingold,'non_gold_competitor_id':competing,
                'non_gold_competitor_ppr':competitor,
                'gold_minus_non_gold_competitor':mingold-competitor,
                'fifth_ranked_doc_id':ordered[4],'fifth_ranked_ppr':fifth,
                'worst_gold_rank':max(ranks.values()),'gold_complete_at_5':max(ranks.values())<=5,
                'reset_sum':float(vec.sum())})
            print('COMPETITOR',q['order'],name,max(ranks.values()),f'{mingold-competitor:.10f}',flush=True)
    outcsv(run/'ppr_critical_non_gold_competition.csv',results,list(results[0]))

if __name__=='__main__':main()
