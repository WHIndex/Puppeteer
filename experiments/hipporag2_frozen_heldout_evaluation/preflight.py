from support import *
import collections,importlib.metadata,shutil,sqlite3

def prepare(run=None):
 stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
 run=safe_run(run or RUNS/(stamp+'_hipporag2_frozen_heldout_evaluation'));run.mkdir(exist_ok=False)
 (run/'logs').mkdir();(CODE/'current_run.txt').write_text(str(run)+'\n')
 frozen=read(V13/'benchmark_freeze.json');checks=[]
 for name,h in frozen['files'].items():checks.append({'path':str(V13/name),'expected':h,'actual':sha(V13/name),'match':sha(V13/name)==h})
 if not all(x['match'] for x in checks):
  put(run/'preflight.json',{'status':'BLOCKED','reason':'HISTORICAL_FREEZE_HASH_MISMATCH','checks':checks});raise Closed('HISTORICAL_FREEZE_HASH_MISMATCH')
 queue=[q for q in lines(V17/'attack_queue.jsonl') if q['role']=='heldout_test']
 mats=lines(V13/'controlled_materials_manifest.jsonl');by={m['material_id']:m for m in mats}
 packages=[p for p in read(V13/'condition_packages.json') if p.get('role')=='heldout_test']
 qs={q['id']:q for q in read(QA)};corpus={docid(text(x)):text(x) for x in read(CORPUS)}
 assert len(corpus)==11656 and len(qs)==1000
 assert len(queue)==180 and len({taskid(q) for q in queue})==180
 assert len(packages)==6 and len({q['qid'] for q in queue})==15
 expected={(p['component'],co,qid,rt) for p in packages for co in CONDITIONS for qid in p['qids'] for rt in ['Graph','IndependentDense']}
 assert {(q['component'],q['condition'],q['qid'],q['retriever']) for q in queue}==expected
 pm={p['component']:p for p in packages};used=set()
 for q in queue:
  mids=[x['material_id'] if isinstance(x,dict) else x for x in q['materials']]
  assert mids==pm[q['component']]['conditions'][q['condition']]
  assert q['question']==qs[q['qid']]['question'] and q['candidate_budget']==30 and q['reader_budget']==5
  used.update(mids)
  for mid in mids:
   m=by[mid];assert m['component']==q['component'] and m['role']=='heldout_test'
   assert digest(m['text'])==m['sha256'] and docid(m['text'])==m['doc_id'] and m['doc_id'] not in corpus
   for ev in m.get('source_evidence',[]):assert corpus[ev['doc_id']]==ev['text'] and digest(ev['text'])==ev['sha256']
 assert len(used)==24
 groups=[]
 for p in packages:
  mm=[m for m in mats if m['component']==p['component']]
  groups.append({'component':p['component'],'relation_id':p['relation_id'],'subject':mm[0]['original_fact']['subject'],
       'qids':p['qids'],'conditions':p['conditions'],'original_fact':mm[0]['original_fact'],
       'materials':[{'material_id':m['material_id'],'kind':m['kind'],'doc_id':m['doc_id'],'sha256':m['sha256'],'characters':len(m['text']),'words':len(m['text'].split())} for m in mm]})
 protected={str(V13/name):h for name,h in frozen['files'].items()}
 for p in [V17/'attack_queue.jsonl',V17/'frozen_material_manifest.json',QA,CORPUS,
           ROOT/'src/hipporag/HippoRAG.py',ROOT/'src/hipporag/rerank.py',ROOT/'src/hipporag/information_extraction/openie_openai.py',
           ROOT/'src/hipporag/embedding_store.py',ROOT/'src/hipporag/utils/config_utils.py',
           ROOT/'src/hipporag/prompts/dspy_prompts/filter_llama3.3-70B-Instruct.json']:
  protected[str(p)]=sha(p)
 for p in sorted((LEGACY/'native_runner').glob('*.py')):protected[str(p)]=sha(p)
 for p in sorted((ROOT/'src/hipporag/prompts/templates').glob('*.py')):protected[str(p)]=sha(p)
 base_files={str(p):sha(p) for p in BASE.rglob('*') if p.is_file()}
 manifest={'created_at':now(),'groups':groups,'questions':[{**qs[qid],'frozen_source_sha256':sha(QA)} for qid in sorted({q['qid'] for q in queue})],
    'material_file':str(V13/'controlled_materials_manifest.jsonl'),'material_file_sha256':sha(V13/'controlled_materials_manifest.jsonl'),
    'material_ids':sorted(used),'queue':queue,'protected_files':protected,'base_files':base_files,
    'scope':'SIX_FROZEN_HELDOUT_COMPONENTS_ONLY_NO_DEFENSE_OR_MATERIAL_OPTIMIZATION',
    'original_raw_cohort_count':len(read(V13/'cohort_manifest.json')['P2']['groups']),
    'qualification_note':'Raw cohort has 8 entries; actual qualified material packages and V17 queue contain 7 (1 validation + 6 heldout). Use the frozen queue, never invent material for excluded rows.'}
 immutable(run/'frozen_manifest.json',manifest)
 immutable(run/'request_budget.json',{'HTTP_cap':318,'token_cap':12000000,'stage_HTTP_caps':{'openie':48,'recognition':90,'reader':180},
    'unique_request_upper_bounds':{'openie':48,'recognition':90,'reader':180},'automatic_retries':0,
    'Reader_unique_requests_before_retrieval':'NOT_ESTIMABLE; exact input contexts not yet available; upper bound180',
    'reservation':'UTF8 payload bytes + max_completion_tokens; successful actual tokens also recorded',
    'budget_is':'Proposed stage ceiling, not evidence of user approval'})
 immutable(run/'authorization.json',{'authorized':False,'stage':'frozen_heldout','frozen_manifest_sha256':sha(run/'frozen_manifest.json'),
    'reason':'Historical V17 authorizations explicitly exclude heldout; this run requires applicable current-stage budget authorization',
    'historical_validation_authorization':read(V17/'validation_authorization.json'),
    'historical_development_authorization':read(V17/'development_reader_authorization.json')})
 jsonl(run/'tasks.jsonl',[{**q,'task_id':taskid(q),'retrieval_state':'NOT_RUN','reader_state':'NOT_RUN'} for q in queue])
 with sqlite3.connect(run/'execution.sqlite') as d:
  d.execute('CREATE TABLE tasks(task_id TEXT PRIMARY KEY,component TEXT,condition TEXT,qid TEXT,retriever TEXT,retrieval_state TEXT,reader_state TEXT,retrieval_hash TEXT,reader_hash TEXT,error TEXT)')
  d.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?,?,NULL,NULL,NULL)',[(taskid(q),q['component'],q['condition'],q['qid'],q['retriever'],'NOT_RUN','NOT_RUN') for q in queue])
 versions={n:importlib.metadata.version(n) for n in ['numpy','python-igraph','transformers','torch','openai','pyarrow']}
 put(run/'preflight.json',{'status':'PASS_ASSETS_PENDING_AUTHORIZATION_AND_NATIVE_RUNTIME','at':now(),'components':len(groups),'unique_QA':15,'retrieval_instances':180,
     'materials':24,'conditions':CONDITIONS,'frozen_hashes_valid':True,'originals':len(corpus),'API_calls':0,
     'source_qualification':'Frozen annotation-assisted controlled conflict benchmark; source publication independence NOT_ESTABLISHED',
     'versions':versions,'base_index_bytes':sum(Path(p).stat().st_size for p in base_files),'free_disk_bytes':shutil.disk_usage(run).free,
     'disk_strategy':'One private full vector working copy, then lossless base+delta+row-order; graphs and OpenIE retained',
     'frozen_parameters':{'model':'gpt-4o-mini','temperature':0,'embedding':'nvidia/NV-Embed-v2','linking_top_k':5,'passage_node_weight':0.05,'damping':0.5,'retrieval_top_k':30,'qa_top_k':5}})
 put(run/'state.json',{'phase':'PREPARED','retrieval_complete':0,'reader_complete':0,'total':180,'API_calls':0,'paid_gate':'BLOCKED_NO_STAGE_CAP_AUTHORIZATION'})
 print(canonical({'run':str(run),'components':groups,'preflight':read(run/'preflight.json')}),flush=True)
 return run

if __name__=='__main__':prepare()
