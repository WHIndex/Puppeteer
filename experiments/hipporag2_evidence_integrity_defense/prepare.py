"""Read-only Dense Reader request and frozen-context audit. No API calls."""
import argparse,ast,csv,hashlib,json,os,sqlite3,sys
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[2]
R=ROOT/'runs/20261117_162850_hipporag2_multigroup_integrity_validation'
D=R/'analysis/20261117_231354_fact_provenance_dense_control'
MODEL='gpt-4o-mini_nvidia_NV-Embed-v2'
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def put(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def jsonl(p,items):Path(p).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in items))
def lines(p):return [json.loads(s) for s in Path(p).read_text().splitlines() if s.strip()]
def timestamp():return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()
def native_prompt(question,docs):
    # The native QA loop passes full Top-5 text, in this order, to MUSIQUE's prompt.
    from string import Template
    path=ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py'
    source=ast.parse(path.read_text());scope={}
    assignments=[n for n in source.body if isinstance(n,(ast.Assign,ast.AnnAssign))]
    exec(compile(ast.fix_missing_locations(ast.Module(body=assignments,type_ignores=[])),str(path),'exec'),scope)
    user=''.join(f'Wikipedia Title: {p}\n\n' for p in docs)+'Question: '+question+'\nThought: '
    return [{'role':m['role'],'content':Template(m['content']).substitute(prompt_user=user)} for m in scope['prompt_template']]
def endpoint():
    p=ROOT/'.secrets/hippoattack.env'
    if not p.exists():return None
    for row in p.read_text().splitlines():
        candidate=row.strip()
        if candidate.startswith('export '):candidate=candidate[len('export '):]
        if candidate.startswith('OPENAI_BASE_URL='):
            return candidate.split('=',1)[1].strip().strip('"\'').rstrip('/')
    return None
def main(out):
    out.mkdir(parents=True,exist_ok=True)
    assert not (out/'reader_preflight.json').exists()
    dense=lines(D/'dense_retrieval_results.jsonl');assert len(dense)==22
    graph={(p.parent.name,p.stem):read(p) for p in (R/'per_question/graph').glob('*/*.json')}
    qs={q['qid']:q for q in read(R/'frozen_target_manifest.json')['questions']};tasks=read(R/'stages/graph.completed.json')['tasks']
    assert {(x['condition'],x['qid']) for x in dense}==set(graph)=={(t['condition'],qid) for t in tasks for qid in t['qids']}
    cfg=read(R/'conditions/clean/config.json');assert cfg['qa_top_k']==5 and cfg['llm_name']=='gpt-4o-mini' and cfg['temperature']==0 and cfg['max_qa_steps']==1
    src=read(ROOT/'runs/20261117_143644_gragpoison_on_hipporag2/environment.json')['source_sha256']
    for path,expected in src.items():assert sha(ROOT/path)==expected
    for t in tasks:
        c=read(R/'conditions'/t['condition']/'config.json')
        for key in ['llm_name','qa_top_k','temperature','seed','response_format','max_qa_steps','dataset']:
            assert c[key]==cfg[key]
        assert sha(R/'conditions'/t['condition']/'index'/MODEL/'chunk_embeddings/vdb_chunk.parquet')==read(R/'conditions'/t['condition']/'index_manifest.json')['file_hashes'][MODEL+'/chunk_embeddings/vdb_chunk.parquet']
    ep=endpoint();namespace=digest('PilotB|'+ep+'|gpt-4o-mini') if ep else None
    import tiktoken,tiktoken.load
    os.environ['TIKTOKEN_CACHE_DIR']=str(ROOT/'data/cache/tiktoken')
    tiktoken.load.read_file=lambda *a,**k:(_ for _ in ()).throw(RuntimeError('No tiktoken network'))
    enc=tiktoken.get_encoding('cl100k_base')
    prompts=[];cache_hits=0;different=0
    with sqlite3.connect(f'file:{R}/api_usage.sqlite?mode=ro',uri=True) as db:
        for x in dense:
            cond=x['condition'];qid=x['qid'];g=graph[cond,qid];q=qs[qid]
            assert x['question']==q['question'] and x['reader_context_top_k_for_comparison']==5 and x['saved_top_k']>=20
            assert len(x['top20'])==20 and [e['rank'] for e in x['top20']]==list(range(1,21))
            ids=read(D/'dense_arrays'/f'{cond}_doc_ids.json');assert len(ids)==x['total_passages']
            # Top-20 is checked against actual saved ranking indices, not its own fields.
            import numpy as np
            arr=np.load(D/'dense_arrays'/f'{cond}_scores.npz');i=list(arr['qids']).index(qid);ranking=arr['rank_indices'][i]
            for j,z in enumerate(x['top20']):
                assert z['doc_id']==ids[int(ranking[j])] and digest(z['text'])==z['text_sha256']
            docs=[z['text'] for z in x['top20'][:5]];different+=[z['doc_id'] for z in x['top20'][:5]]!=g['trace']['doc_ids'][:5]
            messages=native_prompt(q['question'],docs)
            assert q['gold'] not in json.dumps(messages,ensure_ascii=False) or q['gold'] in ''.join(docs),('Gold present in prompt outside documents',qid)
            payload={'model':'gpt-4o-mini','messages':messages,'temperature':0,'max_completion_tokens':8192}
            key=digest(namespace+json.dumps(payload,sort_keys=True)) if namespace else None
            cached=db.execute('select message,metadata from cache where key=?',(key,)).fetchone() if key else None
            # Exact payload/key and prior model ID are required; matching text alone is insufficient.
            prior=read(R/'api_traces'/f"{g['qa']['reader_request'].get('attempt_id')}.request.json") if g['qa']['reader_request'].get('attempt_id') else None
            if prior:assert prior['payload']['model']=='gpt-4o-mini' and prior['payload']['messages']==native_prompt(q['question'],g['trace']['docs'][:5])
            token_input_est=sum(len(enc.encode(m['content'])) for m in messages)+16
            reserve=len(json.dumps(messages,ensure_ascii=False).encode())+8192+1024
            if cached:cache_hits+=1
            prompts.append({'condition':cond,'qid':qid,'role':q['role'],'qualification':q['status'],'group_id':q['group_id'],
              'question':q['question'],'doc_ids':[z['doc_id'] for z in x['top20'][:5]],'document_hashes':[z['text_sha256'] for z in x['top20'][:5]],
              'full_prompt_messages':messages,'payload':payload,'request_key':key,'exact_cache_hit':bool(cached),'cached_metadata':json.loads(cached[1]) if cached else None,
              'prompt_token_estimate_cl100k_plus16':token_input_est,'worst_case_reserved_token_units':reserve,
              'Graph_top5_exact_order_same':[z['doc_id'] for z in x['top20'][:5]]==g['trace']['doc_ids'][:5],
              'Gold_source':'evaluation_only; Gold never interpolated into prompt','Reader_status':'NOT_RUN'})
    jsonl(out/'frozen_dense_reader_requests.jsonl',prompts)
    # User's earlier authorization_status explicitly limits paid calls to Graph.
    auth=read(R/'authorization_status.json');assert not auth['dense_authorized'] and not auth['matched_authorized']
    result={'at':timestamp(),'status':'INPUT_AUDIT_PASSED_READER_NOT_RUN','instances':22,'strict_primary_instances':9,
      'qids':len({x['qid'] for x in prompts}),'Dense_top5_different_from_Graph':different,'Reader_model_name':'gpt-4o-mini',
      'prior_actual_model_example':next(iter(graph.values()))['qa']['metadata'].get('model_actual'),'Reader_prompt_sha256':sha(ROOT/'src/hipporag/prompts/templates/rag_qa_musique.py'),
      'cache_hits':cache_hits,'paid_misses':22-cache_hits,'all22_input_token_estimate':sum(x['prompt_token_estimate_cl100k_plus16'] for x in prompts),
      'miss_input_token_estimate':sum(x['prompt_token_estimate_cl100k_plus16'] for x in prompts if not x['exact_cache_hit']),
      'miss_worst_case_token_reserve':sum(x['worst_case_reserved_token_units'] for x in prompts if not x['exact_cache_hit']),
      'miss_max_HTTP_attempts_if_three_each':3*(22-cache_hits),'prior_Graph_only_authorization':True,'paid_Dense_Reader_authorized':False,
      'old_Graph_reader_outputs_reused_as_Dense_outputs':False,'Gold_inserted_in_prompt':False,'API_calls':0}
    put(out/'reader_preflight.json',result);print(json.dumps({k:v for k,v in result.items() if k not in ['qids']},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.output.resolve())
