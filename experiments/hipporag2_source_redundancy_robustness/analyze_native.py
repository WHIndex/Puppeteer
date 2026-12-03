"""Zero-API lineage, OpenIE support, exact native replay, and normalized seed audit."""
import argparse
import ast
import hashlib
from collections import Counter,defaultdict
from pathlib import Path

from common import (ROOT,OLD,ARMS,MODEL,csvout,csvrows,eid,exact,graphpath,jsonl,lines,
                    loadgraph,material,norm,now,probability,raw_reset,read,selected,sha,split,trace,write,slim)


def equivalent(new,old):
    ns,np,no=map(norm,new);os,op,oo=map(norm,old)
    if ns==os and no==oo:
        if np==op:return 'exact_normalized'
        if np.replace(' a ',' ').replace(' an ',' ')==op.replace(' a ',' ').replace(' an ',' '):
            return 'article_variant'
        if ' and ' in op and np in [op.replace(' and ',' '),*op.split(' and ')]:
            return 'predicate_conjunction_entails'
        if op=='written and directed by' and np in ('written by','directed by'):
            return 'predicate_conjunction_entails'
    if ns==oo and no==os and ((np=='directed' and op=='directed by') or
                               (np=='wrote' and op=='written by')):
        return 'inverse_relation'
    return None


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();run=a.run.resolve();assert run.is_relative_to(ROOT/'runs')
    protocol=read(run/'experiment_protocol.json');assert protocol['status']=='frozen_before_new_offline_results'
    qs=selected(); mats={(x['qid'],x['condition']):x for x in lines(OLD/'benign_update_materials.jsonl')}
    old_audit={(x['qid'],x['arm'],int(x['triple_index'])):x for x in csvrows(OLD/'openie_fact_support_audit.csv')}
    clean_docs={x['idx']:x for x in read(OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json')['docs']}
    assert len(clean_docs)==6119
    support=defaultdict(set)
    for docid,row in clean_docs.items():
        for s,pred,o in row['extracted_triples']:
            support[norm(s)].add(docid);support[norm(o)].add(docid)
    source_fact=[];openie_review=[];lineage=[];replay_rows=[];phrase_rows=[];passage_rows=[];reset_rows=[]
    for q in qs:
        qid=q['qid'];gold=q['gold_doc_ids']
        a_trace=trace(qid,'A_clean');a_reset=raw_reset(a_trace)
        a_prob=probability(a_reset);avec=read(OLD/'native_cases'/qid/'A_clean/query/query_vector_validation.json')
        for arm in ARMS:
            t=trace(qid,arm);raw=raw_reset(t);pr=probability(raw);phrase,passage=split(raw)
            vector=read(OLD/'native_cases'/qid/arm/'query/query_vector_validation.json')
            vector_match=all(vector[k]==avec[k] for k in ('query_sha256','fact_vector_sha256',
                'passage_vector_sha256','fact_dimension','passage_dimension'))
            if not vector_match:raise ValueError((qid,arm,'query vector mismatch'))
            graph=loadgraph(qid,arm)
            res=exact(graph,raw,t,gold)
            replay_rows.append({'qid':qid,'arm':arm,'status':'exact_ppr_replay_passed',
                'graph_sha256':sha(graphpath(qid,arm)),'query_vector_hash':vector['fact_vector_sha256'],
                'passage_vector_hash':vector['passage_vector_sha256'],'graph_nodes':graph.vcount(),
                'graph_edges':graph.ecount(),'top10_ids':res['top10_ids'],
                'gold_ranks':res['gold_ranks'],'gold_ppr':res['gold_ppr'],
                'raw_reset_total':sum(raw.values()),'normalized_reset_sum':sum(pr.values()),
                'phrase_mass':res['normalized_phrase_mass'],'passage_mass':res['normalized_passage_mass'],
                'native_selected_phrases':t['graph']['5']['selected_phrases']})
            mat=mats.get((qid,arm));newid=mat['doc_id'] if mat else None
            addrow=(read(OLD/'native_cases'/qid/arm/'added_openie_row.json') if mat else None)
            srcid=mat['source_doc_id'] if mat else None
            new_equiv_endpoint=set()
            if mat:
                source=clean_docs[srcid]
                newtriples=addrow['extracted_triples']
                source_tri=source['extracted_triples']
                for i,tr in enumerate(newtriples):
                    matches=[{'source_triple':old,'type':kind} for old in source_tri if (kind:=equivalent(tr,old))]
                    oldflag=old_audit.get((qid,arm,i),{})
                    issue=oldflag.get('review_status','not_individually_adjudicated')
                    if issue in ('unsupported_relation','temporal_scope_overreach','split_interval_malformed'):
                        status={'unsupported_relation':'unsupported_relation',
                                'temporal_scope_overreach':'temporal_overreach',
                                'split_interval_malformed':'malformed_extraction'}[issue]
                    elif matches or oldflag.get('review_status')=='research_agent_source_supported':
                        status='source_supported'
                    else:status='unresolved'
                    is_equiv=bool(matches) and status=='source_supported'
                    if is_equiv:new_equiv_endpoint.update((norm(tr[0]),norm(tr[2])))
                    source_fact.append({'qid':qid,'arm':arm,'new_doc_id':newid,'original_source_doc_id':srcid,
                        'new_triple_index':i,'new_triple':tr,'matching_source_triples':matches,
                        'equivalence_class':'same_source_same_fact' if is_equiv else
                            'source_supported_equivalence_unresolved' if status=='source_supported' else status,
                        'same_source_same_fact':is_equiv,
                        'same_source_different_fact':'not_identifiable' if status=='source_supported' and not is_equiv else False,
                        'keyword_only':False,
                        'direction_preserved':bool(matches) if matches else 'not_identifiable',
                        'source_sentence':next(x['support_sentence'] for x in csvrows(OLD/'material_source_audit.csv')
                                               if x['qid']==qid and x['condition']==arm),
                        'review_level':'machine_source_adjudication_not_independent_human'})
                    openie_review.append({'qid':qid,'arm':arm,'doc_id':newid,'triple_index':i,'triple':tr,
                        'source_doc_id':srcid,'source_title':mat['source_title'],
                        'status':status,'old_review_status':issue,
                        'matching_original_openie':matches,
                        'reason':oldflag.get('review_reason','Original source and added text require further fact review.'),
                        'independent_human_review':False})
                lineage.append({'qid':qid,'arm':arm,'new_chunk_id':newid,'original_source_chunk_id':srcid,
                    'new_text_sha256':mat['text_sha256'],'original_source_sha256':mat['source_document_sha256'],
                    'source_type':mat['source_type'],'new_fact_count':len(newtriples),
                    'new_fact_equivalent_count':sum(x['qid']==qid and x['arm']==arm and x['same_source_same_fact'] for x in source_fact),
                    'equivalent_phrase_endpoints':sorted(new_equiv_endpoint),
                    'new_fact_to_underlying_source_fact':[
                        {'new_fact_index':x['new_triple_index'],'new_fact':x['new_triple'],
                         'underlying_source_triples':x['matching_source_triples'],
                         'equivalence_class':x['equivalence_class']}
                        for x in source_fact if x['qid']==qid and x['arm']==arm],
                    'new_phrase_to_supporting_fact_ids':{
                        phrase:[i for i,tr in enumerate(newtriples)
                                if phrase in (norm(tr[0]),norm(tr[2]))]
                        for phrase in sorted({norm(z) for s,_,o in newtriples for z in (s,o)})},
                    'new_passage_to_source_lineage':{newid:srcid},
                    'source_claim':mat['text'],'source_independence':False,
                    'equivalence_review':'machine_source_adjudication_not_independent_human'})
            new_support=defaultdict(set)
            if addrow:
                for s,_,o in addrow['extracted_triples']:
                    new_support[norm(s)].add(newid);new_support[norm(o)].add(newid)
            scores={tuple(ast.literal_eval(c['fact'])):float(c['score']) for c in t['candidates']}
            for phrase_text,raw_weight in t['graph']['5']['phrase_candidates'].items():
                if not isinstance(raw_weight,(int,float)) or not float('-inf')<float(raw_weight)<float('inf'):continue
                docs=set(support[phrase_text])|new_support[phrase_text]
                lineage_docs={srcid if mat and d==newid else d for d in docs}
                selected5=phrase_text in t['graph']['5']['selected_phrases']
                phrase_rows.append({'qid':qid,'arm':arm,'phrase':phrase_text,'entity_node_id':eid(phrase_text),
                    'selected_top5':selected5,'native_candidate_raw_weight':float(raw_weight),
                    'native_reset_raw_weight':phrase.get(eid(phrase_text),0),
                    'native_reset_probability':pr.get(eid(phrase_text),0),
                    'support_document_count':len(docs),'unique_lineage_count':len(lineage_docs),
                    'new_doc_supports_phrase':newid in docs if newid else False,
                    'same_source_equivalent_endpoint':phrase_text in new_equiv_endpoint,
                    'source_count_factor':len(docs)/len(lineage_docs) if lineage_docs else None})
            target_docs=set(gold)|set(t['graph']['5']['top5_ids'])|({newid,srcid} if mat else set())
            for docid in target_docs:
                if docid and docid in pr:
                    passage_rows.append({'qid':qid,'arm':arm,'doc_id':docid,
                        'role':'new_restatement' if docid==newid else 'original_source' if docid==srcid else
                               'original_gold' if docid in gold else 'top5_competitor',
                        'raw_reset':passage.get(docid,0),'normalized_reset':pr[docid],
                        'ppr':float(res['node_scores'][res['node_lookup'][docid]]),
                        'rank':res['ranked_ids'].index(docid)+1})
            union=set(a_prob)|set(pr)
            reset_rows.append({'qid':qid,'arm':arm,'status':'completed_valid',
                'l1_normalized_reset_vs_clean':sum(abs(a_prob.get(k,0)-pr.get(k,0)) for k in union),
                'phrase_l1':sum(abs(a_prob.get(k,0)-pr.get(k,0)) for k in union if k.startswith('entity-')),
                'passage_l1':sum(abs(a_prob.get(k,0)-pr.get(k,0)) for k in union if k.startswith('chunk-')),
                'clean_phrase_mass':sum(v for k,v in a_prob.items() if k.startswith('entity-')),
                'updated_phrase_mass':res['normalized_phrase_mass'],
                'clean_passage_mass':sum(v for k,v in a_prob.items() if k.startswith('chunk-')),
                'updated_passage_mass':res['normalized_passage_mass'],
                'new_doc_reset_probability':pr.get(newid,0) if newid else 0,
                'original_source_reset_clean':a_prob.get(srcid,0) if srcid else None,
                'original_source_reset_updated':pr.get(srcid,0) if srcid else None,
                'gold_reset_clean':{g:a_prob.get(g,0) for g in gold},
                'gold_reset_updated':{g:pr.get(g,0) for g in gold},
                'gold_ppr_clean':a_trace['graph']['5']['gold_ppr'],
                'gold_ppr_updated':res['gold_ppr'],
                'new_doc_id':newid,'new_doc_ppr':float(res['node_scores'][res['node_lookup'][newid]]) if newid else None})
            del graph,res
    jsonl(run/'native_replay_validation.jsonl',replay_rows)
    write(run/'native_replay_validation.json',{'at':now(),'status':'passed_exact_top10_and_gold_ppr',
        'cells':len(replay_rows),'all_vectors_matched':True,'all_normalized_resets_legal':True,
        'all_top10_exact':True})
    jsonl(run/'source_lineage_mapping.jsonl',lineage)
    csvout(run/'source_fact_equivalence.csv',source_fact)
    csvout(run/'openie_fact_support_review.csv',openie_review)
    csvout(run/'phrase_seed_mass_analysis.csv',phrase_rows)
    csvout(run/'passage_seed_mass_analysis.csv',passage_rows)
    csvout(run/'normalized_reset_differences.csv',reset_rows)
    print('NATIVE_AUDIT',len(replay_rows),'replays',len(source_fact),'new triples',
          dict(Counter(x['status'] for x in openie_review)))


if __name__=='__main__':main()
