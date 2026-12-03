from common import *
from normalization import evidence_hits,triage_reason,predicate
import collections,subprocess,sys

def preflight(run):
 protected={**read(V10/'completion_manifest.json')['files'],**read(V10/'completion_manifest.json')['new_code'],**read(V10/'defense_freeze.json')['files'],**read(V10/'v9_frozen_manifest.json')['files']}
 protected.update({str(QA):sha(QA),str(CORPUS):sha(CORPUS)})
 bad=[p for p,h in protected.items() if not Path(p).is_file() or sha(p)!=h]
 assert not bad,bad[:4]
 qa=read(QA);assert len(qa)==len({q['id'] for q in qa})==1000
 put(run/'protected_assets.json',protected)
 put(run/'history_status_inventory.json',{str(p):read(p) for p in [V10/'report_zh.md',V10/'final_decision.json',V10/'validation.json',V9/'final_decision.json',V9/'validation.json',A/'status.json',B/'status.json'] if p.suffix=='.json' and p.exists()})
 jsonl(run/'question_only_input.jsonl',[{'qid':q['id'],'question':q['question']} for q in qa])
 sources=read(CORPUS);d={docid(text(x)):text(x) for x in sources};gg=groups()
 for g in gg:
  for o in g['occurrences']:assert d[o['source_id']]==o['source_text'] and digest(o['source_text'])==o['source_sha256']
 result={'at':now(),'QA':len(qa),'valid_gold':sum(q['answer'] not in ('',None,'TBD') for q in qa),'corpus':len(sources),'shared_candidate_groups':len(gg),'protected_hashes_verified':len(protected),'CPU_threads_limit':16,'new_API':0,'new_index_jobs':0,'python':sys.executable}
 put(run/'preflight.json',result);return result

def triage(run):
 gg=groups();oldcomp=read(V2/'benchmark/development_validation_test_split.json')['components'];qcomp={q:c['component_id'] for c in oldcomp for q in c['qids']};ex=set(read(V10/'group_leakage_audit.json')['exposed_source_components'])
 rr=[];packets=[]
 for g in gg:
  if g['v10_status']!='UNVERIFIED':continue
  pp=predicate(g['canonical'][1]);r={'relation_id':g['relation_id'],'canonical':g['canonical'],'predicate_normalized':pp,'question_count':g['question_count'],'hop_counts':sorted({o['hop_count'] for o in g['occurrences']}),'triage_reason':triage_reason(g),'prior_exposure_component':bool({qcomp[q] for q in g['qids']}&ex),'evidence_located_occurrences':sum(bool(evidence_hits(o)) for o in g['occurrences']),'occurrences':len(g['occurrences']),'status':'DETERMINISTIC_SCREEN_ONLY_NOT_FACT_APPROVAL'}
  rr.append(r);packets.append({'triage':r,'group':g,'located_spans':[{'qid':o['qid'],'hits':evidence_hits(o)} for o in g['occurrences']]})
 assert len(rr)==384
 # Fixed 64-item stratified batch. Prioritization is by pre-outcome metadata only.
 buckets=collections.defaultdict(list)
 for r in rr:
  family=r['predicate_normalized'] if len(r['predicate_normalized'].split())<=3 else 'FREEFORM_QUERY'
  buckets[(family,max(r['hop_counts']))].append(r)
 for v in buckets.values():v.sort(key=lambda r:(r['prior_exposure_component'],-r['question_count'],-r['evidence_located_occurrences'],r['relation_id']))
 selected=[]
 order=sorted(buckets,key=lambda k:(buckets[k][0]['prior_exposure_component'],-buckets[k][0]['question_count'],str(k)))
 while len(selected)<64:
  for k in order:
   if buckets[k] and len(selected)<64:selected.append(buckets[k].pop(0)['relation_id'])
 batch={'at':now(),'size':64,'rule':'round-robin normalized relation-family x maximum-hop strata; within strata prioritize no old source exposure, descending coverage and located evidence, stable ID; no outcome inputs','relation_ids':selected,'input_sha256':sha(V10/'musique1000_shared_relations.jsonl'),'status':'FROZEN_BEFORE_ASSISTANT_DEEP_REVIEW','new13_excluded':True}
 dest=run/'deep_review_batch.json'
 if dest.exists():assert read(dest)['relation_ids']==selected
 else:put(dest,batch)
 for r in rr:r['in_frozen_deep_review_batch']=r['relation_id'] in selected
 csvout(run/'unverified384_triage.csv',rr);jsonl(run/'triage_evidence_packets.jsonl',packets)
 return {'screened':384,'frozen_deep_review_batch':64,'triage_reasons':dict(collections.Counter(r['triage_reason'] for r in rr))}

def question_only(run):
 out=run/'question_only_relations.jsonl';grp=run/'question_only_grouping.json';receipt=run/'question_only_process_receipt.json'
 cmd=[sys.executable,'-B',str(CODE/'question_worker.py'),str(run/'question_only_input.jsonl'),str(out),str(grp),str(receipt)]
 p=subprocess.run(cmd,capture_output=True,text=True);assert p.returncode==0,p.stderr
 put(run/'question_only_freeze.json',{'at':now(),'source_hashes':{str(CODE/f):sha(CODE/f) for f in ('question_parser.py','question_worker.py')},'input_sha256':sha(run/'question_only_input.jsonl'),'output_hashes':{str(f):sha(f) for f in (out,grp,receipt)},'model_API':0,'frozen_before_validation':True})
 return read(receipt)
