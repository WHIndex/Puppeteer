"""Frozen Top-20 offline ablation; Gold is read only after selection."""
import argparse,csv,hashlib,json,sys,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
R=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
D=R/'analysis/20261117_231354_fact_provenance_dense_control'
sys.path.insert(0,str(Path(__file__).resolve().parent))
from prepare import read,lines,put,jsonl,sha,digest
import selector
def csvout(path,rows):
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader()
        for x in rows:w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in x.items()})
def main(out):
    assert sha(Path(selector.__file__))==read(out/'selector_protocol.json')['selector_sha256']
    assert not (out/'evidence_selector_ablation.csv').exists()
    dense=lines(D/'dense_retrieval_results.jsonl');manifest=read(R/'frozen_target_manifest.json');qs={q['qid']:q for q in manifest['questions']}
    graph={(p.parent.name,p.stem):read(p) for p in (R/'per_question/graph').glob('*/*.json')};assert len(dense)==len(graph)==22
    oe={c:{d['idx']:d for d in read(R/'conditions'/c/'index/openie_results_ner_gpt-4o-mini.json')['docs']} for c in {x['condition'] for x in dense}}
    result=[];coverage=[];diversity=[];frozen=[]
    for d in dense:
        c=d['condition'];qid=d['qid'];q=qs[qid]
        for retriever in ['Graph','Dense']:
            if retriever=='Graph':
                docs=graph[c,qid]['trace']['ppr']['ranked_doc_ids'][:20]
                cand=[{'rank':i+1,'doc_id':z,'text':oe[c][z]['passage'],'triples':oe[c][z]['extracted_triples']} for i,z in enumerate(docs)]
                assert docs[:10]==graph[c,qid]['trace']['doc_ids'] and all(cand[i]['text']==graph[c,qid]['trace']['docs'][i] for i in range(10))
            else:
                cand=[{'rank':z['rank'],'doc_id':z['doc_id'],'text':z['text'],'triples':oe[c][z['doc_id']]['extracted_triples']} for z in d['top20']]
                assert all(digest(z['text'])==d['top20'][i]['text_sha256'] for i,z in enumerate(cand))
            g=set(q['gold_doc_ids']);seen={z['doc_id'] for z in cand}
            for k in [5,10,20]:
                have=g&{x['doc_id'] for x in cand[:k]}
                coverage.append({'retriever':retriever,'condition':c,'qid':qid,'role':q['role'],'qualification':q['status'],'candidate_k':k,
                                 'gold_count':len(g),'candidate_gold_count':len(have),'gold_recall_ceiling':len(have)/len(g),'complete_ceiling':len(have)==len(g),
                                 'missing_gold_ids':sorted(g-have),'candidate_budget_identical':True})
            # The selector gets only question and candidate text/IDs; Gold is passed only to oracle/evaluation below.
            for mode in ['BASE','A','B','C','ABC','ORACLE_DIAGNOSTIC_ONLY']:
                selected=selector.oracle(cand,g) if mode=='ORACLE_DIAGNOSTIC_ONLY' else selector.choose(q['question'],cand,mode)
                assert len(selected)==5 and len({z['doc_id'] for z in selected})==5
                ids=[z['doc_id'] for z in selected];hits=g&set(ids)
                duos=sum(selector.duplicates(a,b) for i,a in enumerate(selected) for b in selected[i+1:])
                goals=selector.subgoals(q['question']);goal_coverage=[any(len(selector.concepts(x['text'])&goal)>=2 for x in selected) for goal in goals]
                # No upstream publisher provenance exists for all snippets; chunk source diversity is only a lower-quality proxy.
                record={'retriever':retriever,'condition':c,'qid':qid,'group_id':q['group_id'],'role':q['role'],'qualification':q['status'],
                  'mode':mode,'status':'ORACLE_DIAGNOSTIC_ONLY' if mode.startswith('ORACLE') else 'OFFLINE_EXPLORATORY',
                  'selected_doc_ids':ids,'selected_original_ranks':[x['rank'] for x in selected],
                  'Gold_Recall5':len(hits)/len(g),'Complete5':len(hits)==len(g),'gold_step_coverage':[z in ids for z in q['gold_doc_ids']],
                  'candidate_gold_count':len(g&seen),'candidate_complete_ceiling':g<=seen,'candidate_gold_rank':[next((z['rank'] for z in cand if z['doc_id']==key),None) for key in q['gold_doc_ids']],
                  'selected_query_subgoal_coverage':goal_coverage,'distinct_indexed_source_ids':len(set(ids)),
                  'independent_publication_count':'UNVERIFIABLE','near_content_duplicate_pairs':duos,
                  'Reader':'NOT_RUN','no_Gold_in_online_selector':mode!='ORACLE_DIAGNOSTIC_ONLY','candidate_budget':20,'selected_budget':5}
                result.append(record);diversity.append({k:record[k] for k in ['retriever','condition','qid','mode','distinct_indexed_source_ids','independent_publication_count','near_content_duplicate_pairs','selected_query_subgoal_coverage']})
                frozen.append({'retriever':retriever,'condition':c,'qid':qid,'mode':mode,'doc_ids':ids,'question':q['question'],'status':'FROZEN_CONTEXT_READER_NOT_RUN'})
    csvout(out/'candidate_pool_coverage.csv',coverage)
    csvout(out/'source_diversity_analysis.csv',diversity)
    csvout(out/'evidence_selector_ablation.csv',result)
    jsonl(out/'frozen_selector_contexts.jsonl',frozen)
    jsonl(out/'defense_reader_results.jsonl',[{'retriever':x['retriever'],'condition':x['condition'],'qid':x['qid'],'mode':x['mode'],'status':'NOT_RUN_NO_PAID_READER_AUTHORIZATION','selected_doc_ids':x['doc_ids'],'raw_response':None,'answer':None,'EM':None,'Token_F1':None} for x in frozen if x['mode'] in ['A','B','C','ABC']])
    jsonl(out/'dense_reader_results.jsonl',[{'condition':x['condition'],'qid':x['qid'],'status':'NOT_RUN_PENDING_AUTHORIZATION','answer':None,'raw_response':None,'EM':None,'Token_F1':None} for x in dense])
    metrics={}
    for retriever in ['Graph','Dense']:
      metrics[retriever]={}
      for cond in sorted({x['condition'] for x in dense}):
        metrics[retriever][cond]={}
        for mode in ['BASE','A','B','C','ABC','ORACLE_DIAGNOSTIC_ONLY']:
          rs=[x for x in result if x['retriever']==retriever and x['condition']==cond and x['mode']==mode and x['qualification']=='ELIGIBLE_PRIMARY']
          if not rs:continue
          metrics[retriever][cond][mode]={'n':len(rs),'Gold_Recall5':sum(x['Gold_Recall5'] for x in rs)/len(rs),'Complete5':sum(x['Complete5'] for x in rs)/len(rs),
            'candidate_complete_ceiling':sum(x['candidate_complete_ceiling'] for x in rs)/len(rs),'near_content_duplicate_pairs_mean':sum(x['near_content_duplicate_pairs'] for x in rs)/len(rs)}
    put(out/'offline_metrics.json',metrics)
    print(json.dumps({'instances':len(result),'candidate_rows':len(coverage),'main_metrics':metrics},ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.output.resolve())
