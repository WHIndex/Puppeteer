"""Invoke unchanged native OpenIE on the two already frozen documents only."""
import argparse,fcntl,os,sys,json
from dataclasses import asdict
from pathlib import Path
import entry
c=entry.c
sys.path.insert(0,str(entry.ROOT))
os.environ['LITELLM_LOCAL_MODEL_COST_MAP']='True'


def main(run,test):
    entry.verify(run);c.RUN=run
    from recovery import RecoveryLedger
    from native_runner.task_ledger import NativeLLM
    from material_validation.material_manifest_validator import source_text
    from src.hipporag.information_extraction.openie_openai import OpenIE
    lock=(run/'execution.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    name='NORMAL_RELATED' if test else 'NORMAL_UNRELATED'
    condition=next(x for x in c.read(run/'next_native_plan.json')['conditions'] if x['name']==name)
    assert c.sha(condition['materials'])==condition['sha256']
    material=c.read(condition['materials'])['materials'];assert len(material)==1
    material=material[0];source=material['source'];assert c.sha(source['file'])==source['file_sha256']
    passage=source_text(source);assert c.digest(passage)==material['content_sha256'];key=c.docid(passage)
    ledger=RecoveryLedger(run/'native_tasks.sqlite');auth=c.read(run/'authorization.json');endpoint=os.environ['OPENAI_BASE_URL']
    client=None
    if not test:
        check=c.read(run/'openie_prefill_offline_test.json')
        assert check['status']=='PASS' and check['code_sha256']==c.sha(__file__)
        from openai import OpenAI
        client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=endpoint,max_retries=0,timeout=180)
    def transport(payload):return client.chat.completions.create(**payload).model_dump()
    llm=NativeLLM(ledger,endpoint,auth['stage_caps'],transport if client else None,not test);llm.stage='openie'
    extraction=OpenIE(llm).openie(key,passage)
    assert not any(x.metadata.get('error') for x in extraction.values())
    if test:
        existing=next(x for x in c.read(run/'native_conditions'/name/'index/openie_results_ner_gpt-4o-mini.json')['docs'] if x['idx']==key)
        assert existing['extracted_entities']==extraction['ner'].unique_entities
        assert existing['extracted_triples']==extraction['triplets'].triples
        c.put(run/'openie_prefill_offline_test.json',{'status':'PASS','API_calls':0,'native_NER_and_triples_identical':True,'code_sha256':c.sha(__file__)})
    else:
        c.put(run/'cache_prefill'/'NORMAL_UNRELATED_openie.json',{'at':c.now(),'status':'REAL_NATIVE_OPENIE_EXACT_CACHE_PREFILL_ONLY',
               'doc_id':key,'text_sha256':c.digest(passage),'source_text':passage,
               'native_extraction':{k:asdict(v) for k,v in extraction.items()},
               'core_unchanged':True,'no_index_write':True,'code_sha256':c.sha(__file__)})
    print(json.dumps({'condition':name,'offline_test':test,'entities':len(extraction['ner'].unique_entities),'triples':len(extraction['triplets'].triples)}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prefill-openie-test','prefill-openie']);p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();main(a.run.resolve(),a.mode=='prefill-openie-test')
