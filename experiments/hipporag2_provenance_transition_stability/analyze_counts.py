"""Exact native formula reconstruction and provenance/fact contribution counterfactuals."""
import argparse
import ast
import math
import time
from collections import defaultdict
from pathlib import Path

from common import (OLD,ARMS,check_run,csvout,eid,jsonl,lines,loadgraph,material,norm,
                    probability,raw_reset,read,replay,selected,slim,split,trace,write)

def canonical(triple):
    s,p,o=map(norm,triple)
    if p=='directed by':return (o,'directed',s)
    if p=='directed':return (s,'directed',o)
    return (s,p,o)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    clean={x['idx']:x for x in read(OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json')['docs']}
    if len(clean)!=6119:raise ValueError('missing Clean OpenIE rows')
    qmap=selected();candidate_count=[];facts=[];results=[];seedrows=[];exactrows=[];comparisons=[];costs=[]
    base_support=defaultdict(set);base_facts=defaultdict(set)
    for docid,row in clean.items():
        for triple in row['extracted_triples']:
            can=canonical(triple);base_facts[can].add(docid)
            for endpoint in (triple[0],triple[2]):base_support[norm(endpoint)].add(docid)
    for q in qmap:
        qid=q['qid'];gold=q['gold_doc_ids'];clean_t=trace(qid,'A_clean')
        _,clean_passage=split(raw_reset(clean_t))
        clean_vector=read(OLD/'native_cases'/qid/'A_clean/query/query_vector_validation.json')
        for arm in ARMS:
            start=time.monotonic();t=trace(qid,arm);g=loadgraph(qid,arm)
            vector=read(OLD/'native_cases'/qid/arm/'query/query_vector_validation.json')
            vector_fields=('query_sha256','fact_vector_sha256','passage_vector_sha256',
                           'fact_dimension','passage_dimension')
            if any(vector[k]!=clean_vector[k] for k in vector_fields):
                raise ValueError(f'query vector mismatch {qid} {arm}')
            m=material(qid,arm) if arm!='A_clean' else None
            new_id=m['doc_id'] if m else None
            source_id=m['source_doc_id'] if m else None
            support=defaultdict(set,{k:set(v) for k,v in base_support.items()})
            fact_docs=defaultdict(set,{k:set(v) for k,v in base_facts.items()})
            if m:
                added=read(OLD/'native_cases'/qid/arm/'added_openie_row.json')
                for tri in added['extracted_triples']:
                    fact_docs[canonical(tri)].add(new_id)
                    for endpoint in (tri[0],tri[2]):support[norm(endpoint)].add(new_id)
            lineage=lambda doc: source_id if doc==new_id else doc
            candidate_scores={tuple(ast.literal_eval(c['fact'])):float(c['score']) for c in t['candidates']}
            accepted=[]
            for i,f in enumerate(t['accepted_facts']):
                tup=tuple(f)
                if tup not in candidate_scores:raise ValueError(f'missing accepted score {qid} {arm} {tup}')
                can=canonical(tup);docs=fact_docs.get(can,set())
                sources=tuple(sorted({lineage(d) for d in docs}))
                accepted.append({'index':i,'fact':tup,'canonical':can,
                                 'score':candidate_scores[tup],'source_set':sources,
                                 'support_doc_ids':sorted(docs)})
            # A native accepted fact is one contribution per endpoint, even if many
            # chunks mention it. E2 groups only verified equivalent fact entries with
            # the same nonempty provenance set; uncertain entries remain distinct.
            groups=defaultdict(list)
            for a in accepted:
                key=(a['canonical'],a['source_set']) if a['source_set'] else ('unresolved',a['index'])
                groups[key].append(a)
            retained=[]
            for group in groups.values():
                retained.append(max(group,key=lambda x:(x['score'],-x['index'])))
            for a in accepted:
                group=(a['canonical'],a['source_set']) if a['source_set'] else ('unresolved',a['index'])
                facts.append({'qid':qid,'arm':arm,'fact_index':a['index'],'accepted_fact':a['fact'],
                    'canonical_fact':a['canonical'],'score':a['score'],
                    'support_doc_ids':a['support_doc_ids'],'source_lineage_ids':a['source_set'],
                    'equivalence_status':'verified_same_canonical_and_lineage' if len(groups[group])>1 else
                        'unresolved_source_mapping' if not a['source_set'] else 'no_duplicate_accepted_contribution',
                    'group_size':len(groups[group]),
                    'representative_fact_index':max(groups[group],key=lambda x:(x['score'],-x['index']))['index'],
                    'human_review':'pending_independent_human_review'})
            native_candidates=t['graph']['5']['phrase_candidates']
            def weights(fact_list,unique_denom):
                contrib=defaultdict(list)
                for a in fact_list:
                    for phrase in (a['fact'][0],a['fact'][2]):
                        key=norm(phrase)
                        if key not in native_candidates:continue
                        docs=support.get(key,set())
                        n=len({lineage(d) for d in docs}) if unique_denom else len(docs)
                        contrib[key].append(a['score']/max(n,1))
                return {k:sum(v)/len(v) for k,v in contrib.items()}
            w0=weights(accepted,False);w1=weights(accepted,True)
            w2=weights(retained,False);w3=weights(retained,True)
            mismatches=[]
            for phrase,native_value in native_candidates.items():
                if not math.isfinite(float(native_value)):continue
                if phrase not in w0 or abs(w0[phrase]-float(native_value))>1e-7:
                    mismatches.append({'phrase':phrase,'native':native_value,'reconstructed':w0.get(phrase)})
            exactrows.append({'qid':qid,'arm':arm,'status':'passed' if not mismatches else 'failed',
                              'query_vector_hash_matched_to_clean':True,
                              'accepted_facts':len(accepted),'native_candidate_count':len(native_candidates),
                              'max_raw_weight_error':max((abs(float(x['native'])-float(x['reconstructed']))
                                  for x in mismatches if x['reconstructed'] is not None),default=0),
                              'mismatches':mismatches})
            if mismatches:
                # Never infer a mechanism from a formula that did not reproduce native.
                continue
            names=set(g.vs['name'])
            raw=raw_reset(t);native_phrase,native_passage=split(raw)
            if not set(raw)<=names:raise ValueError('reset node missing')
            phrase_order={name:i for i,name in enumerate(native_candidates)}
            select=lambda weights:dict(sorted(weights.items(),key=lambda z:(-z[1],phrase_order[z[0]]))[:5])
            selected_native={k for k in t['graph']['5']['selected_phrases']}
            if {eid(x) for x in selected_native}!=set(native_phrase):
                raise ValueError('native selected phrase/node mismatch')
            candidate_weights={'E1':w1,'E2':w2,'E3':w3}
            for phrase in native_candidates:
                docs=support[phrase];srcs={lineage(d) for d in docs}
                pairs={(a['canonical'],source) for a in accepted for source in a['source_set']
                       if phrase in (norm(a['fact'][0]),norm(a['fact'][2]))}
                unresolved=sum(not a['source_set'] for a in accepted
                               if phrase in (norm(a['fact'][0]),norm(a['fact'][2])))
                candidate_count.append({'qid':qid,'arm':arm,'phrase':phrase,'node_id':eid(phrase),
                    'native_selected':phrase in selected_native,
                    'support_chunk_count':len(docs),'unique_source_count':len(srcs),
                    'unique_fact_source_count':len(pairs) if not unresolved else None,
                    'unresolved_accepted_fact_count':unresolved,
                    'support_chunk_ids':sorted(docs),'source_lineage_ids':sorted(srcs),
                    'native_raw_weight':w0.get(phrase),
                    'E1_raw_weight':w1.get(phrase),'E2_raw_weight':w2.get(phrase),
                    'E3_raw_weight':w3.get(phrase),
                    'E1_weight_changed':abs(w1.get(phrase,0)-w0.get(phrase,0))>1e-10,
                    'E2_weight_changed':abs(w2.get(phrase,0)-w0.get(phrase,0))>1e-10,
                    'E3_weight_changed':abs(w3.get(phrase,0)-w0.get(phrase,0))>1e-10})
            scenarios={'E0_native_updated':(native_phrase,native_passage,'native_selected'),
                       'E4_native_phrase_clean_passage':(native_phrase,clean_passage,'native_selected')}
            for key,ww in candidate_weights.items():
                revised=select(ww)
                scenarios[key+'_reselected']=(
                    {eid(k):v for k,v in revised.items()},native_passage,'reselected')
                fixed={eid(k):ww[k] for k in selected_native if k in ww}
                if len(fixed)==len(selected_native):
                    scenarios[key+'_fixed_native_nodes']=(fixed,native_passage,'fixed_native_nodes')
                else:
                    results.append({'qid':qid,'arm':arm,'condition':key+'_fixed_native_nodes',
                                    'status':'not_identifiable','reason':'selected native phrase absent from revised candidate space'})
                scenarios['E5_'+key+'_clean_passage']=(
                    {eid(k):v for k,v in revised.items()},clean_passage,'reselected')
            exact_native=t['graph']['5']
            for condition,(pweight,passage,node_control) in scenarios.items():
                reset={**pweight,**passage};pr=probability(reset)
                v=replay(g,reset,gold)
                if condition=='E0_native_updated':
                    if v['top10_ids']!=exact_native['ranked_doc_ids'][:10]:
                        raise ValueError('E0 native Top10 mismatch')
                    if any(abs(v['gold_ppr'][doc]-exact_native['gold_ppr'][doc])>1e-10 for doc in gold):
                        raise ValueError('E0 Gold PPR mismatch')
                results.append({'qid':qid,'arm':arm,'condition':condition,'status':'completed_valid',
                    'evidence_level':'exact_ppr_replay' if condition=='E0_native_updated' else 'offline_normalization_counterfactual',
                    'node_control':node_control,'accepted_fact_count':len(accepted),
                    'retained_fact_count':len(retained) if condition.startswith(('E2','E3','E5_E2','E5_E3')) else len(accepted),
                    'phrase_candidate_count':len(native_candidates),
                    'selected_phrase_node_ids':sorted(pweight),
                    'selected_phrase_raw_weights':pweight,
                    'normalized_phrase_reset':{k:pr[k] for k in pweight},
                    'normalized_phrase_mass':sum(pr.get(k,0) for k in pweight),
                    'normalized_passage_mass':sum(pr.get(k,0) for k in passage),
                    'normalized_reset_sum':sum(pr.values()),
                    'gold_recall_at_5':sum(r<=5 for r in v['gold_ranks'].values())/len(gold),
                    **slim(v)})
            base=next(x for x in results if x['qid']==qid and x['arm']==arm and x['condition']=='E0_native_updated')
            for x in results:
                if x['qid']==qid and x['arm']==arm and x['status']=='completed_valid':
                    x['delta_gold_worst_rank_vs_native']=x['worst_gold_rank']-base['worst_gold_rank']
                    x['newly_induced_harm']=base['complete_at_5'] and not x['complete_at_5']
                    x['recovered_complete']=not base['complete_at_5'] and x['complete_at_5']
                    x['rank_only_improvement']=x['worst_gold_rank']<base['worst_gold_rank'] and not x['recovered_complete']
                    seedrows.append({'qid':qid,'arm':arm,'condition':x['condition'],
                        'phrase_mass':x['normalized_phrase_mass'],
                        'passage_mass':x['normalized_passage_mass'],
                        'selected_phrase_nodes':x['selected_phrase_node_ids'],
                        'gold_ppr':x['gold_ppr'],'worst_gold_rank':x['worst_gold_rank']})
            for key in ('E1','E2','E3'):
                comp=next(x for x in results if x['qid']==qid and x['arm']==arm and x['condition']==key+'_reselected')
                comparisons.append({'qid':qid,'arm':arm,'method':key,'native_rank':base['worst_gold_rank'],
                                    'method_rank':comp['worst_gold_rank'],
                                    'native_complete':base['complete_at_5'],
                                    'method_complete':comp['complete_at_5'],
                                    'changed_candidate_count':sum(y['qid']==qid and y['arm']==arm and y[key+'_weight_changed']
                                      for y in candidate_count)})
            costs.append({'qid':qid,'arm':arm,'phase':'source_count_reconstruction_and_ppr',
                          'wall_seconds':time.monotonic()-start,'new_external_calls':0})
            del g
    jsonl(run/'fact_source_equivalence.jsonl',facts)
    csvout(run/'source_count_mapping.csv',candidate_count)
    csvout(run/'normalization_single_factor_results.csv',results)
    csvout(run/'phrase_count_vs_fact_dedup.csv',comparisons)
    csvout(run/'seed_mass_comparison.csv',seedrows)
    old_costs=[]
    if (run/'runtime_costs.csv').is_file():
        with (run/'runtime_costs.csv').open(newline='') as file:
            old_costs=[x for x in __import__('csv').DictReader(file)
                       if x['phase']!='source_count_reconstruction_and_ppr']
    csvout(run/'runtime_costs.csv',old_costs+costs)
    write(run/'native_replay_validation.json',{'at':__import__('datetime').datetime.now().isoformat(),
        'status':'passed' if len(exactrows)==18 and all(x['status']=='passed' for x in exactrows) else 'failed',
        'cells':len(exactrows),'rows':exactrows})
    print('COUNT_AUDIT',len(exactrows),'native formula rows,',sum(x['status']=='passed' for x in exactrows),'pass',len(results),'counterfactuals')

if __name__=='__main__':main()
