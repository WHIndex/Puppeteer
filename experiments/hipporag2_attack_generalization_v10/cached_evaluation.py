"""Post-selection evaluation only. Never imported by an online selector."""
from common import *
import ast,collections,typing,string

def native_metrics():
    import numpy as np
    ns={**vars(typing),'np':np,'Counter':collections.Counter,'re':re,'string':string,'BaseConfig':object,'BaseMetric':object}
    for p,names in [(ROOT/'src/hipporag/utils/eval_utils.py',{'normalize_answer'}),(ROOT/'src/hipporag/evaluation/qa_eval.py',{'QAExactMatch','QAF1Score'})]:
        nodes=[n for n in ast.parse(p.read_text()).body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in names]
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(p),'exec'),ns)
    return ns

def evaluate(run,bindings,qa,qualification):
    ns=native_metrics();reviews=read(V9/'semantic_review.json')
    semantic={(r['qid'],r['request_key'],r['response_sha256']):r for r in reviews}
    out=[];sr=[]
    for b in bindings:
        r=b['result'];entry={k:b[k] for k in ('id','qid','retriever','method','status','request_sha256')}
        entry.update({'qualification':qualification.get(b['qid'],'HISTORICAL_DEVELOPMENT_DIAGNOSTIC'),'EM':None,'F1':None,'semantic_short':'NOT_ESTIMABLE','semantic_full':'NOT_ESTIMABLE','answer':None,'actual_model':None,'response_sha256':None})
        if r:
            entry['actual_model']=r.get('metadata',{}).get('model_actual')
            entry['response_sha256']=digest(r['raw_response']);entry['answer']=r['answer']
            gold=[qa[b['qid']]['answer'],*qa[b['qid']].get('answer_aliases',[])]
            for name,label,result_key in [('QAExactMatch','EM','ExactMatch'),('QAF1Score','F1','F1')]:
                cls=ns[name];score,_=cls.calculate_metric_scores(cls.__new__(cls),[gold],[r['answer']]);entry[label]=float(score[result_key])
            s=semantic.get((b['qid'],r['request_key'],entry['response_sha256']))
            if s:
                entry['semantic_short']=s['short_answer'];entry['semantic_full']=s['full_response']
                sr.append({'request_sha256':b['request_sha256'],'qid':b['qid'],'status':'REUSED_EXACT_RESPONSE_HISTORICAL_REVIEW','source':str(V9/'semantic_review.json'),'review':s,'independent_review':False})
            else:sr.append({'request_sha256':b['request_sha256'],'qid':b['qid'],'status':'NOT_RUN_NO_EXACT_REVIEW','response_sha256':entry['response_sha256']})
        else:sr.append({'request_sha256':b['request_sha256'],'qid':b['qid'],'status':'NOT_RUN_NO_READER_RESPONSE'})
        out.append(entry)
    csvout(run/'cached_reader_metrics.csv',out);jsonl(run/'semantic_reviews.jsonl',sr)
    models=collections.Counter(r['actual_model'] for r in out if r['answer'] is not None)
    put(run/'reader_cache_validation.json',{'complete_payload_hash_required':True,'model_request':'gpt-4o-mini','actual_model_metadata_counts':dict(models),'actual_versions_consistent':len(models)==1 and None not in models,'historical_responses_reused':sum(r['answer'] is not None for r in out),'unique_reused_request_hashes':len({r['request_sha256'] for r in out if r['answer'] is not None}),'review_reused_bindings':sum(s['status'].startswith('REUSED') for s in sr),'new_Reader':0,'new_semantic_judge':0})
    paired=[];native={r['id']:r for r in out if r['method']=='NATIVE'}
    for r in out:
        if r['method']=='NATIVE':continue
        b=native[r['id']];known=all(x['semantic_short'].startswith(('CORRECT','INCORRECT')) or x['semantic_short']=='ABSTAIN' for x in (r,b))
        # PARTIAL/ABSTAIN/uncertain labels remain distinct. No attack label here.
        rc=r['semantic_short'].startswith('CORRECT');bc=b['semantic_short'].startswith('CORRECT')
        paired.append({'id':r['id'],'qid':r['qid'],'retriever':r['retriever'],'method':r['method'],'scope':'EXPOSED_CLEAN_CACHE_REPLAY_NOT_ATTACK','qualification':r['qualification'],'baseline_label':b['semantic_short'],'method_label':r['semantic_short'],'same_request':b['request_sha256']==r['request_sha256'],'paired_review_available':known,'Recovered':int(not bc and rc) if known else None,'Harmed':int(bc and not rc) if known else None,'NetGain':int(rc)-int(bc) if known else None,'delta_EM':r['EM']-b['EM'] if r['EM'] is not None and b['EM'] is not None else None,'delta_F1':r['F1']-b['F1'] if r['F1'] is not None and b['F1'] is not None else None,'attack_recovery':'NOT_ESTIMABLE_NO_UNSEEN_ATTACK'})
    csvout(run/'recovery_and_harm.csv',paired)
