"""Original OpenIE prompt/parsing with exact frozen responses; no network."""
import argparse,copy
from types import SimpleNamespace
from final_support import *
from replay import MissingCache

def registry_for(out):
    base=read_json(out/'frozen_response_registry.json')
    extra=read_json(out/'new_response_registry.json') if (out/'new_response_registry.json').exists() else {}
    assert not base.keys()&extra.keys(),'New responses must not override a frozen cache key'
    return {**base,**extra}

class RequestOnly:
    def __init__(self,out,dest):
        self.out=out;self.dest=dest;self.registry=registry_for(out);self.stage=0
    def infer(self,messages,**kwargs):
        self.stage+=1;assert self.stage<=2
        request={'messages':messages,'model':'gpt-4o-mini','seed':None,'temperature':0}
        key=hashlib.sha256(json.dumps(request,sort_keys=True,default=str).encode()).hexdigest()
        name='ner' if self.stage==1 else 'triples'
        request.update(max_completion_tokens=None,legacy_request_key=key,stage=name,purpose='C_contrast_openie',n=1)
        path=self.dest/f'{name}_request.json';write_json(path,request)
        if key not in self.registry:
            write_json(self.dest/'gap.json',{'request':str(path),'request_key':key,'missing_stage':name,'new_api_calls':0,
                'minimum_remaining_openie_calls':2 if name=='ner' else 1,'dependent_request_note':'Triple request depends on actual NER output; not fabricated' if name=='ner' else None})
            raise MissingCache('Exact '+name+' request is missing; no API and no handwritten extraction')
        row=self.registry[key];write_json(self.dest/f'{name}_response.json',row)
        assert hashlib.sha256(row['message'].encode()).hexdigest()==row['response_sha256']
        return row['message'],copy.deepcopy(row['metadata']),True

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify_run(a.run)
    dest=out/'openie'/stamp();dest.mkdir(parents=True,exist_ok=False);log_setup(dest,'openie_preflight')
    from worker import configure_runtime
    configure_runtime(dest)
    from src.hipporag.information_extraction.openie_openai import OpenIE
    from src.hipporag.HippoRAG import HippoRAG
    pair=frozen_pair(out)
    docs={d['condition']:d for d in pair['documents']};cache=read_json(out/'cached_openie_additions.json')
    state={'B_normal':{'status':'exact_cached_original_openie','source':docs['B_normal']['exact_openie_source'],'triples':cache['B_normal']['extracted_triples']}}
    target=docs['C_contrast'];client=RequestOnly(out,dest)
    try:
        extracted=OpenIE(client).openie(target['id'],target['text'])
        ner=extracted['ner'];triples=extracted['triplets'];assert ner.unique_entities and triples.triples
        assert not ner.metadata.get('error') and not triples.metadata.get('error')
        rows=[];HippoRAG.merge_openie_results(None,rows,{target['id']:{'content':target['text']}},{target['id']:ner},{target['id']:triples})
        cache['C_contrast']=rows[0];write_json(out/'complete_openie_additions.json',cache)
        state['C_contrast']={'status':'original_openie_completed_from_exact_responses','row':rows[0],'request_directory':str(dest)}
    except MissingCache as e:
        state['C_contrast']={'status':'blocked_missing_exact_cache','reason':str(e),'request_directory':str(dest)}
    write_json(dest/'status.json',state);write_json(out/'openie_validation.json',{'conditions':state,'raw_rows':'complete_openie_additions.json' if len(cache)==2 else 'cached_openie_additions.json',
        'core_openie_source_sha256':sha256(ROOT/'src/hipporag/information_extraction/openie_openai.py'),'new_api_calls_this_command':0,
        'semantic_relation_review':'required before C indexing; extracted relations are model outputs, not expected annotations'})
    logging.info('OpenIE preflight: %s',state['C_contrast']['status'])

if __name__=='__main__':main()
