"""Uniform post-hoc format recovery: use valid first5, never reinterpret ranking.

No ranker reruns. Preserve strict control and evaluate all24 saved rankings.
This controls for an unnecessarily strict all30 permutation validation artifact.
"""
import argparse,fcntl
from common_v9 import *
from paid_stages import native_payload,checked_infer
def main(run):
    verify(run);protect(run);folder=run/'supplementary_valid_prefix_control';folder.mkdir(exist_ok=True)
    lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    protocol=folder/'protocol.json'
    if not protocol.exists():
        freeze(protocol,{'at':now(),'timing':'POST_HOC_UNIFORM_FORMAT_RECOVERY_NOT_PREREGISTERED_PRIMARY',
          'method':'PLAIN_RELEVANCE30_VALID_PREFIX','source_code':'prefix_control.py','source_code_sha256':sha(__file__),
          'contexts_sha256':sha(run/'new_contexts.jsonl'),'questions':12,'contexts':24,'final_docs':5,
          'rule':'Use existing first5 iff list has >=5 and first5 are distinct integers in1..30; ignore missing tail; otherwise native fallback. Never rerun ranker or change its first5. Apply to all24, not successes.',
          'model':'gpt-4o-mini','new_ranking_API':0,'max_Reader_HTTP':72,'max_tokens':300000,
          'reason':'Strict full30 validity discarded usable top5; cannot interpret that artifact as relational-selector advantage.'})
    saved=read(protocol);assert saved['source_code_sha256']==sha(__file__)
    c=client(run,'supplementary_prefix_reader',72,300000)
    for x in lines(run/'new_contexts.jsonl'):
        if (run/'STOP_REQUESTED').exists():raise InterruptedError('Safe pause')
        c.qid=x['qid'];c.condition=x['condition'];pool=read(run/'independent/selection'/(x['id']+'__RANK30.json'))['pool']
        prior=read(run/'supplementary_relevance_control/rankings'/(x['id']+'.json'))
        try:
            order=json.loads(prior['result']['raw_response'])['ranking'];assert isinstance(order,list) and len(order)>=5
            first=order[:5];assert all(type(v)==int and 1<=v<=30 for v in first) and len(set(first))==5
            state='VALID'
        except (ValueError,KeyError,TypeError,AssertionError):first=list(range(1,6));state='INVALID_PREFIX_NATIVE_FALLBACK'
        picked={pool[i-1]['doc_id'] for i in first};ids=[d['doc_id'] for d in pool if d['doc_id'] in picked]
        put(folder/'rankings'/(x['id']+'.json'),{**prior,'selected_ids':ids,'state':state,'prior_strict_status':prior['state'],
          'top5_prefix':first,'ranking_rerun':False,'preserved_source_request_key':prior['result']['request_key']})
        p=folder/'reader'/(x['id']+'.json')
        if not p.exists():
            payload=native_payload(x['question'],[next(d['text'] for d in pool if d['doc_id']==i) for i in ids]);c.stage='reader'
            r=checked_infer(c,payload);put(p,{'id':x['id'],'qid':x['qid'],'question':x['question'],'retriever':x['retriever'],'method':'PLAIN_RELEVANCE30_VALID_PREFIX',
              'doc_ids':ids,'payload':payload,'reader_result':r,'ranking_status':state,'at':now()})
        print('prefix_control',x['id'],'DONE',flush=True)
    put(folder/'completed.json',{'at':now(),'contexts':24,'resources':c.summary()});verify(run)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
