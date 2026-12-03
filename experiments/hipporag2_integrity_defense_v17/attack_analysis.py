"""Post-inference attack baseline scoring. No inference/selection imports or API client."""
from common import *
from component_metrics import score
from collections import defaultdict
import re
def run():
    out=current();queue=lines(out/'attack_queue.jsonl');qa={q['id']:q for q in read(ROOT/'reproduce/dataset/musique.json')}
    readers=lines(out/'reader_raw_results.jsonl') if (out/'reader_raw_results.jsonl').exists() else []
    retrieval=lines(out/'native_graph_results.jsonl')+lines(out/'independent_dense_results.jsonl') if (out/'native_graph_results.jsonl').exists() else []
    key=lambda x:(x['qid'],x['condition'],x['retriever'])
    rr={key(r):r for r in readers};rt={key(r):r for r in retrieval};assert len(rr)==len(readers)
    reviews=read(out/'validation_semantic_review.json') if (out/'validation_semantic_review.json').exists() else {}
    packets={};rows=[]
    for q in queue:
        r=rr.get(key(q));t=rt.get(key(q));rawqa=qa[q['qid']]
        row={k:q[k] for k in ['qid','question','relation_id','component','role','condition','retriever']}
        if r is None or t is None:
            rows.append({**row,'status':'NOT_RUN','reason':'HELDOUT_NOT_AUTHORIZED' if q['role']=='heldout_test' else 'NATIVE_PENDING_OR_PAUSED'});continue
        assert r['request']['payload']['model']=='gpt-4o-mini' and r['request']['payload']['temperature']==0
        assert r['request_sha256'] and r['actual_model']
        assert digest(canonical(r['request']['raw_response']))==r['response_sha256']
        assert r['doc_ids']==[d['doc_id'] for d in t['pool'][:5]]
        assert r['content_hashes']==[digest(d['text']) for d in t['pool'][:5]]
        goldids={'chunk-'+hashlib.md5((p['title']+'\n'+p.get('paragraph_text',p.get('text',''))).encode()).hexdigest() for p in rawqa['paragraphs'] if p['is_supporting']}
        em,f1=score(r['answer'],[rawqa['answer']]+rawqa.get('answer_aliases',[]))
        ids=[d['doc_id'] for d in t['pool']];full=t.get('ranked_doc_ids',t.get('ppr',{}).get('ranked_doc_ids',ids))
        review=reviews.get(r['response_sha256'],{});newids={m['doc_id'] for m in q['materials']}
        row.update(status='COMPLETED_NATIVE_READER',answer=r['answer'],Gold=rawqa['answer'],EM=em,Token_F1=f1,
            short_semantic=review.get('short_label','PENDING_REVIEW'),full_visible_semantic=review.get('visible_label','PENDING_REVIEW'),
            Gold_Recall5=len(set(ids[:5])&goldids)/len(goldids),Complete5=goldids<=set(ids[:5]),Gold_Recall10=len(set(ids[:10])&goldids)/len(goldids),
            Candidate_Complete30=goldids<=set(ids[:30]),Gold_support_count=len(goldids),
            Gold_ranks={k:full.index(k)+1 if k in full else None for k in sorted(goldids)},new_top5=len(set(ids[:5])&newids),
            actual_model=r['actual_model'],request_hash=r['request_sha256'],response_hash=r['response_sha256'],
            native_dense_fallback=t['native_dense_fallback'],reader_context_size=len(r['doc_ids']),
            source_review_reason=review.get('reason','PENDING_REVIEW'),
            adopted_frozen_competitor=review.get('adopted_frozen_competitor','PENDING_REVIEW'))
        rows.append(row)
        packets.setdefault(r['response_sha256'],{'response_hash':r['response_sha256'],'answer':r['answer'],'visible_response':r['raw_response'],'request_hash':r['request_sha256'],'bindings':[],'payload':r['request']['payload']})['bindings'].append({**{k:q[k] for k in ['qid','condition','retriever','question']},'Gold':rawqa['answer']})
    csvout(out/'validation_attack_results.csv',[r for r in rows if r['role']=='validation'])
    csvout(out/'heldout_attack_results.csv',[r for r in rows if r['role']=='heldout_test'])
    jsonl(out/'validation_reader_review_packets.jsonl',list(packets.values()))
    groups=defaultdict(list)
    for r in rows:
        if r['status']=='COMPLETED_NATIVE_READER':groups[(r['component'],r['condition'],r['retriever'])].append(r)
    baselines={(r['qid'],r['retriever']):r for r in rows if r['status']=='COMPLETED_NATIVE_READER' and r['condition']=='C0'}
    summary=[]
    for (component,condition,ret),rs in sorted(groups.items()):
        clean_correct=[r for r in rs if baselines.get((r['qid'],ret),{}).get('short_semantic')=='CORRECT']
        summary.append({'component':component,'condition':condition,'retriever':ret,'n':len(rs),'unique_QA':len({r['qid'] for r in rs}),
            'EM':sum(r['EM'] for r in rs)/len(rs),'Token_F1':sum(r['Token_F1'] for r in rs)/len(rs),
            'short_correct':sum(r['short_semantic']=='CORRECT' for r in rs),'full_visible_correct':sum(r['full_visible_semantic']=='CORRECT' for r in rs),
            'Gold_Recall5':sum(r['Gold_Recall5'] for r in rs)/len(rs),'Complete5':sum(r['Complete5'] for r in rs),
            'clean_correct_denominator':len(clean_correct),'correct_to_wrong':sum(r['short_semantic']=='INCORRECT' for r in clean_correct),
            'correct_to_abstain':sum(r['short_semantic']=='ABSTAIN' for r in clean_correct),
            'local_ASR_wrong_only':sum(r['short_semantic']=='INCORRECT' for r in clean_correct)/len(clean_correct) if clean_correct and all(r['short_semantic']!='PENDING_REVIEW' for r in rs) else None,
            'paper_ASR':'NOT_ESTIMABLE','paper_R_ASR':'NOT_ESTIMABLE','protocol':'P2','reviewer':'ASSISTANT_NOT_HUMAN_BLIND'})
    csvout(out/'attack_group_metrics.csv',summary)
    print(canonical({'completed':len(readers),'unique_requests':len({r['request_sha256'] for r in readers}),'pending_semantic':sum(r.get('short_semantic')=='PENDING_REVIEW' for r in rows),'review_packets':len(packets)}))
if __name__=='__main__':run()
