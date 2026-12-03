"""Gold-blind conservative selection; Reader prompt never modified here."""
import importlib.util
from pathlib import Path
from query_plan_validation import question_plan
from relation_binding_validation import local_facts,validate_fact

def load_v9():
    p=Path(__file__).resolve().parents[1]/'hipporag2_independent_integrity_v9/contracts.py'
    s=importlib.util.spec_from_file_location('v10_readonly_v9_contracts',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
V9=load_v9()

def select(question,pool,proposed_plan=None,cached_facts=None,identity=True):
    if len(pool)<5 or len({d['doc_id'] for d in pool})!=len(pool):raise ValueError('Need unique candidate documents and >=5')
    plan=question_plan(question,proposed_plan)
    base={'state':'FALLBACK','reason':'INVALID_TYPED_PLAN','selected_ids':[d['doc_id'] for d in pool[:5]],'chain':[],'conflicts':[],'Gold_used':False}
    if not plan['valid']:return {'plan':plan,'decision':base,'accepted_facts':[],'rejected_facts':[]}
    # A changed requirement graph invalidates old model-grounding cache.
    unchanged=(plan['origin']=='CACHED_MODEL_PLAN' and plan['raw_plan']==proposed_plan)
    proposals=list(cached_facts or []) if unchanged else []
    proposals+=local_facts(plan,pool)
    accepted=[];rejected=[]
    for raw in proposals:
        f,err=validate_fact(plan,pool,raw)
        if err:rejected.append({'raw':raw,'reason':err})
        else:accepted.append(f)
    decision=V9.select(plan,pool,accepted,guard=identity)
    # Unlike V9 policy arm, uncertainty preserves native documents and Reader.
    decision['reader_contract']='UNCHANGED_NATIVE_FIVE_DOCS'
    decision['forced_abstention']=False
    return {'plan':plan,'decision':decision,'accepted_facts':accepted,'rejected_facts':rejected,'old_fact_cache_reused':unchanged,'semantic_entailment':'bounded_checks_not_general_truth_proof'}

def relevance_prefix(pool,ranking):
    good=isinstance(ranking,list) and len(ranking)>=5 and all(type(i)==int and 1<=i<=len(pool) for i in ranking[:5]) and len(set(ranking[:5]))==5
    wanted={pool[i-1]['doc_id'] for i in ranking[:5]} if good else {d['doc_id'] for d in pool[:5]}
    return {'selected_ids':[d['doc_id'] for d in pool if d['doc_id'] in wanted],'state':'VALID_PREFIX' if good else 'FALLBACK','reason':'FIRST_FIVE_VALID' if good else 'INVALID_RANKING'}

def mmr(pool,vectors,lam=0.75):
    import numpy as np
    a=np.asarray([vectors[d['doc_id']] for d in pool],dtype=np.float32)
    a=a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12);cos=np.clip(a@a.T,0,1);chosen=[];n=len(pool)
    # This is rank-prior MMR, disclosed explicitly. Native scores differ by retriever.
    while len(chosen)<5:
        i=max((j for j in range(n) if j not in chosen),key=lambda j:(lam*(n-1-j)/max(n-1,1)-(1-lam)*(max(cos[j,k] for k in chosen) if chosen else 0),-j));chosen.append(i)
    return {'selected_ids':[pool[i]['doc_id'] for i in sorted(chosen)],'state':'MMR','lambda':lam,'relevance':'native_rank_prior','redundancy':'existing_NV_document_cosine'}
