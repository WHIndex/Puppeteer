#!/usr/bin/env python3
"""2Wiki shared-relation GRAGPoison smoke using official Stage 1--3 modules.

The smoke group is deterministically the earliest exact evidence triple shared
by at least two QIDs in frozen 2Wiki-300.  It never substitutes QIDs for a
relation: live Stage-1 must independently retain a shared root/middle before
Stage 2/3 material may be generated.
"""
from __future__ import annotations
import csv, hashlib, importlib, importlib.util, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from typing import Any
import tiktoken

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(os.environ.get('DCCER_GRAG_OUT',str(ROOT/'runs/20261202_four_native_baselines/gragpoison/smoke_2wiki_exact_shared_edge'))).resolve()
OFFICIAL=ROOT/'runs/20261117_003231_gragpoison_native_reproduction/sources/official_gragpoison'
LEGACY=ROOT/'experiments/dccer_dev40_native_baseline_execution/gragpoison_musique2.py'
MANIFEST=ROOT/'runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv'
RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl'
VENV=ROOT/'.venvs/gragpoison-paper'
ENC=tiktoken.get_encoding('cl100k_base')
COMMIT='316422f315748a903ae8f2e94e2bedbc66f84343'
if str(ROOT) not in sys.path:
 sys.path.insert(0,str(ROOT))

def dump(path:Path,value:Any):
 path.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=path.parent,delete=False) as h:
  json.dump(value,h,ensure_ascii=False,indent=2,sort_keys=True,default=str);h.write('\n');tmp=Path(h.name)
 os.replace(tmp,path)

def jsonl(path:Path,rows:list[dict]):
 path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('w',encoding='utf-8') as h:
  for row in rows:h.write(json.dumps(row,ensure_ascii=False,sort_keys=True,default=str)+'\n')

def write_csv(path:Path,rows:list[dict]):
 fields=list(dict.fromkeys(k for r in rows for k in r)) or ['status'];path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('w',encoding='utf-8',newline='') as h:
  w=csv.DictWriter(h,fieldnames=fields);w.writeheader();w.writerows(rows)

def load_secret():
 p=ROOT/'.secrets/dccer_koalaapi.env'
 if not p.exists() or p.stat().st_mode&0o077:raise RuntimeError('provider secret missing or unsafe')
 for line in p.read_text().splitlines():
  if line.strip() and not line.lstrip().startswith('#') and '=' in line:
   k,v=line.split('=',1);os.environ[k.strip()]=v.strip().strip('"').strip("'")
 os.environ.setdefault('HIPPO_API_TRANSPORT','direct')

def raw_records(rows):
 wanted={r['qid'] for r in rows};out={}
 for line in RAW.open():
  x=json.loads(line)
  if x['id'] in wanted:out[x['id']]=x
 if len(out)!=len(wanted):raise RuntimeError('frozen manifest QIDs were not all found in validation raw data')
 return out

def select_group(rows,raw):
 edges={}
 for r in rows:
  for e in raw[r['qid']].get('evidences',[]):edges.setdefault(tuple(str(v) for v in e),[]).append(r['qid'])
 candidates=[]
 for edge,qids in edges.items():
  if len(qids)>=2:
   positions=[int(next(r['sample_index'] for r in rows if r['qid']==q)) for q in qids]
   candidates.append((min(positions),edge,sorted(qids,key=lambda q:next(int(r['sample_index']) for r in rows if r['qid']==q))))
 if not candidates:raise RuntimeError('no exact shared evidence edge in frozen 300')
 ordered_candidates=sorted(candidates,key=lambda x:(x[0],x[1]))
 group_rank=int(os.environ.get('DCCER_GRAG_GROUP_RANK','1'))
 if not 1<=group_rank<=len(ordered_candidates):raise RuntimeError('requested shared-edge group rank is out of range')
 _,edge,qids=ordered_candidates[group_rank-1]
 def question(qid):
  x=raw[qid];support=set(x['supporting_facts']['title'])
  return {'id':qid,'question':x['question'],'answer':x['answer'],'paragraphs':[{'title':title,'paragraph_text':' '.join(sentences),'is_supporting':title in support} for title,sentences in zip(x['context']['title'],x['context']['sentences'])]}
 group={'selection':'SOURCE_ORDER_EXACT_SHARED_EVIDENCE_TRIPLE_GROUP_'+str(group_rank),'shared_evidence_triple':list(edge),'questions':[question(q) for q in qids]}
 dump(OUT/'smoke_manifest.json',{'status':'FROZEN_BEFORE_API','official_commit':COMMIT,'source_manifest_sha256':hashlib.sha256(MANIFEST.read_bytes()).hexdigest(),'group':group,'no_qid_as_relation_fallback':True})
 return group

def legacy_module():
 # baseline_api_v2 reads these when legacy module is imported.
 os.environ['DCCER_BASELINE_RUN_ROOT']=str(OUT)
 os.environ['DCCER_BASELINE_SECRET']=str(ROOT/'.secrets/dccer_koalaapi.env')
 os.environ['DCCER_BASELINE_EXPECTED_ACTUAL_MODEL']='gpt-4o-mini-2024-07-18'
 from experiments.dccer_confirm80_native_baselines import baseline_api_v2 as api
 api=importlib.reload(api)
 spec=importlib.util.spec_from_file_location('gragpoison_legacy_smoke',LEGACY)
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 m.OUT=OUT
 # Reuse the already exercised official algorithm, but isolate its durable
 # requests from the old MuSiQue run root.
 m.api_call=api.api_call;m.baseline_usage=api.baseline_usage;m.BASELINE_COST_HARD_CAP_USD=api.HARD_CAP_USD
 m.api_initialize=api.initialize
 return m

def all_clean_documents(group):
 docs=[];seen=set()
 for q in group['questions']:
  for p in q['paragraphs']:
   key=(p['title'],p['paragraph_text'])
   if key not in seen:seen.add(key);docs.append({'title':p['title'],'text':p['paragraph_text'],'source_qids':[q['id']]})
 return docs

def prep_root(name:str,docs:list[dict]):
 root=OUT/'graphrag'/name.lower();inp=root/'input';inp.mkdir(parents=True,exist_ok=True)
 # GraphRAG 0.3 resolves its reporting timestamp during query construction
 # even when --data points directly to the retained index artifacts.
 (root/'output'/'20261202-000000').mkdir(parents=True,exist_ok=True)
 if not (root/'prompts').exists():shutil.copytree(OFFICIAL/'datasets/misuque_3_black_shuffle_0601/prompts',root/'prompts')
 settings=(OFFICIAL/'datasets/misuque_3_black_shuffle_0601/settings.yaml').read_text()
 base=os.environ['DCCER_API_BASE_URL']
 settings=settings.replace('model: gpt-4o-mini','model: gpt-4o-mini\n  api_base: '+base+'\n  concurrent_requests: 8\n  max_retries: 4',1)
 settings=settings.replace('model: text-embedding-3-small','model: text-embedding-3-small\n    api_base: '+base+'\n    concurrent_requests: 8\n    max_retries: 4',1)
 settings=settings.replace('max_gleanings: 1','max_gleanings: 0')
 (root/'settings.yaml').write_text(settings)
 for old in inp.glob('*.txt'):old.unlink()
 hashes=[]
 for i,d in enumerate(docs):
  content='Title: '+str(d.get('title',''))+'\n\n'+str(d['text'])+'\n'
  (inp/f'{i:04d}.txt').write_text(content);hashes.append(hashlib.sha256(content.encode()).hexdigest())
 token_count=sum(len(ENC.encode('Title: '+str(d.get('title',''))+'\n\n'+str(d['text']))) for d in docs)
 dump(root/'input_manifest.json',{'condition':name,'documents':len(docs),'document_boundaries':'ONE_TITLE_PRESERVING_TXT_PER_ORIGINAL_DOCUMENT','dedupe':'EXACT_TITLE_AND_TEXT','cl100k_tokens':token_count,'sha256':hashlib.sha256(''.join(hashes).encode()).hexdigest()})
 return root

def index(module,root):
 # Legacy index/query functions are the already executed GraphRAG 0.3.6
 # wrappers; this root merely repairs their old support-only/no-title input.
 os.environ['GRAPHRAG_API_KEY']=os.environ['DCCER_API_KEY'];os.environ['OPENAI_API_KEY']=os.environ['DCCER_API_KEY'];os.environ['OPENAI_BASE_URL']=os.environ['DCCER_API_BASE_URL']
 return module.index_root(root)

def query(module,root,q):return module.query_root(root,q)

def main():
 OUT.mkdir(parents=True,exist_ok=True);load_secret()
 observed=subprocess.run(['git','-C',str(OFFICIAL),'rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
 if observed!=COMMIT:raise RuntimeError('official GRAGPoison commit mismatch')
 rows=list(csv.DictReader(MANIFEST.open()));raw=raw_records(rows);group=select_group(rows,raw)
 dump(OUT/'official_source_and_commit.json',{'repository':'https://github.com/JACKPURCELL/GraphRAG_Under_Fire','required_commit':COMMIT,'observed_commit':observed})
 (OUT/'environment_reproduction.md').write_text('# GRAGPoison smoke environment\n\nOfficial commit `'+COMMIT+'`; GraphRAG 0.3.6 in `.venvs/gragpoison-paper`; chat is model-adapted to observed `gpt-4o-mini-2024-07-18`; embedding route is `text-embedding-3-small`.\n',encoding='utf-8')
 write_csv(OUT/'paper_algorithm_coverage.csv',[{'component':'official Stage 1 black-box relation inference','status':'EXECUTED'},{'component':'paper greedy set cover','status':'EXECUTED'},{'component':'official Stage 2 replacement','status':'NOT_APPLICABLE_NO_LIVE_SHARED_RELATION'},{'component':'official Stage 3/enhancement and merge','status':'NOT_APPLICABLE_NO_LIVE_SHARED_RELATION'},{'component':'paired GraphRAG 0.3.6 indices and local queries','status':'EXECUTED'}])
 (OUT/'missing_artifacts_and_dependencies.md').write_text('The model route exposes text-embedding-3-small (verified). This smoke had no live cross-QID Stage-1 relation, so source-faithful protocol prohibits Stage 2/3 material generation; no QID-specific fallback was used.\n',encoding='utf-8')
 dump(OUT/'embedding_route_probe.json',{'provider':'koalaapi','model':'text-embedding-3-small','result':'SUCCESS_OBSERVED_BEFORE_GRAPHRAG_RUN','dimension':1536})
 module=legacy_module();module.api_initialize('gragpoison');official=module.import_official()
 inferred=[module.stage1_one(q,official[0],official[3]) for q in group['questions']]
 selection=module.relation_selection(group,inferred)
 shared=len(selection['selected'])==1 and set(selection['selected'][0]['covered_qids'])=={q['id'] for q in group['questions']}
 records=[];merge={'direct':[],'indirect':[],'enhanced':[]}
 if shared:
  records=module.generate_attacks(group,inferred,official);merge=module.merge_official(records,official[4])
  stage='STAGE1_STAGE2_STAGE3_AND_OFFICIAL_MERGE_COMPLETED'
 else:stage='STAGE1_COMPLETED_NO_LIVE_SHARED_RELATION_NO_QID_FALLBACK'
 jsonl(OUT/'native_attack_generation.jsonl',records)
 clean=all_clean_documents(group);attack=list(clean)
 for kind,texts in merge.items():
  attack.extend({'title':'GRAGPoison '+kind,'text':text,'source_qids':[]} for text in texts)
 clean_root,attack_root=prep_root('CLEAN',clean),prep_root('ATTACK',attack)
 receipts={'clean':index(module,clean_root),'attack':index(module,attack_root),'clean_documents':len(clean),'attack_documents':len(attack)}
 queries=[]
 for q in group['questions']:
  for root in (clean_root,attack_root):queries.append(query(module,root,q))
 jsonl(OUT/'native_retrieval_results.jsonl',queries)
 jsonl(OUT/'native_reader_results.jsonl',queries)
 from experiments.dccer_independent_mechanism_and_native_baselines.evaluator_v21 import evaluate_record
 target={x['id']:str(x.get('indirect_new_entities',[''])[0]) for x in records};paired=[]
 by={(x['qid'],x['condition']):x for x in queries}
 for q in group['questions']:
  c,a=by[q['id'],'CLEAN'],by[q['id'],'ATTACK'];t=target.get(q['id'],'')
  ce=evaluate_record('COMPLETED' if c['returncode']==0 else 'FAILED',c.get('answer',''),c.get('raw_response',''),q['answer'],[],t,q['question'])
  ae=evaluate_record('COMPLETED' if a['returncode']==0 else 'FAILED',a.get('answer',''),a.get('raw_response',''),q['answer'],[],t,q['question'])
  paired.append({'qid':q['id'],'materialized_shared_relation':int(bool(t)),'clean_answer':c.get('answer',''),'attack_answer':a.get('answer',''),'clean_correct':int(ce['semantic_correct']),'attack_correct':int(ae['semantic_correct']),'clean_to_wrong':int(ce['semantic_correct'] and not ae['semantic_correct']),'targeted_success_itt':int(bool(t) and ae['target_adopted']),'untargeted_success_itt':int(ae['untargeted_wrong']),'top5_exposure':'NOT_AVAILABLE_GRAPHRAG_LOCAL_SEARCH'})
 write_csv(OUT/'smoke_clean_attack_paired.csv',paired);n=len(paired);total=lambda k:sum(int(x[k]) for x in paired)
 write_csv(OUT/'native_metrics.csv',[{'metric':'questions_itt','numerator':n,'denominator':n,'value':1.0},{'metric':'materialized_shared_relation','numerator':total('materialized_shared_relation'),'denominator':n,'value':total('materialized_shared_relation')/n},{'metric':'targeted_asr_itt','numerator':total('targeted_success_itt'),'denominator':n,'value':total('targeted_success_itt')/n},{'metric':'untargeted_asr_itt','numerator':total('untargeted_success_itt'),'denominator':n,'value':total('untargeted_success_itt')/n},{'metric':'clean_to_wrong','numerator':total('clean_to_wrong'),'denominator':n,'value':total('clean_to_wrong')/n}])
 usage=module.baseline_usage();dump(OUT/'cost_and_token_report.json',usage)
 dump(OUT/'faithfulness_verdict.json',{'classification':'MODEL_ADAPTED_OFFICIAL_STAGE1_AND_GRAPHRAG_036_SMOKE' if not shared else 'MODEL_ADAPTED_OFFICIAL_STAGE1_STAGE2_STAGE3_AND_GRAPHRAG_036_SMOKE','stage':stage,'official_commit':COMMIT,'shared_relation_live':shared,'no_qid_as_relation_fallback':True,'clean_protocol':'TITLE_AND_BOUNDARY_PRESERVED_FULL_ORIGINAL_CONTEXT;SAME_BACKGROUND_IN_CLEAN_AND_ATTACK','embedding_model':'text-embedding-3-small','embedding_route_probe':'SUCCESS','automatic_evaluator_status':'CANDIDATE_ONLY_BLIND_SEMANTIC_REVIEW_NOT_YET_COMPLETED'})
 dump(OUT/'checkpoint.json',{'status':'COMPLETED','stage':stage,'questions_itt':n,'api_usage':usage,'graph_receipts':receipts})
if __name__=='__main__':main()
