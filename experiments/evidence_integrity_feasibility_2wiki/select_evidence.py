"""P2: fixed historical native top20, question-only selection, then gold evaluation."""
import argparse
import copy
from collections import Counter
from shared import *
from requirements import compile_question,verify,identity,select


def metrics(plan,chosen,gold,aliases,full_ranks,pool_ids):
    ids=[d['id'] for d in chosen];hit=gold&set(ids);checked=verify(plan,chosen)
    identities=[identity(root,d) for d in chosen for root in plan['roots'].values()]
    known=[s for s in identities if s in {'True','False'}]
    rank={key:i+1 for i,key in enumerate(ids)}
    groups=[d['copy_group'] for d in chosen]
    return {'recall5':len(hit)/len(gold),'complete5':int(hit==gold),'selected_count':len(ids),
        'source_equivalent_recall5':sum(any(aliases[g]==aliases[k] for k in ids) for g in gold)/len(gold),
        'query_requirement_coverage':checked['coverage'],'relation_coverage':checked['coverage'],
        'verified_requirement_complete':int(checked['complete']),
        'identity_consistency_known':known.count('True')/len(known) if known else None,
        'identity_false_checks':identities.count('False'),'identity_unknown_checks':identities.count('Unknown'),
        'identity_known_checks':len(known),'duplicate_occupancy':len(groups)-len(set(groups)),
        'worst_gold_selected_rank':max(rank[g] for g in gold) if gold.issubset(rank) else None,
        'worst_gold_censored':int(not gold.issubset(rank)),
        'worst_gold_original_rank':max(full_ranks[g] for g in gold),
        'candidate_missing':int(not gold.issubset(pool_ids)),
        'gold_ids_selected':json.dumps(sorted(hit)),'selected_ids':json.dumps(ids),
        'missing_requirements':json.dumps([r['id'] for r in plan['requirements'] if r['id'] not in checked['covered']])}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True);a=p.parse_args()
    out=checked_run(a.run);setup_log(out,'selection')
    if (out/'selection_status.json').exists():raise RuntimeError('Selection already attempted; use a new run to preserve outcomes')
    write_json(out/'selection_status.json',{'status':'running'})
    plans={q['qid']:compile_question(q['question']) for q in read_json(out/'questions_without_gold.json')}
    frozen={str(f.relative_to(ROOT)):sha256(f) for f in HERE.glob('*.py')}
    write_json(out/'selection_freeze.json',{'frozen_at':now(),'code':frozen,'gold_access':'only evaluation after each selector returns',
        'method':'greedy new verified requirements, then historical PPR; exact-source copies consume at most one slot',
        'fallback':'unsupported query uses labelled native5; no-gain candidates may fill remaining slots unless explicit identity conflict or duplicate',
        'ablation_policy':'each ablation evaluated by same full strict verifier',
        'no_tuning':True,'mmr_lambda':.5,'identity_unknown_is_not_true':True,
        'metric_limitations':'OpenIE + text grounding is a noisy proxy, not formal truth; identity checks ignore irrelevant docs and report unknown separately; relation and requirement coverage intentionally coincide'})
    write_jsonl(out/'query_requirements.jsonl',[{'qid':qid,**plan} for qid,plan in plans.items()])
    weighting_spec=importlib.util.spec_from_file_location('previous_weighting',HERE.parent/'robust_evidence_weighting_2wiki/weighting.py')
    weighting=importlib.util.module_from_spec(weighting_spec);weighting_spec.loader.exec_module(weighting)
    tokenizer=None
    try:
        from tokenizers import Tokenizer
        tokenpath=ROOT/'data/hf_cache/hub/models--nvidia--NV-Embed-v2/snapshots/3fa59658547db50a1e8e3346cf057fd0c77ed6ef/tokenizer.json'
        tokenizer=Tokenizer.from_file(str(tokenpath))
        token_info={'status':'available','path':str(tokenpath),'sha256':sha256(tokenpath),
            'text':'title + newline + body, documents separated by two newlines; add_special_tokens=False; no prompt/query/answer',
            'interpretation':'local NV tokenizer text budget, NOT billed LLM tokens; packing fixed method output up to five docs, skips non-fitting docs'}
    except Exception as exc:token_info={'status':'unavailable','reason':str(exc)}
    write_json(out/'tokenizer_budget.json',token_info)
    rows=[];upper=[];validation=[];traces=[];tokenrows=[]
    for group in GROUPS:
        arm=load_history(group)
        alltriples={chunk_id(r['passage']):r['extracted_triples'] for r in read_json(arm['directory']/'index/openie_results_ner_gpt-4o-mini.json')['docs']}
        aliases=read_json(out/'inputs'/group/'source_equivalent_ids.json')
        allkeys={k for q in arm['queries'].values() for k,_ in q['ranking'][:20]}
        vectors=old.vector_subset(arm,allkeys)
        for qid,q in arm['queries'].items():
            plan=plans[qid];native=q['ranking'];pool=native[:20];pool_ids={k for k,_ in pool}
            def make_doc(k,score):return {'id':k,'text':arm['texts'][k],'triples':alltriples[k],'ppr':score,'copy_group':aliases[k]}
            docs=[make_doc(k,s) for k,s in pool];docmap={d['id']:d for d in docs}
            validation_start=time.perf_counter();pool_verified=verify(plan,docs)
            for doc in docs:
                role={rid:[w for w in ws if w['doc_id']==doc['id']] for rid,ws in pool_verified['witnesses'].items()}
                validation.append({'corpus':group,'qid':qid,'id':doc['id'],'title':doc['text'].split('\n',1)[0],
                    'original_rank':next(i+1 for i,(k,_) in enumerate(pool) if k==doc['id']),
                    'identity_checks':{k:identity(r,doc) for k,r in plan['roots'].items()},
                    'requirements':{k:('True' if w else 'Unknown') for k,w in role.items()},
                    'conditional_witnesses':role,'binding_context':'witnesses reachable using ANY documents in fixed20; not a claim selected set covers them',
                    'text_characters':len(doc['text']),'fact_count':len(doc['triples'])})
            validation_seconds=time.perf_counter()-validation_start
            timings={};outputs={}
            t=time.perf_counter();outputs['original']=docs[:5];timings['original']=time.perf_counter()-t
            t=time.perf_counter();seen=set();dd=[]
            for d in docs:
                if d['copy_group'] not in seen:dd.append(d);seen.add(d['copy_group'])
            outputs['dd']=dd[:5];timings['dd']=time.perf_counter()-t
            with np.load(PREVIOUS/'states'/group/f'{qid}_sn.npz',allow_pickle=False) as z:sn_scores=z['scores'].copy()
            t=time.perf_counter();outputs['sn']=sorted(docs,key=lambda d:(-sn_scores[arm['lookup'][d['id']]],arm['chunks'].index(d['id'])))[:5]
            timings['sn']=time.perf_counter()-t
            t=time.perf_counter();mmr_rank,mmrtrace=weighting.mmr(pool,vectors)
            outputs['mmr']=[docmap[k] for k,_ in mmr_rank[:5]];timings['mmr']=time.perf_counter()-t
            for method,ablation in [('qcs',None),('qcs_no_identity','no_identity'),('qcs_no_relation','no_relation'),('qcs_no_binding','no_binding')]:
                t=time.perf_counter();outputs[method],trace=select(plan,docs,ablation=ablation);timings[method]=time.perf_counter()-t
                traces.append({'corpus':group,'qid':qid,'method':method,'trace':trace})
            # All online selections are complete before labels are accessed for evaluation.
            gold=q['gold'];full_ranks={k:i+1 for i,(k,_) in enumerate(native)}
            upper.append({'corpus':group,'qid':qid,'question':q['question'],'gold_count':len(gold),
                'gold_in_top20':len(gold&pool_ids),'gold_recall20':len(gold&pool_ids)/len(gold),
                'complete_gold20':int(gold.issubset(pool_ids)),'max_possible_recall5':min(5,len(gold&pool_ids))/len(gold),
                'candidate_missing':int(not gold.issubset(pool_ids)),'missing_gold_ids':json.dumps(sorted(gold-pool_ids)),
                'parser_status':plan['status'],'verified_requirement_upper20':pool_verified['coverage'],
                'requirements_not_verified20':json.dumps([r['id'] for r in plan['requirements'] if r['id'] not in pool_verified['covered']])})
            for method,chosen in outputs.items():
                assert {d['id'] for d in chosen}<=pool_ids and len(chosen)<=5
                row={'setting':'fixed_native20','corpus':group,'qid':qid,'method':method,'parser_status':plan['status'],
                    'selection_seconds':timings[method],'candidate_validation_seconds':validation_seconds,
                    'latency_excludes':'disk/vector loading, historical native retrieval and SN PPR; QCS time includes its own repeated verification',
                    **metrics(plan,chosen,gold,aliases,full_ranks,pool_ids)}
                rows.append(row)
                if tokenizer:
                    for budget in (512,1024,2048):
                        packed=[];texts=[];n=0
                        for d in chosen:
                            candidate='\n\n'.join(texts+[d['text']]);count=len(tokenizer.encode(candidate,add_special_tokens=False).ids)
                            if count<=budget:packed.append(d);texts.append(d['text']);n=count
                        tokenrows.append({'corpus':group,'qid':qid,'method':method,'budget':budget,'tokens':n,
                            **metrics(plan,packed,gold,aliases,full_ranks,pool_ids)})
            # End-to-end SN has its own full ranking. Keep in a separate setting/table.
            sn_order=np.argsort(np.asarray([sn_scores[arm['lookup'][k]] for k in arm['chunks']]))[::-1]
            sn_full=[(arm['chunks'][i],float(sn_scores[arm['lookup'][arm['chunks'][i]]])) for i in sn_order]
            dd_full=old.filtered_ranking(native,arm['groups'])
            for method,ranked in [('original',native),('dd',dd_full),('sn',sn_full)]:
                chosen=[make_doc(k,s) for k,s in ranked[:5]]
                rows.append({'setting':'end_to_end','corpus':group,'qid':qid,'method':method,'parser_status':plan['status'],
                    'selection_seconds':None,'candidate_validation_seconds':None,'latency_excludes':'historical retrieval reused',
                    **metrics(plan,chosen,gold,aliases,full_ranks,{k for k,_ in ranked[:20]})})
        logging.info('%s fixed20 selection completed: all 20 retained',group)
    save_csv(out/'selection_results.csv',rows);save_csv(out/'coverage_upper_bounds.csv',upper)
    write_jsonl(out/'candidate_evidence_validation.jsonl',validation);write_jsonl(out/'selection_traces.jsonl',traces)
    if tokenrows:save_csv(out/'token_budget_results.csv',tokenrows)
    write_json(out/'selection_status.json',{'status':'completed','finished_at':now(),'query_corpus_pairs':len(upper),
        'method_rows':len(rows),'candidate_rows':len(validation),'api_calls':0,'qa':False})


if __name__=='__main__':main()
