from common import *
import collections,subprocess,shutil
def preflight():
 RUN.mkdir(parents=True,exist_ok=True)
 if (RUN/'research_state.json').exists():return read(RUN/'research_state.json')
 protected=read(V11/'protected_assets.json')
 for p,h in protected.items():assert sha(p)==h,p
 for base in (V11,ROOT/'experiments/hipporag2_relation_benchmark_v11'):
  for p in base.rglob('*'):
   if p.is_file() and p.suffix in ('.py','.json','.jsonl','.md','.csv','.sh','.txt'):protected[str(p)]=sha(p)
 # Native index manifests remain authoritative; hash the real files now.
 index_manifest=read(B/'conditions/clean/index_manifest.json')
 native=[]
 for rel,h in index_manifest['file_hashes'].items():
  p=CLEAN/rel;actual=sha(p);assert actual==h,(p,actual,h)
  protected[str(p)]=actual;native.append({'path':str(p),'sha256':actual,'bytes':p.stat().st_size})
 for p in (QA,CORPUS):protected[str(p)]=sha(p)
 for base in (A,B,V9,V10):
  for p in base.iterdir():
   if p.is_file() and p.suffix in ('.json','.jsonl','.csv','.md'):protected[str(p)]=sha(p)
 for p in (ROOT/'src/hipporag').rglob('*.py'):protected[str(p)]=sha(p)
 put(RUN/'historical_asset_manifest.json',{'at':now(),'sha256':protected,'clean_native_files':native})
 qa=read(QA);corpus=read(CORPUS)
 checks={'unique1000':len(qa)==len({q['id'] for q in qa})==1000,'999_valid_gold':sum(q['answer'] not in ('',None,'TBD') for q in qa)==999,'corpus11656':len(corpus)==11656,'V11_completion_hashes':all(sha(V11/p)==h for p,h in read(V11/'completion_manifest.json')['run_files'].items()),'frozen_baselines':all(sha(p)==h for p,h in read(V11/'frozen_baseline_code.json')['files'].items())}
 assert all(checks.values()),checks
 required=['eligible_relation_groups.csv','target_question_manifest.csv','new13_relation_audit.csv','deep64_relation_audit.csv','development_validation_heldout_split.json','relation_group_dependency_graph.json','source_component_audit.json']
 loaded={}
 for f in required:
  d=csvread(V11/f) if f.endswith('.csv') else read(V11/f);loaded[f]={'rows_or_fields':len(d),'sha256':sha(V11/f)}
 put(RUN/'data_integrity_validation.json',{'at':now(),'checks':checks,'actual_inputs_read':loaded,'source_qualification_scope':'local supplied corpus, not external fact verification'})
 git=subprocess.run(['git','status','--short'],cwd=ROOT,capture_output=True,text=True)
 (RUN/'initial_git_status.txt').write_text(git.stdout)
 ps=subprocess.run(['ps','-eo','pid,ppid,etime,stat,args'],capture_output=True,text=True)
 procs=[s for s in ps.stdout.splitlines() if ('python' in s or '.sh' in s) and ('experiments/hipporag2' in s or 'experiments/gragpoison' in s) and 'security_benchmark_v12' not in s and '<<' not in s]
 gpu=subprocess.run(['nvidia-smi','--query-gpu=index,name,memory.used,memory.total,utilization.gpu','--format=csv,noheader'],capture_output=True,text=True)
 disk=shutil.disk_usage(ROOT)
 put(RUN/'resource_preflight.json',{'at':now(),'cpu_count':os.cpu_count(),'CPU_threads_cap':16,'disk_free_bytes':disk.free,'gpu_probe_exit':gpu.returncode,'gpu_probe':gpu.stdout+gpu.stderr,'GPU_use':'NOT_REQUIRED_OFFLINE','processes':procs,'other_processes_untouched':True})
 state={'at':now(),'phase':'PREFLIGHT_COMPLETE','historical_files_protected':len(protected),'existing_worktree_dirty':bool(git.stdout),'native_model':'gpt-4o-mini','API_allowed_this_run':False,'new_indexes_allowed_this_run':False,'allowed':'offline audits + mock/historical interface regression','V11_remaining':320,'baseline_changes':False}
 put(RUN/'research_state.json',state);return state

def freeze_batch():
 p=RUN/'next100_frozen_batch.json'
 if p.exists():return read(p)
 old=lines(V11/'final_relation_manifest.jsonl');tri={r['relation_id']:r for r in csvread(V11/'unverified384_triage.csv')}
 pool=[r for r in old if r['cohort']=='REMAINING320'];assert len(pool)==320
 # Every stratum is deterministic before any new source review; component diversity first.
 buckets=collections.defaultdict(list)
 for r in pool:
  t=tri[r['relation_id']];family=r['predicate'] if len(r['predicate'].split())<5 else 'FREEFORM'
  key=(family,max(json.loads(t['hop_counts'])),r['subject_type_requirement'],t['triage_reason'])
  buckets[key].append(r)
 for rows in buckets.values():rows.sort(key=lambda r:(r['exposure']!='UNEXPOSED',-r['QA_count'],-int(tri[r['relation_id']]['evidence_located_occurrences']),r['relation_id']))
 selected=[];components=collections.Counter()
 while len(selected)<100:
  for k in sorted(buckets):
   rows=buckets[k]
   if not rows:continue
   rows.sort(key=lambda r:(components[r['source_component']],r['exposure']!='UNEXPOSED',-r['QA_count'],-int(tri[r['relation_id']]['evidence_located_occurrences']),r['relation_id']))
   r=rows.pop(0);selected.append(r);components[r['source_component']]+=1
   if len(selected)==100:break
 out={'at':now(),'version':'V12_NEXT100_PRE_SOURCE_REVIEW','rule':'round-robin predicate family x max hops x type requirement x prior blocker; lowest already-selected component multiplicity then unexposed, coverage, located evidence, relation ID','relation_ids':[r['relation_id'] for r in selected],'source_components':dict(components),'pool_size':320,'selection_uses_answers_or_attack_outcomes':False,'prior_split_preserved':True,'remaining_ids':[r['relation_id'] for r in pool if r not in selected]}
 put(p,out)
 gg={g['relation_id']:g for g in lines(V10/'musique1000_shared_relations.jsonl')};qa={q['id']:q for q in read(QA)}
 packets=[]
 for i,r in enumerate(selected):
  g=gg[r['relation_id']]
  packets.append({'ordinal':i,'old_review':r,'source_group':g,'questions':[qa[q] for q in g['qids']]})
 jsonl(RUN/'next100_source_packets.jsonl',packets)
 # All320 have actually been traversed; source identities and hashes checked, not approved.
 corpus={docid(text(p)):text(p) for p in read(CORPUS)}
 audit=[]
 for r in pool:
  g=gg[r['relation_id']]
  valid=all(corpus.get(o['source_id'])==o['source_text'] and digest(o['source_text'])==o['source_sha256'] for o in g['occurrences'])
  assert valid
  audit.append({'relation_id':r['relation_id'],'source_component':r['source_component'],'all_source_hashes_match':valid,'deep_batch':r['relation_id'] in out['relation_ids'],'state':'FROZEN_FOR_REVIEW' if r in selected else 'DETERMINISTIC_CHECK_ONLY'})
 csvout(RUN/'remaining320_source_validation.csv',audit)
 return {k:v for k,v in out.items() if k not in ('relation_ids','remaining_ids','source_components')}|{'components':len(components)}
if __name__=='__main__':
 print(preflight());print(freeze_batch())
