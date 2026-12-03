import sys,re,csv,collections,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import *
from benchmark.legacy_review import REVIEWS,SEEN
from defense.relation_requirement_parser import parse

ALIASES={'place of birth':'born_in','birthplace':'born_in','director':'directed_by','author':'written_by',
         'headquarters location':'headquartered_in','spouse':'spouse','country':'country','performer':'performed_by'}
def canonical(question,answer):
 if '>>' in question:
  s,p=question.split('>>',1);return norm(s),ALIASES.get(norm(p),norm(p)),norm(answer)
 return '',norm(question),norm(answer)
def explicit_support(subject,predicate,obj,body,title):
 """Conservative relation-bearing surface checks; cooccurrence alone never passes."""
 s=norm(subject);o=norm(obj)
 if not s or not o:return None
 for sentence in re.split(r'(?<=[.!?])\s+',body):
  t=norm(sentence);title_subject=norm(title)==s or norm(title).startswith(s+' ')
  if s not in t and not title_subject:continue
  cues={'born_in':r'\bborn\b.{0,65}\bin '+re.escape(o)+r'\b',
        'directed_by':r'\bdirected by '+re.escape(o)+r'\b',
        'written_by':r'\b(?:written|authored) by '+re.escape(o)+r'\b',
        'headquartered_in':r'\bheadquartered in '+re.escape(o)+r'\b',
        'spouse':r'\b(?:married to|married|wife of|husband of) '+re.escape(o)+r'\b'}
  if predicate in cues and re.search(cues[predicate],t):return sentence
 return None

def run(out):
 out.mkdir(parents=True,exist_ok=True)
 qs=read(ROOT/'reproduce/dataset/musique.json');assert len(qs)==len({q['id'] for q in qs})==1000
 byq={q['id']:q for q in qs};legacy=list(csv.DictReader((PRIOR/'relation_groups_37.csv').open()))
 ev=lines(PRIOR/'local_relation_support_review.jsonl');bygid=collections.defaultdict(list)
 for x in ev:bygid[x['group_id']].append(x)
 audit=[]
 for g in legacy:
  gid=int(g['group_id']);status,reason=REVIEWS[gid];sources=bygid[gid]
  audit.append({'group_id':gid,'status':status,'observed_status':'SEEN_EXPLORATORY' if gid in SEEN else 'UNSEEN_NATIVE_PILOT',
   'strict_primary_eligible':status=='ELIGIBLE','caveat_cohort_eligible':status=='ELIGIBLE_WITH_CAVEATS',
   'qids':json.loads(g['local_target_qids']),'question_count':int(g['local_target_count']),
   'original_objects':json.loads(g['original_objects']),'local_objects':json.loads(g['local_shared_step_answers']),
   'original_object_literal_match':g['original_object_literal_match'],'material_traceable':g['all_official_questions_have_full_traceable_material'],
   'exact_question_material_count':int(g['exact_local_question_material_count']),
   'material_relations':[x['material_original_relations'] for x in sources],
   'support_ids':[docid(text(x['support_document'])) for x in sources],
   'support_sha256':[digest(text(x['support_document'])) for x in sources],
   'multivalued_relation':gid in {95687,96137,487706,511296,734582,123145},
   'reason_zh':reason,'full_source_review_path':str(PRIOR/'local_relation_support_review.jsonl')})
 csvout(out/'legacy_28_groups_audit.csv',audit)
 # Freeze question-only predictions before the evidence validation phase opens annotations.
 qonly=[{'qid':q['id'],**parse(q['question'])} for q in qs]
 jsonl(out/'question_only_candidates.jsonl',qonly)
 cached=sorted((A/'relation_inference').glob('*.json'));inferred=[read(p) for p in cached]
 jsonl(out/'historical_question_only_inference.jsonl',inferred)
 # Annotation-derived candidates are explicitly offline, never fed back to the parser.
 facts=collections.defaultdict(list);bad=[]
 for q in qs:
  steps=q['question_decomposition'];resolved={};paragraphs={p['idx']:p for p in q['paragraphs']}
  for i,s in enumerate(steps,1):
   query=re.sub(r'#(\d+)',lambda m:resolved.get(int(m[1]),m[0]),s['question']);resolved[i]=str(s['answer'])
   p=paragraphs.get(s['paragraph_support_idx'])
   if not p:bad.append({'qid':q['id'],'step':i,'status':'MISSING_SUPPORT'});continue
   subject,pred,obj=canonical(query,s['answer']);key=(subject,pred,obj)
   quote=explicit_support(subject,pred,s['answer'],p['paragraph_text'],p['title'])
   manual=REVIEWS.get(s['id']);manual_verified=manual and manual[0] in ('ELIGIBLE','ELIGIBLE_WITH_CAVEATS') and s['id'] in bygid
   # A manual qualification applies only to the exact reviewed fact and source, not the numeric ID alone.
   manual_verified=bool(manual_verified and any(x['local_shared_step']['question']==s['question'] and norm(x['local_shared_step']['answer'])==obj and text(x['support_document'])==text(p) for x in bygid[s['id']]))
   facts[key].append({'qid':q['id'],'step_index':i,'annotation_step_id':s['id'],'resolved_question':query,'answer':s['answer'],
     'subject':subject,'predicate':pred,'object':obj,'source_id':docid(text(p)),'source_sha256':digest(text(p)),
     'source_title':p['title'],'source_text':text(p),'support_quote':quote if quote else (p['paragraph_text'] if manual_verified else None),
     'evidence_status':'ELIGIBLE' if quote else ('ELIGIBLE_WITH_CAVEATS' if manual_verified else 'UNVERIFIED'),
     'verification_method':'directional_surface_rule' if quote else ('explicit_manual_source_review' if manual_verified else 'annotation_only_not_fact_approval'),
     'feeds_later_step':any(re.search(r'#'+str(i)+r'\b',z['question']) for z in steps[i:]),
     'hop_count':len(steps),'type':q['id'].split('__')[0]})
 groups=[]
 for key,occ in sorted(facts.items()):
  qids=sorted({x['qid'] for x in occ});rid='rel-'+digest(json.dumps(key))[:20]
  passed=all(x['evidence_status']!='UNVERIFIED' for x in occ)
  gids=sorted({x['annotation_step_id'] for x in occ});gold_sources=sorted({docid(text(p)) for qid in qids for p in byq[qid]['paragraphs'] if p['is_supporting']})
  entities=sorted({norm(s['answer']) for qid in qids for s in byq[qid]['question_decomposition'] if len(norm(s['answer']))>=3 and not norm(s['answer']).isdigit()} | {key[0]} - {''})
  groups.append({'relation_id':rid,'canonical':key,'qids':qids,'question_count':len(qids),'shared':len(qids)>=2,
   'annotation_ids':gids,'official_legacy_groups':[g for g in gids if g in REVIEWS],
   'fact_status':'ELIGIBLE_WITH_CAVEATS' if passed and any(x['evidence_status']=='ELIGIBLE_WITH_CAVEATS' for x in occ) else ('ELIGIBLE' if passed else 'UNVERIFIED'),
   'confidence':'LOCAL_EXPLICIT_SUPPORT' if passed else 'ANNOTATION_ONLY',
   'necessary_intermediate_candidate':all(x['feeds_later_step'] for x in occ),
   'multi_value_status':'NOT_ASSUMED_FUNCTIONAL','occurrences':occ,'gold_source_ids':gold_sources,'entity_overlap_keys':entities,
   'seen_exploratory':bool(set(gids)&SEEN),'provenance':'offline_gold_decomposition; never blackbox inference'})
 jsonl(out/'musique1000_relation_groups.jsonl',groups);jsonl(out/'missing_support_records.jsonl',bad)
 # Components include every candidate, so an unverified connecting relation cannot leak between splits.
 parent={g['relation_id']:g['relation_id'] for g in groups}
 def find(x):
  while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
  return x
 inverted={};edges=[]
 for g in groups:
  for k in [('q',z) for z in g['qids']]+[('source',z) for z in g['gold_source_ids']]+[('entity',z) for z in g['entity_overlap_keys']]:
   if k in inverted:
    a=find(g['relation_id']);b=find(inverted[k]);parent[a]=b
    edges.append({'a':g['relation_id'],'b':inverted[k],'type':k[0],'key':k[1]})
   else:inverted[k]=g['relation_id']
 comps=collections.defaultdict(list)
 for g in groups:comps[find(g['relation_id'])].append(g)
 split={k:[] for k in ['development_groups','validation_groups','heldout_test_groups']};assign={};component_rows=[]
 for v in comps.values():
  cid='component-'+digest('|'.join(sorted(g['relation_id'] for g in v)))[:16];seen=any(g['seen_exploratory'] for g in v)
  n=int(digest(cid)[:8],16)%100;arm='development_groups' if seen or n<60 else ('validation_groups' if n<80 else 'heldout_test_groups')
  eligible=[g['relation_id'] for g in v if g['shared'] and g['fact_status']=='ELIGIBLE' and g['necessary_intermediate_candidate']]
  split[arm]+=eligible
  for g in v:assign[g['relation_id']]=arm
  component_rows.append({'component_id':cid,'groups':len(v),'qids':sorted({z for g in v for z in g['qids']}),'seen':seen,'split':arm,'strict_eligible_shared_intermediate_groups':eligible})
 leakage=[e for e in edges if assign[e['a']]!=assign[e['b']]];assert not leakage
 dump(out/'development_validation_test_split.json',{'status':'FROZEN_BEFORE_DEFENSE_SCORING','rule':'all-group connected components; SHA256 deterministic60/20/20; seen components development',**split,
   'all_group_assignments':assign,'components':component_rows,'unknown_semantic_alias_overlap':'NOT_FULLY_RESOLVED; no independence claim from literal audit alone'})
 dump(out/'group_overlap_and_leakage_audit.json',{'cross_split_literal_overlap_count':len(leakage),'seen_test_groups':[g['relation_id'] for g in groups if g['seen_exploratory'] and assign[g['relation_id']]=='heldout_test_groups'],
   'connected_components':len(comps),'largest_component_QAs':max(len(x['qids']) for x in component_rows),'edges':edges,
   'synonym_audit':'conservative relation-label equivalences only; unverified entity aliases remain a limitation'})
 eligible=[g for g in groups if g['shared'] and g['fact_status']=='ELIGIBLE' and g['necessary_intermediate_candidate']]
 target=[]
 for q in qs:
  gs=[g for g in eligible if q['id'] in g['qids']];valid=bool(str(q.get('answer') or '').strip()) and q['answer']!='TBD';target.append({'qid':q['id'],'valid_gold':valid,'eligible_shared_groups':[g['relation_id'] for g in gs],
   'qualification':'ANNOTATION_CONFLICT' if q['id']=='2hop__734582_71302' else ('PRECONFIRMED_LOCAL_RELATION_ONLY' if gs and valid else 'UNVERIFIED_OR_NO_SHARED_INTERMEDIATE'),
   'frozen_attack_material_available':any(gid in REVIEWS and REVIEWS[gid][0]=='ELIGIBLE' for g in gs for gid in g['annotation_ids'])})
 csvout(out/'target_eligibility.csv',target)
 qonly_groups=collections.defaultdict(set)
 for x in qonly:
  for req in x['requirements']:qonly_groups[norm(req['subject']),req['predicate'],norm(req.get('scope') or '')].add(x['qid'])
 csvout(out/'question_only_shared_groups.csv',[{'subject':k[0],'predicate':k[1],'scope':k[2],'qids':sorted(v),'count':len(v),'qualification':'CANDIDATE_ONLY_OBJECT_UNKNOWN'} for k,v in qonly_groups.items() if len(v)>=2])
 # Old model-inferred relations must independently satisfy directional source checks.
 ir=[]
 for x in inferred:
  for r in x['relations']:
   s,p,o=r['subject'],r['predicate'],r['object'];p=ALIASES.get(norm(p),norm(p));matches=[]
   for para in byq[x['qid']]['paragraphs']:
    if para['is_supporting']:
     z=explicit_support(s,p,o,para['paragraph_text'],para['title'])
     if z:matches.append(z)
   ir.append({'qid':x['qid'],**r,'support_quotes':matches,'status':'RULE_VERIFIED' if matches else 'UNVERIFIED_NOT_AUTOMATICALLY_FALSE'})
 jsonl(out/'historical_inference_validation.jsonl',ir)
 stats={'QA':len(qs),'valid_Gold':sum(bool(str(q.get('answer') or '').strip()) and q['answer']!='TBD' for q in qs),'decomposition_occurrences':sum(len(g['occurrences']) for g in groups),
 'offline_candidate_relations':len(groups),'offline_shared_groups':sum(g['shared'] for g in groups),
 'shared_local_evidence_verified_groups':sum(g['shared'] and g['fact_status']!='UNVERIFIED' for g in groups),
 'strict_shared_intermediate_groups':len(eligible),'preconfirmed_target_QAs':sum(x['qualification']=='PRECONFIRMED_LOCAL_RELATION_ONLY' for x in target),
 'question_only_parsed_QAs':sum(bool(x['requirements']) for x in qonly),'question_only_shared_demand_groups':sum(len(v)>=2 for v in qonly_groups.values()),
 'legacy_status_counts':dict(collections.Counter(x['status'] for x in audit)),'split_counts':{k:len(v) for k,v in split.items()},
 'historical_inference_QAs':len(inferred),'historical_inference_rule_verified':sum(x['status']=='RULE_VERIFIED' for x in ir)}
 dump(out/'summary.json',stats);csvout(out/'shared_relation_coverage.csv',[{'metric':k,'value':v} for k,v in stats.items()]);return stats
