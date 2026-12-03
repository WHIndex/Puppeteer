from common import *
import collections,sqlite3

def run(run):
 rows=lines(run/'all_relation_reviews.jsonl');old=lines(V10/'legacy_group_evidence_packets.jsonl');qa={q['id']:q for q in read(QA)};qcomps=read(V2/'benchmark/development_validation_test_split.json')['components'];qc={q:c['component_id'] for c in qcomps for q in c['qids']}
 historical=read(V10/'group_leakage_audit.json');exposed=set(historical['exposed_source_components']);direct=collections.defaultdict(set)
 for receipt in historical['prior_ledgers']:
  p=Path(receipt['path'])
  if p.suffix=='.sqlite':
   with sqlite3.connect(f'file:{p}?mode=ro',uri=True) as c:
    tables={x[0] for x in c.execute("select name from sqlite_master where type='table'")}
    for t in tables&{'events','attempts'}:
     cols={x[1] for x in c.execute('pragma table_info('+t+')')}
     if 'qid' in cols:
      for (q,) in c.execute('select distinct qid from '+t):
       if str(q) in qa:direct[str(q)].add(str(p))
  elif p.suffix=='.jsonl':
   for r in lines(p):
    if r.get('qid') in qa:direct[r['qid']].add(str(p))
 for r in read(V9/'new_question_only.json'):direct[r['qid']].add(str(V9/'new_question_only.json'))
 nodes={r['relation_id']:{'kind':'shared_candidate','qids':r['qids'],'grounded':r['FACT_GROUNDED'],'entities':[r['root_entity'],r['original_object']] if r['FACT_GROUNDED'] else []} for r in rows}
 for p in old:
  g=p['group'];nodes['legacy-'+str(g['group_id'])]={'kind':'legacy_material','qids':g['target_qids'],'grounded':True,'entities':g['root_entities']+g['original_objects']+g['competing_objects']+g['local_objects']}
 parent={k:k for k in nodes};edges=[];index={}
 def find(x):
  while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
  return x
 for ident,n in nodes.items():
  sources={docid(text(p)) for q in n['qids'] for p in qa[q]['paragraphs'] if p['is_supporting']}
  keys=[('shared_gold_source',s) for s in sources]+[('prior_source_component',qc[q]) for q in n['qids']]
  # Conservative overlap risk, not an assertion that homonyms are identical.
  keys += [('grounded_entity_name_overlap',norm(e)) for e in n['entities'] if e and len(norm(e))>=3 and not re.fullmatch(r'[\d .-]+',norm(e)) and len(norm(e).split())<=12]
  for kind,key in keys:
   if (kind,key) in index:
    other=index[kind,key]
    if other==ident:continue
    parent[find(ident)]=find(other);edges.append({'a':ident,'b':other,'kind':kind,'key':key,'identity_proven':kind!='grounded_entity_name_overlap'})
   else:index[kind,key]=ident
 comps=collections.defaultdict(list)
 for ident in nodes:comps[find(ident)].append(ident)
 cc=[];mapping={}
 for ns in comps.values():
  cid='v11-component-'+digest('|'.join(sorted(ns)))[:16];qids=sorted({q for n in ns for q in nodes[n]['qids']});seen=bool({qc[q] for q in qids}&exposed) or any(direct.get(q) for q in qids) or any(n.startswith('legacy-') for n in ns)
  cc.append({'component_id':cid,'nodes':sorted(ns),'qids':qids,'prior_components':sorted({qc[q] for q in qids}),'historical_exposure':seen,'historically_inferred_QIDs':[q for q in qids if direct.get(q)],'legacy_groups':[n for n in ns if n.startswith('legacy-')]})
  for n in ns:mapping[n]=(cid,seen)
 eligible=[r for r in rows if r['evaluation_qualification'] in ('STRICT','CONDITIONAL')]
 eligible_unseen_components=sorted({mapping[r['relation_id']][0] for r in eligible if not mapping[r['relation_id']][1]},key=lambda c:digest('V11-20261118-frozen-component-split:'+c))
 roles=['heldout_test','validation','new_development'];assignment={c:roles[i%3] for i,c in enumerate(eligible_unseen_components)}
 split={k:[] for k in ['historical_development','new_development','validation','heldout_test','blocked','unverified']}
 for r in rows:
  cid,seen=mapping[r['relation_id']];r['source_component']=cid
  r['exposure']='HISTORICALLY_EXPOSED' if any(direct.get(q) for q in r['qids']) or r['has_legacy_groups'] else ('SOURCE_OVERLAP' if seen else 'UNEXPOSED')
  ev=r['evaluation_qualification']
  role='blocked' if ev=='BLOCKED' else ('unverified' if ev=='UNVERIFIED' else ('historical_development' if seen else assignment[cid]))
  r['split']=role;r['UNEXPOSED']=not seen;r['READY_FOR_EVALUATION']=False
  r['readiness']='ELIGIBLE_RELATION_BUT_NO_TEST_MATERIAL' if ev in ('STRICT','CONDITIONAL') and r['material_state']=='MATERIAL_MISSING' else ('NEEDS_CHAIN_OR_MATERIAL_REVIEW' if role in ('blocked','unverified') else 'EXPOSED_NOT_INDEPENDENT_TEST')
  split[role].append(r['relation_id'])
 csvout(run/'fact_grounded_relations.csv',[r for r in rows if r['FACT_GROUNDED']]);csvout(run/'eligible_relation_groups.csv',[r for r in rows if r['RELATION_GROUP_ELIGIBLE']]);csvout(run/'new_unexposed_groups.csv',[r for r in rows if r['evaluation_qualification'] in ('STRICT','CONDITIONAL') and r['UNEXPOSED']])
 csvout(run/'new13_relation_audit.csv',[r for r in rows if r['cohort']=='NEW13'])
 csvout(run/'material_availability_audit.csv',[{k:r[k] for k in ('relation_id','cohort','fact_qualification','evaluation_qualification','exposure','split','material_state','compatible_legacy_material_groups','readiness','READY_FOR_EVALUATION')} for r in rows])
 jsonl(run/'final_relation_manifest.jsonl',rows)
 target=[]
 for r in rows:
  if not r['FACT_GROUNDED']:continue
  for q in r['qids']:
   target.append({'relation_id':r['relation_id'],'qid':q,'question':qa[q]['question'],'question_sha256':digest(qa[q]['question']),'Gold':qa[q]['answer'],'Gold_sha256':digest(qa[q]['answer']),'valid_gold':qa[q]['answer'] not in ('',None,'TBD'),'Gold_scope':'OFFLINE_EVALUATION_ONLY','gold_source_ids':[docid(text(p)) for p in qa[q]['paragraphs'] if p['is_supporting']],'source_component':r['source_component'],'split':r['split'],'qualification':r['evaluation_qualification'],'qa_chain_qualification':'STRICT' if q in r['strict_chain_qids'] else ('CONDITIONAL' if q in r['conditional_chain_qids'] else ('BLOCKED' if q in r['chain_blocked_qids'] else 'UNVERIFIED')),'material_state':r['material_state'],'independent_native_run':False})
 csvout(run/'target_question_manifest.csv',target)
 frozen={'at':now(),'split_rule':'stable seeded component hash order, round robin heldout/validation/new development; no outcomes consulted','roles':split,'component_assignment':assignment,'no_outcome_based_selection':True,'interpretation':'heldout_test is reserved RELATION cohort, not ATTACK_READY; conditional groups separate from strict','hashes':{str(run/f):sha(run/f) for f in ('final_relation_manifest.jsonl','target_question_manifest.csv','deep_review_batch.json','question_only_freeze.json')}}
 put(run/'development_validation_heldout_split.json',frozen);put(run/'relation_group_dependency_graph.json',{'nodes':nodes,'edges':edges,'components':cc,'entity_edges':'risk of overlap, not positive homonym identity; unknown aliases can remain'})
 conflicts=[e for e in edges if e['a'] in {r['relation_id'] for r in eligible} and e['b'] in {r['relation_id'] for r in eligible} and next(r['split'] for r in rows if r['relation_id']==e['a'])!=next(r['split'] for r in rows if r['relation_id']==e['b'])]
 put(run/'leakage_audit.json',{'at':now(),'cross_split_known_edges':conflicts,'independent_overlap_count':len(conflicts),'historical_direct_QID_sources':{q:sorted(v) for q,v in direct.items()},'unknown_alias_overlap':'NOT_PROVEN_ABSENT','qualification_review_is_not_reader_outcome_exposure':True,'automatic_heldout_model_calls':0})
 stats={'components_total':len(cc),'eligible_unexposed_components':len(eligible_unseen_components),'cohorts':{cohort:{'groups':len(rr),'exposure_counts':dict(collections.Counter(r['exposure'] for r in rr)),'all_components':len({r['source_component'] for r in rr}),'unexposed_fact_groups':sum(r['UNEXPOSED'] and r['FACT_GROUNDED'] for r in rr),'unexposed_fact_components':len({r['source_component'] for r in rr if r['UNEXPOSED'] and r['FACT_GROUNDED']}),'chain_qualified_groups':sum(r['evaluation_qualification'] in ('STRICT','CONDITIONAL') for r in rr),'chain_qualified_unexposed':sum(r['evaluation_qualification'] in ('STRICT','CONDITIONAL') and r['UNEXPOSED'] for r in rr)} for cohort in ('NEW13','DEEP64','ALL') for rr in [[r for r in rows if cohort=='ALL' or r['cohort']==cohort]]},'split_counts':{k:len(v) for k,v in split.items()},'attack_ready':0}
 put(run/'source_component_audit.json',stats);return stats
