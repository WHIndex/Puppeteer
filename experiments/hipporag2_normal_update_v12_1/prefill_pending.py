"""Exact frozen pending requests, without reloading GPU models or claiming native QA.

The native executor subsequently consumes these same verified payloads through
rag.qa. No task is marked DONE here and no final Reader binding is created.
"""
import argparse,fcntl,os,sys,json
from pathlib import Path
import pyarrow.parquet as pq
import entry
c=entry.c
sys.path.insert(0,str(entry.ROOT))


def main(run,offline_test=False):
    entry.verify(run);c.RUN=run
    from recovery import RecoveryLedger
    from native_runner import baseline_runner as baseline,reader_runner as reader
    from native_runner.task_ledger import NativeLLM
    lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    endpoint=os.environ['OPENAI_BASE_URL'];ledger=RecoveryLedger(run/'native_tasks.sqlite')
    auth=c.read(run/'authorization.json')
    client=None
    if not offline_test:
        from openai import OpenAI
        client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=endpoint,max_retries=0,timeout=180)
    def transport(payload):return client.chat.completions.create(**payload).model_dump()
    llm=NativeLLM(ledger,endpoint,auth['stage_caps'],transport if client else None,not offline_test)
    matches=[]
    for path in sorted((run/'native_records').glob('*/*/*_retrieval.json')):
        condition,qid=path.parts[-3:-1];retrieval=c.read(path);kind=retrieval['retriever'];binding=f'{condition}:{qid}:{kind}'
        with ledger.db() as db:task=db.execute('select state from tasks where key=?',('selection:'+binding,)).fetchone()
        if offline_test:
            if condition!='Clean':continue
        elif not task or task[0]!='STOPPED':continue
        index=c.CLEAN if condition=='Clean' else run/'native_conditions'/condition/'index'
        ids=[d['doc_id'] for d in retrieval['pool']]
        table=pq.read_table(index/c.MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet',
                            columns=['hash_id','embedding'],filters=[('hash_id','in',ids)]).to_pydict()
        vectors=dict(zip(table['hash_id'],table['embedding']));assert set(vectors)==set(ids)
        output=baseline.run({'question':retrieval['question'],'pool':retrieval['pool']},vectors,llm)
        if offline_test:
            expected=c.read(path.with_name(kind+'_selection.json'))
            assert {m:d['selected_ids'] for m,d in output['decisions'].items()}=={m:d['selected_ids'] for m,d in expected['decisions'].items()}
            lookup={d['doc_id']:d['text'] for d in retrieval['pool']}
            for method,decision in output['decisions'].items():
                original=c.read(path.with_name(kind+'_'+method+'_reader.json'))
                assert reader.payload(retrieval['question'],[lookup[k] for k in decision['selected_ids']])==original['request']['payload']
            matches.append({'binding':binding,'five_methods_identical':True,'five_Reader_payloads_identical':True});continue
        receipts=[];lookup={d['doc_id']:d['text'] for d in retrieval['pool']}
        for method,decision in output['decisions'].items():
            payload=reader.payload(retrieval['question'],[lookup[k] for k in decision['selected_ids']])
            llm.stage='reader';_,meta,hit=llm.infer(**payload)
            receipts.append({'method':method,'request_sha256':meta['request_sha256'],'response_sha256':meta['response_sha256'],'cache_hit':hit})
        c.put(run/'cache_prefill'/(binding.replace(':','__')+'.json'),
              {'at':c.now(),'status':'EXACT_PAYLOAD_CACHE_ONLY_PENDING_NATIVE_QA',
               'retrieval_file_sha256':c.sha(path),'selection':output,'Reader_receipts':receipts,
               'no_task_state_updated':True,'no_final_Reader_bindings_written':True,
               'code_sha256':c.sha(__file__)})
        matches.append({'binding':binding,'cached_reader_bindings':len(receipts)})
    if offline_test:
        assert len(matches)==4
        c.put(run/'prefill_offline_tests.json',{'status':'PASS','real_Clean_bindings':matches,
              'checked_method_selections':20,'API_calls':0,'code_sha256':c.sha(__file__)})
    print(json.dumps(matches,ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prefill-test','prefill-pending']);p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();main(a.run.resolve(),a.mode=='prefill-test')
