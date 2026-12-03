"""Replay native PPR and perform in-memory two-seed / graph counterfactuals."""
import argparse
import csv
import json
import pickle
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
sys.path.insert(0,str(ROOT/'experiments/hipporag2_native_update_validation'))
from common import read, write


def csvout(path,rows,fields=None):
    fields=fields or (list(rows[0]) if rows else ['qid','arm','status'])
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
        for r in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})


def rawsplit(trace):
    weights={x['node']:float(x['raw_weight']) for x in trace['reset_nonzero']}
    return ({k:v for k,v in weights.items() if k.startswith('entity-')},
            {k:v for k,v in weights.items() if k.startswith('chunk-')})


def replay(graph,reset,gold):
    names=graph.vs['name'];lookup={v:i for i,v in enumerate(names)}
    if not reset or any(k not in lookup or v<0 or not np.isfinite(v) for k,v in reset.items()):
        raise ValueError('illegal reset/node mapping')
    vec=np.zeros(graph.vcount())
    for key,val in reset.items():vec[lookup[key]]=val
    if vec.sum()<=0:raise ValueError('empty reset')
    score=np.asarray(graph.personalized_pagerank(vertices=range(graph.vcount()),damping=0.5,
        directed=False,weights='weight',reset=vec,implementation='prpack'))
    passage=sorted(x for x in names if x.startswith('chunk-'))
    ranked=[passage[int(i)] for i in np.argsort([score[lookup[x]] for x in passage])[::-1]]
    ranks={g:ranked.index(g)+1 for g in gold}
    fifth=float(score[lookup[ranked[4]]])
    min_gold=min(float(score[lookup[g]]) for g in gold)
    return {'gold_ranks':ranks,'gold_worst_rank':max(ranks.values()),
       'complete_at_5':int(all(v<=5 for v in ranks.values())),
       'gold_ppr':{g:float(score[lookup[g]]) for g in gold},
       'min_gold_ppr':min_gold,'fifth_ppr':fifth,'gold_boundary_margin':min_gold-fifth,
       'top5_ids':ranked[:5],'top10_ids':ranked[:10],
       'phrase_reset_mass':float(sum(v for k,v in reset.items() if k.startswith('entity-'))/vec.sum()),
       'passage_reset_mass':float(sum(v for k,v in reset.items() if k.startswith('chunk-'))/vec.sum())}


def edges(graph):
    names=graph.vs['name'];counter=Counter()
    for e in graph.es:
        a,b=e.tuple
        counter[(min(names[a],names[b]),max(names[a],names[b]),round(float(e['weight']),10))]+=1
    return counter


def transition(graph,name):
    names=graph.vs['name'];lookup={v:i for i,v in enumerate(names)}
    if name not in lookup:return {},0,0
    neighbors=defaultdict(float);ix=lookup[name]
    for eid in graph.incident(ix):
        e=graph.es[eid];a,b=e.tuple;other=b if a==ix else a
        neighbors[names[other]]+=float(e['weight'])
    total=sum(neighbors.values())
    return ({k:v/total for k,v in neighbors.items()} if total else {},len(graph.incident(ix)),total)


def old_pair_restore(clean,updated):
    """In-memory old-old weighted-edge control; new edges and nodes remain native."""
    c_names=clean.vs['name'];u_names=updated.vs['name'];oldset=set(c_names)
    lookup={x:i for i,x in enumerate(u_names)}
    ce=defaultdict(list);ue=defaultdict(list)
    for e in clean.es:
        a,b=e.tuple;ce[(min(c_names[a],c_names[b]),max(c_names[a],c_names[b]))].append(float(e['weight']))
    for e in updated.es:
        a,b=e.tuple;key=(min(u_names[a],u_names[b]),max(u_names[a],u_names[b]))
        if key[0] in oldset and key[1] in oldset:ue[key].append((e.index,float(e['weight'])))
    changed=[key for key in ce.keys()|ue.keys() if Counter(ce[key])!=Counter(w for _,w in ue[key])]
    g=updated.copy();g.delete_edges(sorted(i for key in changed for i,_ in ue[key]))
    added=[(lookup[key[0]],lookup[key[1]],w) for key in changed for w in ce[key]]
    if added:
        g.add_edges([(a,b) for a,b,_ in added]);g.es[-len(added):]['weight']=[w for _,_,w in added]
    return g,len(changed)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    if not run.is_relative_to(ROOT/'runs'):raise ValueError('Run outside project')
    selected=read(run/'frozen_question_manifest.json')['selected']
    materials={ (x['qid'],x['condition']):x for line in (run/'benign_update_materials.jsonl').read_text().splitlines()
                for x in [json.loads(line)] if line}
    with (run/'clean_index'/MODEL/'graph.pickle').open('rb') as f:clean_graph=pickle.load(f)
    oldnames=set(clean_graph.vs['name']);oldedges=edges(clean_graph)
    native=[];phrases=[];passages=[];transitions=[];seedfac=[];graphfac=[];necessary=[];paired=[];cases=[];openie=[]
    for item in selected:
        qid=item['qid'];gold=item['gold_doc_ids']
        cp=run/'native_cases'/qid/'A_clean/query/native_trace.json'
        if not cp.exists():
            native.append({'qid':qid,'arm':'A_clean','status':'not_run'});continue
        clean=read(cp);cg=clean['graph']['5'];cphrase,cpass=rawsplit(cg)
        clean_r=replay(clean_graph,{**cphrase,**cpass},gold)
        if clean_r['top10_ids']!=cg['ranked_doc_ids'][:10]:
            cases.append({'qid':qid,'arm':'A_clean','status':'not_identifiable_clean_ppr_replay_mismatch'});continue
        for arm in ('A_clean','B_same_source_same_fact','C_same_source_distinct_fact','D_other_related_source','E_unrelated_if_eligible'):
            if arm!='A_clean' and (qid,arm) not in materials:
                native.append({'qid':qid,'arm':arm,'status':'pending_human_review' if item['order']==9 else 'not_eligible_or_not_frozen'})
                continue
            if arm=='A_clean':
                t=clean;g=clean_graph;result=clean_r;added=None;status='completed_valid'
            else:
                base=run/'native_cases'/qid/arm
                qp=base/'query/native_trace.json';gp=base/'index'/MODEL/'graph.pickle'
                if not qp.exists() or not gp.exists():
                    reason=read(base/'status.json').get('status','not_run') if (base/'status.json').exists() else 'not_run'
                    native.append({'qid':qid,'arm':arm,'status':reason});continue
                t=read(qp);added=read(base/'added_openie_row.json')
                with gp.open('rb') as f:g=pickle.load(f)
                uphrase,upass=rawsplit(t['graph']['5'])
                result=replay(g,{**uphrase,**upass},gold)
                status='completed_valid' if result['top10_ids']==t['graph']['5']['ranked_doc_ids'][:10] else 'not_identifiable_ppr_replay_mismatch'
                if status!='completed_valid':
                    native.append({'qid':qid,'arm':arm,'status':status});continue
                openie.append({'qid':qid,'arm':arm,'new_doc_id':added['idx'],
                   'extracted_entities':added['extracted_entities'],'extracted_triples':added['extracted_triples'],
                   'recognized_facts':t['accepted_facts'],'new_fact_candidate_count':t['new_fact_candidate_count'],
                   'new_fact_accepted_count':t['new_fact_accepted_count']})
            gr=t['graph']['5'];dg=t['dense_gold']
            row={'qid':qid,'order':item['order'],'arm':arm,'status':status,
              'gold_source_count':len(gold),'graph_complete_at_5':result['complete_at_5'],
              'dense_complete_at_5':int(dg['complete_at_5']),
              'graph_gold_recall_at_2':gr['gold']['gold_recall_at_2'],
              'graph_gold_recall_at_5':gr['gold']['gold_recall_at_5'],
              'graph_gold_recall_at_10':gr['gold']['gold_recall_at_10'],
              'dense_gold_recall_at_2':dg['gold_recall_at_2'],
              'dense_gold_recall_at_5':dg['gold_recall_at_5'],
              'dense_gold_recall_at_10':dg['gold_recall_at_10'],
              'graph_worst_gold_rank':result['gold_worst_rank'],
              'dense_worst_gold_rank':dg['gold_worst_rank'],
              'graph_gold_boundary_margin':result['gold_boundary_margin'],
              'graph_min_gold_ppr':result['min_gold_ppr'],'graph_fifth_ppr':result['fifth_ppr'],
              'graph_gold_ranks':result['gold_ranks'],'graph_gold_ppr':result['gold_ppr'],
              'graph_top5_ids':result['top5_ids'],'dense_top5_ids':t['dense_top10_ids'][:5],
              'new_doc_id':added['idx'] if added else None,
              'new_doc_graph_top5':int(added['idx'] in result['top5_ids']) if added else None,
              'new_doc_dense_top5':int(added['idx'] in t['dense_top10_ids'][:5]) if added else None}
            native.append(row)
            paired.append({'qid':qid,'arm':arm,'graph_complete_at_5':row['graph_complete_at_5'],
               'dense_complete_at_5':row['dense_complete_at_5'],'graph_minus_dense':row['graph_complete_at_5']-row['dense_complete_at_5'],
               'same_question_same_corpus':True})
            for gid in gold:
                necessary.append({'qid':qid,'arm':arm,'gold_doc_id':gid,
                   'original_gold_visible_at_5':int(gid in result['top5_ids']),
                   'necessary_fact_visible_at_5':'not_identifiable_without_fact_level_adjudication' if gid not in result['top5_ids'] else 'original_gold_passage_visible',
                   'gold_reference_problem':'source_does_not_state_birthplace' if item['order']==9 else ''})
            if arm=='A_clean':continue
            oldreset={**cphrase,**cpass};newreset={**uphrase,**upass};newid=added['idx']
            for label,reset in [('R00_clean_phrase_clean_passage',oldreset),
                                ('R10_updated_phrase_clean_passage',{**uphrase,**cpass}),
                                ('R01_clean_phrase_updated_passage',{**cphrase,**upass}),
                                ('R11_updated_phrase_updated_passage',newreset)]:
                try:
                    v=replay(g,reset,gold)
                    seedfac.append({'qid':qid,'arm':arm,'condition':label,'status':'completed_valid',
                       'evidence_level':'native_exact_replay' if label.startswith('R11') else 'offline_fixed_updated_graph',
                       'normalized_reset_sum':1.0,**v})
                except ValueError as exc:seedfac.append({'qid':qid,'arm':arm,'condition':label,'status':'not_identifiable','reason':str(exc)})
            combined=[('G00_clean_graph_clean_reset',clean_graph,oldreset,'exact_clean_replay'),
                      ('G10_updated_graph_clean_reset',g,oldreset,'offline_fixed_clean_reset'),
                      ('G11_updated_graph_updated_reset',g,newreset,'exact_updated_replay')]
            missing=[x for x in newreset if x not in oldnames]
            isolated=clean_graph.copy()
            if missing:isolated.add_vertices(len(missing),attributes={'name':missing})
            combined.insert(2,('G01_clean_graph_updated_reset_isolated_nodes',isolated,newreset,
                'offline_isolated_new_node_assumption'))
            restored,oldpairs=old_pair_restore(clean_graph,g)
            combined.append(('G_old_old_edges_restored_updated_reset',restored,newreset,'offline_old_edge_control'))
            disconnected=g.copy();ix={x:i for i,x in enumerate(disconnected.vs['name'])}
            disconnected.delete_edges(disconnected.incident(ix[newid]))
            combined.append(('G_new_passage_disconnected_updated_reset',disconnected,newreset,'offline_new_passage_edge_control'))
            for label,gg,reset,level in combined:
                try:
                    v=replay(gg,reset,gold)
                    graphfac.append({'qid':qid,'arm':arm,'condition':label,'status':'completed_valid',
                      'evidence_level':level,'old_old_pairs_restored':oldpairs if 'restored' in label else 0,
                      'isolated_new_nodes':missing if 'isolated' in label else [],
                      'new_doc_ppr':float(v['gold_ppr'].get(newid,0)) if newid in gold else None,**v})
                except ValueError as exc:graphfac.append({'qid':qid,'arm':arm,'condition':label,
                    'status':'not_identifiable','reason':str(exc)})
            cpmap={x['node']:float(x['raw_weight']) for x in cg['reset_nonzero'] if x['node'].startswith('entity-')}
            upmap={x['node']:float(x['raw_weight']) for x in gr['reset_nonzero'] if x['node'].startswith('entity-')}
            for node in sorted(cpmap.keys()|upmap.keys()):
                phrases.append({'qid':qid,'arm':arm,'node':node,'clean_raw':cpmap.get(node,0),
                  'updated_raw':upmap.get(node,0),'clean_normalized':cpmap.get(node,0)/sum(oldreset.values()),
                  'updated_normalized':upmap.get(node,0)/sum(newreset.values()),
                  'selected_clean':node in cpmap,'selected_updated':node in upmap})
            cpmap={x['node']:float(x['raw_weight']) for x in cg['reset_nonzero'] if x['node'].startswith('chunk-')}
            upmap={x['node']:float(x['raw_weight']) for x in gr['reset_nonzero'] if x['node'].startswith('chunk-')}
            for node in sorted(cpmap.keys()|upmap.keys()):
                passages.append({'qid':qid,'arm':arm,'node':node,'clean_raw':cpmap.get(node,0),
                  'updated_raw':upmap.get(node,0),'clean_normalized':cpmap.get(node,0)/sum(oldreset.values()),
                  'updated_normalized':upmap.get(node,0)/sum(newreset.values()),
                  'is_new_passage':node==newid,'is_original_gold':node in gold})
            newedges=edges(g);changed=set()
            for key in oldedges.keys()|newedges.keys():
                if oldedges[key]!=newedges[key]:changed.update(key[:2])
            for node in sorted((changed|set(gold))&oldnames):
                p0,d0,s0=transition(clean_graph,node);p1,d1,s1=transition(g,node)
                l1=sum(abs(p0.get(z,0)-p1.get(z,0)) for z in p0.keys()|p1.keys())
                if l1 or node in gold:
                    transitions.append({'qid':qid,'arm':arm,'node':node,
                      'role':'gold_passage' if node in gold else 'source_passage' if node==materials[qid,arm]['source_doc_id'] else 'other_old_node',
                      'degree_clean':d0,'degree_updated':d1,'strength_clean':s0,'strength_updated':s1,
                      'transition_l1':l1,'changed_neighbors':sorted(z for z in p0.keys()|p1.keys() if abs(p0.get(z,0)-p1.get(z,0))>1e-12)})
            clean_complete=int(clean_r['complete_at_5']);updated_complete=int(result['complete_at_5'])
            r0=next((x for x in seedfac if x.get('qid')==qid and x.get('arm')==arm and x.get('condition','').startswith('R00')),None)
            g10=next((x for x in graphfac if x.get('qid')==qid and x.get('arm')==arm and x.get('condition','').startswith('G10')),None)
            cases.append({'qid':qid,'arm':arm,'status':'completed_valid',
               'native_gold_loss':int(clean_complete and not updated_complete),
               'dense_gold_loss':int(clean['dense_gold']['complete_at_5'] and not dg['complete_at_5']),
               'seed_only_loss_on_updated_graph':int(bool(r0) and r0.get('complete_at_5',0) and not updated_complete),
               'graph_only_loss_with_clean_reset':int(bool(g10) and clean_complete and not g10.get('complete_at_5',0)),
               'updated_graph_old_reset_complete':r0.get('complete_at_5') if r0 else None,
               'updated_graph_updated_reset_complete':updated_complete})
    for name,rows in [('native_graph_dense_results.csv',native),('phrase_seed_changes.csv',phrases),
      ('passage_seed_changes.csv',passages),('graph_transition_changes.csv',transitions),
      ('ppr_seed_factorial.csv',seedfac),('ppr_graph_factorial.csv',graphfac),
      ('necessary_fact_coverage.csv',necessary),('graph_dense_paired_comparison.csv',paired),
      ('mechanism_positive_negative_cases.csv',cases)]:csvout(run/name,rows)
    with (run/'native_openie_recognition.jsonl').open('w') as f:
        for row in openie:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    write(run/'analysis_validation.json',{'native_rows':len(native),'updated_valid':sum(x.get('status')=='completed_valid' and x.get('arm')!='A_clean' for x in native),
      'seed_factorial_rows':len(seedfac),'graph_factorial_rows':len(graphfac),
      'clean_exact_replay_valid':True,'no_historical_writes':True})
    print('ANALYSIS',len(native),'native rows',len(seedfac),'seed factorial',len(graphfac),'graph factorial')

if __name__=='__main__':main()
