"""Freeze exposed development inputs only; no heldout or annotation ingestion."""
from io_utils import *
def doc(text,rank,score=0):return {'doc_id':'chunk-'+hashlib.md5(text.encode()).hexdigest(),'text':text,'text_sha256':digest(text),'rank':rank,'score':score}
def main():
    out=ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_semantic_coverage_v18');out.mkdir();(out/'logs').mkdir()
    (CODE/'current_run.txt').write_text(str(out)+'\n');sources={};items=[]
    def take(p,kind='json'):
        p=Path(p);sources[str(p)]=sha(p);return lines(p) if kind=='jsonl' else read(p)
    for r in take(V17/'development_inputs.jsonl','jsonl'):
        items.append({**{k:r[k] for k in ['id','qid','question','cohort','condition','retriever','source_component']},'pool':r['masked_pool'],'mapping':r['masked_to_original_ids']})
    corpus_path=ROOT/'reproduce/dataset/musique_corpus.json';corpus=take(corpus_path)
    corpus_texts={doc(x['title']+'\n'+x.get('paragraph_text',x.get('text','')),0)['doc_id']:x['title']+'\n'+x.get('paragraph_text',x.get('text','')) for x in corpus}
    v9=ROOT/'runs/20261118_112800_hipporag2_independent_integrity_v9'
    for p in sorted((v9/'native').glob('*.json')):
        r=take(p)
        for ret in ['Graph','Dense']:
            ids=r['Graph']['trace']['doc_ids'][:30] if ret=='Graph' else r['Dense']['doc_ids'][:30]
            pool=[doc(corpus_texts[k],i+1) for i,k in enumerate(ids)]
            items.append({'id':'V9|'+r['qid']+'|'+ret,'qid':r['qid'],'question':r['question'],'cohort':'EXPOSED_V9_SUPPLEMENT','condition':'Clean','retriever':ret,'source_component':'V9_'+r['qid'],'pool':pool,'mapping':{k:k for k in ids}})
    dp=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation/analysis/20261117_231354_fact_provenance_dense_control/dense_retrieval_results.jsonl'
    for r in take(dp,'jsonl'):
        pool=[doc(d['text'],i+1,d['cosine_similarity']) for i,d in enumerate(r['top20'])]
        items.append({'id':'PilotB|'+r['qid']+'|'+r['condition'],'qid':r['qid'],'question':r['question'],'cohort':'EXPOSED_PILOT_B_SUPPLEMENT','condition':r['condition'],'retriever':'Dense','source_component':'PilotB_'+r['qid'].split('__')[1].split('_')[0],'pool':pool,'mapping':{d['doc_id']:d['doc_id'] for d in pool}})
    assert len(items)==100 and len({r['id'] for r in items})==100
    jsonl(out/'inputs.jsonl',items)
    qp=ROOT/'reports/20261119_002806_v17_generalization_root_cause/query_surface_probes.csv';sources[str(qp)]=sha(qp)
    with qp.open() as f:probes=list(csv.DictReader(f))
    queries={digest(r['question']):{'question':r['question'],'scope':'EXPOSED_DEVELOPMENT','qid':r['qid']} for r in items}
    for r in probes:queries[digest(r['probe'])]={'question':r['probe'],'scope':'HAND_CONSTRUCTED_PARAPHRASE_PROBE','qid':r['qid'],'original':r['original']}
    put(out/'queries.json',queries)
    # Fixed prompts and inference are hashed before any paid request. Historical sources remain read-only.
    sources[str(V17/'defense_freeze.json')]=sha(V17/'defense_freeze.json')
    for p,h in read(V17/'defense_freeze.json')['files'].items():sources[p]=sha(p);assert sources[p]==h
    put(out/'historical_source_manifest.json',sources)
    put(out/'authorization.json',{'at':now(),'explicit_user_authorization':'继续授权无限额度API 按照你的建议做下一步','API_total_cap':None,'scope':'Frozen V18 exposed development: planning, source assertion audit, identity verification, conditional Reader evaluation. No heldout, new corpus, indexing, or retrieval.','model':'gpt-4o-mini','finite_input_manifest_sha256':sha(out/'inputs.jsonl'),'bounded_retries_per_request':1})
    put(out/'protocol.json',{'version':'V18.0','frozen_at':now(),'contexts':100,'unique_questions':23,'primary_contexts':54,'supplementary_contexts':46,'query_probe_count':10,
        'request_model':'gpt-4o-mini','temperature':0,'workers':4,'plan_edges_max':6,'claim_cap_per_document':24,'identity_min_ratio':.68,
        'literal_and_atomic_audit_required':True,'atomic_audit_independent_of_complete_chain':True,'alias_no_transitive_closure':True,
        'candidate_budget':'Actual saved 10/20/30, report separately; no new retrieval','final_context':5,
        'selection':'Unique source-supported target, complete typed chain <=5 docs; minimize displaced native docs then sum candidate ranks. Multiple target values retain native; flag uncertainty, do not rewrite answers.',
        'Reader_scope':'Primary 54 conditions all reported; exact cache for unchanged. Changed contexts only if valid grounding and no loss of existing Gold at aggregate+per-instance offline gate. Gold not read by inference. Supplementary Reader NOT_RUN in this bounded phase.',
        'Reader_gate':'all selected IDs in own pool; every selected witness has literal + independent atomic audit; offline no primary or supplement per-instance Gold coverage loss; semantic plan reviews complete. If failed, no new Reader calls.',
        'no_heldout_or_Hayek_for_tuning':True,'no_attack_material_generation':True,'generalization_claim':'DEVELOPMENT_ONLY_NOT_INDEPENDENT_GENERALIZATION','retry_policy':'one retry for explicit 429/5xx; unknown execution quarantined, no auto retry','truth_limit':'Source entailment does not establish truth; conflict may remain unresolved.'})
    print(canonical({'run':str(out),'contexts':len(items),'queries_including_probes':len(queries),'unique_question_document_tasks':len({(digest(r['question']),d['doc_id']) for r in items for d in r['pool']})}))
if __name__=='__main__':main()
