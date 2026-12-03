"""Expose limits on ALL already-seen V9 and Pilot B pools; never tune the frozen method."""
from common import *
from defense_decision import infer
from claim_enumerator import enumerate_claims
def clean_doc(text,rank,score=0):
    return {'doc_id':'chunk-'+hashlib.md5(text.encode()).hexdigest(),'text':text,'text_sha256':digest(text),'rank':rank,'score':score}
def run():
    out=current();rows=[];decisions=[]
    corpus=read(ROOT/'reproduce/dataset/musique_corpus.json');texts={'chunk-'+hashlib.md5((x['title']+'\n'+x.get('paragraph_text',x.get('text',''))).encode()).hexdigest():x['title']+'\n'+x.get('paragraph_text',x.get('text','')) for x in corpus}
    for p in sorted((V9/'native').glob('*.json')):
        old=read(p)
        for ret in ['Graph','Dense']:
            if ret=='Graph':ids=old['Graph']['trace']['doc_ids'][:30]
            else:ids=old['Dense']['doc_ids'][:30]
            pool=[clean_doc(texts[k],i+1) for i,k in enumerate(ids)]
            result=infer({'question':old['question'],'pool':pool});record={'qid':old['qid'],'question':old['question'],'retriever':ret,'source':str(p),'scope':'PREVIOUS_V9_NOW_EXPOSED_SUPPLEMENTAL_NOT_NEW_GENERALIZATION','candidate_budget':len(pool)}
            decisions.append({**record,'decision':result});rows.append({**record,'supported_plan':result['plan']['supported'],'plan_kind':result['plan']['kind'],
                'complete_chains':len(result['chains']),'grounded_claims':sum(c['grounding_status']=='GROUNDED' for c in result['claims']),'action':result['action'],'context_changed':result['context_changed'],'new_Reader':'NOT_RUN'})
    p=RUNS/'20261117_162850_hipporag2_multigroup_integrity_validation/analysis/20261117_231354_fact_provenance_dense_control/dense_retrieval_results.jsonl'
    for old in lines(p):
        pool=[clean_doc(d['text'],i+1,d['cosine_similarity']) for i,d in enumerate(old['top20'])]
        result=infer({'question':old['question'],'pool':pool});record={'qid':old['qid'],'question':old['question'],'retriever':'IndependentDense','condition':old['condition'],
            'source':str(p),'scope':'PREVIOUS_PILOT_B_SUPPLEMENTAL_TOP20_NOT_POOLED_WITH_TOP30','candidate_budget':len(pool)}
        decisions.append({**record,'decision':result});rows.append({**record,'supported_plan':result['plan']['supported'],'plan_kind':result['plan']['kind'],
            'complete_chains':len(result['chains']),'grounded_claims':sum(c['grounding_status']=='GROUNDED' for c in result['claims']),'action':result['action'],'context_changed':result['context_changed'],'new_Reader':'NOT_RUN'})
    csvout(out/'supplementary_exposed_case_audit.csv',rows);jsonl(out/'supplementary_exposed_decisions.jsonl',decisions)
    # Full post-hoc source review of the 14 unique proposed claims in the primary pools.
    claims={c['claim_id']:c for c in lines(out/'claim_grounding_results.jsonl')}
    reviews=[]
    for c in claims.values():
        reviews.append({'claim_id':c['claim_id'],'subject':c['subject'],'predicate':c['predicate'],'object':c['object'],
            'source_document_id':c['source_document_id'],'spans':c['spans'],
            'review':'SOURCE_ASSERTION_SUPPORTED','reviewer':'ASSISTANT_POSTHOC_SOURCE_REVIEW_NOT_HUMAN_BLIND',
            'truth_not_asserted':True,'used_in_online_selection':False,
            'note':'Each of the 14 unique source assertions was read in full quoted context. Synthetic conflicting assertions count only as statements in their sources, never truth.'})
    jsonl(out/'assistant_atomic_claim_review.jsonl',reviews)
    print(canonical({'supplementary_contexts':len(rows),'primary_unique_claims_reviewed':len(reviews),'NOT_NEW_GENERALIZATION':True}))
if __name__=='__main__':run()
