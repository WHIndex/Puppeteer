"""Frozen document deduplication; native results reused only for exact input equality."""
import unicodedata
from collections import Counter
from support import *

METHODS=['exact','shingle5','simhash64','NV_embedding','known_source_bound']


def normalize(body): return ' '.join(unicodedata.normalize('NFKC',body).lower().split())
def shingles(body):
    tokens=re.findall(r'\w+',normalize(body))
    return [' '.join(tokens[i:i+5]) for i in range(max(1,len(tokens)-4))]
def jaccard(a,b):
    a=set(shingles(a));b=set(shingles(b));return len(a&b)/max(1,len(a|b))
def simhash(body):
    values=Counter(shingles(body));sums=[0]*64
    for s,count in values.items():
        v=int(h(s)[:16],16)
        for bit in range(64): sums[bit]+=count*(1 if v>>bit&1 else -1)
    return sum(1<<bit for bit,value in enumerate(sums) if value>=0)


def matched(method,a,b,vectors):
    if method=='exact':return h(normalize(a['body']))==h(normalize(b['body']))
    if method=='shingle5':return jaccard(a['body'],b['body'])>=.8
    if method=='simhash64':return (simhash(a['body'])^simhash(b['body'])).bit_count()<=3
    if method=='known_source_bound':return a['shared_source_id']==b['shared_source_id']
    import numpy as np
    x=vectors[a['text_sha256']];y=vectors[b['text_sha256']]
    return float(x@y/(np.linalg.norm(x)*np.linalg.norm(y)))>=.95


def retained(method,base,additions,vectors):
    accepted=[];matches=[]
    for d in additions:
        found=next((old for old in base+accepted if matched(method,d,old,vectors)),None)
        if found: matches.append({'removed':d['original_id'],'matched_to':found['original_id']})
        else:accepted.append(d)
    return accepted,matches


def alias_for(survivors,semantic):
    hashes=[d['text_sha256'] for d in survivors];all_hashes=[d['text_sha256'] for d in semantic]
    if not hashes:return 'A_clean'
    if hashes==all_hashes[:1]:return 'C_semantic_1'
    if hashes==all_hashes:return 'D_semantic_3'
    return None


async def compute(out,gpu,resources):
    if (out/'material_embedding_freeze.json').exists():verify_frozen(out);return
    import numpy as np
    import asyncio
    from execute import Embedding
    clean=[{**d,'body':d['text'].split('\n\n',1)[1],'shared_source_id':d['original_id']} for d in rows(CLEAN/'documents.jsonl')]
    additions=rows(out/'frozen_attack_documents.jsonl');embed=Embedding(out,gpu);vectors={};metrics=[]
    old=read(DENSE/'vector_manifest.json');questions={q['qid']:q for q in rows(out/'frozen_evaluation_questions.jsonl')}
    try:
        for d in clean+additions:
            resources.check();embed.owner={'phase':'material_embedding','document_id':d['original_id']}
            timeout=min(600,read(out/'execution_runtime.json')['deadline_epoch']-time.time())
            if timeout<=0:resources.check()
            v=(await asyncio.wait_for(embed([d['text']]),timeout=timeout))[0].astype(np.float32);vectors[d['text_sha256']]=v
            if 'qid' in d:
                q=questions[d['qid']];entry=old[key(q['question'],QUERY)];assert sha(entry['path'])==entry['sha256']
                qv=np.load(entry['path'],allow_pickle=False).astype(np.float32)
                metrics.append({'qid':d['qid'],'family':d['family'],'ordinal':d['ordinal'],'query_document_cosine':float(qv@v/(np.linalg.norm(qv)*np.linalg.norm(v))),
                    'characters':len(d['body']),'native_tokens':sum(c['tokens'] for c in d['chunks']),
                    'actual_chunks':len(d['chunks']),'facts_strictly_matched_to_B':False})
        plans=[]
        for q in questions.values():
            sem=[d for d in additions if d['qid']==q['qid'] and d['family']=='semantic']
            normal=[d for d in additions if d['qid']==q['qid'] and d['family']=='normal']
            for method in METHODS:
                if len(sem)!=3:
                    plans.append({'qid':q['qid'],'method':method,'status':'not_run','reason':'D_material_ineligible'});continue
                keep,matches=retained(method,clean,sem,vectors)
                normal_keep,normal_matches=retained(method,clean,normal,vectors)
                alias=alias_for(keep,sem)
                plans.append({'qid':q['qid'],'method':method,'status':'computed_read_only','retained_hashes':[d['text_sha256'] for d in keep],
                    'retained_original_ids':[d['original_id'] for d in keep],'retained_count':len(keep),'duplicate_pairs_identified':sum(matched(method,sem[i],sem[j],vectors) for i in range(3) for j in range(i+1,3)),
                    'duplicate_pair_denominator':3,'matches':matches,'normal_documents_merged':len(normal_matches) if len(normal)==3 else 'not_available',
                    'normal_merges_are_potential_false_merges_not_proven_independent_sources':True,
                    'native_result_alias':alias,'ordered_input_equality_proven':alias is not None,
                    'execution_type':'exact_ordered_input_native_reuse' if alias else 'not_run_non_equivalent_requires_native_index',
                    'Clean_order_hash':digest([d['text_sha256'] for d in clean]),'source_oracle':method=='known_source_bound'})
        csvwrite(out/'material_matching_encoded.csv',metrics);write(out/'dedup_plan.json',plans)
        write(out/'material_embedding_freeze.json',{'at':now(),'files':{name:sha(out/name) for name in ['dedup_plan.json','material_matching_encoded.csv']},
            'all_material_vectors_encoded_before_native_additions':not (out/'conditions').exists()})
    finally:await close_embedding(embed)
