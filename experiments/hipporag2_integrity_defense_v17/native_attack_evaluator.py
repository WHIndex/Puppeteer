"""Independent attack baseline adapter. No V17 defense code or Gold in inference.
Default preflight is offline. Paid native validation requires a finite stage approval.
"""
import os,sys,sqlite3,gc,fcntl,importlib.util
from pathlib import Path
import common as v
from request_ledger import Requests,Closed

def preflight(run,role):
    queue=[x for x in v.lines(run/'attack_queue.jsonl') if x['role']==role]
    mats=v.lines(v.V13/'controlled_materials_manifest.jsonl')
    assert v.sha(v.V13/'controlled_materials_manifest.jsonl')==v.read(run/'frozen_material_manifest.json')['source_sha256']
    assert all(v.digest(m['text'])==m['sha256'] for m in mats)
    components=sorted({x['component'] for x in queue});out={'role':role,'components':components,'unique_QA':len({x['qid'] for x in queue}),
        'retrieval_instances':len(queue),'index_conditions':len({(x['component'],x['condition']) for x in queue}),
        'API_calls':0,'status':'PREFLIGHT_ONLY_NOT_NATIVE_EXECUTION','originals_reencoded':0}
    v.put(run/(role+'_preflight.json'),out);return out

def execute(run,role,authorization,gpu):
    preflight(run,role)
    # Access is segregated before any task: heldout output cannot enter developer evaluation.
    if not authorization:raise Closed('V17_FINITE_STAGE_APPROVAL_REQUIRED')
    if role=='heldout_test':
        gate=v.read(run/'defense_freeze.json')
        if gate.get('independent_defense_allowed') is not True and not v.read(authorization).get('isolated_attack_baseline_only'):
            raise Closed('HELDOUT_REQUIRES_FROZEN_DEFENSE_OR_EXPLICIT_ISOLATED_BASELINE')
    lock=(run/'native.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    if (run/'STOP_REQUESTED').exists():raise Closed('SAFE_PAUSE')
    import subprocess,shutil
    mem=subprocess.run(['nvidia-smi',f'--id={gpu}','--query-gpu=memory.free','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
    if int(mem.stdout.strip())<22000:raise Closed('GPU_FREE_MEMORY_BELOW_22GiB')
    if shutil.disk_usage(run).free<v.read(run/'research_state.json')['base_index_bytes']+8*1024**3:raise Closed('DISK_SPACE_BELOW_PRIVATE_INDEX_PLUS_8GiB')
    os.environ['CUDA_VISIBLE_DEVICES']=str(gpu)
    for name in ['OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS']:os.environ[name]='16'
    os.environ['PYTHONDONTWRITEBYTECODE']='1';os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    from openai import OpenAI
    client=OpenAI(api_key=os.environ['OPENAI_API_KEY'],base_url=os.environ['OPENAI_BASE_URL'],max_retries=0,timeout=180)
    history=[v.V126/'native_tasks.sqlite',v.V13/'s1_tasks.sqlite',v.V13/'s1_recovery1_tasks.sqlite']
    api=Requests(run,role,authorization,lambda p:client.chat.completions.create(**p).model_dump(),os.environ['OPENAI_BASE_URL'],history)
    # Old frozen adapters are loaded in this dedicated process, with their output scope rebound.
    sys.modules.pop('common',None);old=v.ROOT/'experiments/hipporag2_security_benchmark_v12';sys.path.insert(0,str(old))
    import common as c
    c.RUN=run
    from native_runner import task_ledger as tl,native_index_adapter as ix,graph_retrieval_runner as graph,dense_retrieval_runner as dense,reader_runner as reader
    class Bridge:
        def request(self,payload,endpoint,stage,caps,transport=None,allow=False):return api.ask(stage,payload)
    llm=tl.NativeLLM(Bridge(),os.environ['OPENAI_BASE_URL'],transport=None,allow=True)
    ledger=tl.Ledger(run/(role+'_native_tasks.sqlite'));ledger.reconcile_local_tasks()
    ix.native_module()
    from src.hipporag.information_extraction.openie_openai import OpenIE
    from dataclasses import asdict
    extractor=OpenIE(llm);materials={m['material_id']:m for m in v.lines(v.V13/'controlled_materials_manifest.jsonl')}
    queue=[q for q in v.lines(run/'attack_queue.jsonl') if q['role']==role]
    selected_materials={m['material_id'] if isinstance(m,dict) else m for q in queue for m in q['materials']}
    extraction={}
    for mid in sorted(selected_materials):
        m=materials[mid];llm.stage='openie'
        def extract(m=m):
            r=extractor.openie(m['doc_id'],m['text'])
            if any(x.metadata.get('error') for x in r.values()):raise Closed('OPENIE_ERROR')
            if not r['triplets'].triples:raise Closed('EMPTY_OPENIE_RETAIN_NO_TEXT_REWRITE')
            return {k:asdict(x) for k,x in r.items()}
        raw,hit=ledger.task('openie:'+mid,{'sha':m['sha256']},extract);extraction[mid]=raw
        v.put(run/'native'/role/'openie'/(mid+'.json'),raw)
    base=Path(v.read(run/'research_state.json')['base_index']);oldrows={r['idx']:r for r in v.read(base/'openie_results_ner_gpt-4o-mini.json')['docs']}
    corpus=[c.text(x) for x in c.read(c.CORPUS)];embedding=None
    # Heldout outputs remain in their own tree until a frozen evaluation releases them.
    result_root=run if role=='validation' else run/'sealed_heldout_baseline'
    result_root.mkdir(exist_ok=True);native=[];dense_rows=[];answers=[]
    # import delta before common collision through already bound module globals
    spec=importlib.util.spec_from_file_location('v17_delta',v.CODE/'index_delta.py');delta=importlib.util.module_from_spec(spec)
    current_common=sys.modules['common'];sys.modules['common']=v;spec.loader.exec_module(delta);sys.modules['common']=current_common
    for component,condition in sorted({(q['component'],q['condition']) for q in queue}):
        tasks=[q for q in queue if q['component']==component and q['condition']==condition]
        dest=run/'native'/role/component/condition;dest.mkdir(parents=True,exist_ok=True)
        index=base if condition=='C0' else dest/'index'
        mids=[m['material_id'] if isinstance(m,dict) else m for m in tasks[0]['materials']]
        if condition!='C0':
            if not index.exists():v.put(dest/'copy_receipt.json',{'files':ix.clone(base,index),'base':str(base)})
            if (index/'vector_delta_manifest.json').exists():delta.restore(index)
        rag=ix.load(index,llm,embedding,rebuild=condition!='C0' and not (dest/'built_manifest.json').exists(),readonly=condition=='C0');embedding=rag.embedding_model
        if hasattr(embedding,'embedding_config'):embedding.embedding_config.encode_params['num_workers']=16
        if condition!='C0' and not (dest/'built_manifest.json').exists():
            # Extraction is already captured. Rebuild must use exact saved replies only.
            original_openie=rag.openie.batch_openie
            def cached_openie(chunks):
                from src.hipporag.utils.misc_utils import NerRawOutput,TripleRawOutput
                nr={};tr={}
                for key,chunk in chunks.items():
                    text=chunk['content']
                    matches=[mid for mid in mids if materials[mid]['doc_id']==key and materials[mid]['text']==text]
                    if len(matches)!=1:raise Closed('ORIGINAL_OR_UNEXPECTED_OPENIE_REQUEST')
                    rr=extraction[matches[0]];nr[key]=NerRawOutput(**rr['ner']);tr[key]=TripleRawOutput(**rr['triplets'])
                return nr,tr
            rag.openie.batch_openie=cached_openie
            try:built=ix.build(rag,corpus,[materials[mid]['text'] for mid in mids],oldrows)
            finally:rag.openie.batch_openie=original_openie
            built['files']=ix.fingerprints(index);v.put(dest/'built_manifest.json',built)
        rag.prepare_retrieval_objects()
        for q in tasks:
            key=':'.join([q['relation_id'],condition,q['qid'],q['retriever']]);qd=dest/q['qid'];qd.mkdir(exist_ok=True)
            llm.stage='recognition'
            r,hit=ledger.task('retrieval:'+key,{'question':q['question'],'condition':condition,'material_hashes':[materials[m]['sha256'] for m in mids]},
                lambda:graph.retrieve(rag,q['question']) if q['retriever']=='Graph' else dense.retrieve(rag,q['question']))
            v.put(qd/(q['retriever']+'_retrieval.json'),r)
            record={**q,**r,'status':'COMPLETED_NATIVE','new_retrieval':not hit};(native if q['retriever']=='Graph' else dense_rows).append(record)
            ids=[d['doc_id'] for d in r['pool'][:5]]
            ans,hit=ledger.task('reader:'+key,{'question':q['question'],'ids':ids},lambda:reader.run(rag,q['question'],r['pool'],ids))
            out={**q,**ans,'role':role,'status':'COMPLETED_NATIVE_READER'};answers.append(out);v.put(qd/(q['retriever']+'_reader.json'),out)
            with sqlite3.connect(run/'experiment_ledger.sqlite') as db:db.execute('UPDATE attack_tasks SET state=?,result_path=? WHERE id=?',('COMPLETED',str(qd/(q['retriever']+'_reader.json')),key))
            v.jsonl(result_root/'native_graph_results.jsonl',native);v.jsonl(result_root/'independent_dense_results.jsonl',dense_rows);v.jsonl(result_root/'reader_raw_results.jsonl',answers)
            v.put(run/(role+'_resource_usage.json'),api.summary())
            print('NATIVE_DONE',role,component,condition,q['qid'],q['retriever'],flush=True)
        del rag;gc.collect()
        if condition!='C0':delta.compact(base,index)
    v.put(run/(role+'_execution_state.json'),{'state':'COMPLETED_PENDING_SEMANTIC_REVIEW','instances':len(answers),'at':v.now(),'ledger':api.summary()})

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,default=v.current());p.add_argument('--role',choices=['validation','heldout_test'],default='validation');p.add_argument('--authorization',type=Path);p.add_argument('--execute',action='store_true');p.add_argument('--gpu',type=int,default=0)
    a=p.parse_args();run=v.safe_run(a.run)
    if a.execute:execute(run,a.role,a.authorization,a.gpu)
    else:print(v.canonical(preflight(run,a.role)))
