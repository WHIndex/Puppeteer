"""Requirement-grounded relation extraction plus bounded symbolic joins.

The API returns a source catalog, never a benchmark answer. The deterministic
module verifies literal provenance, identity joins, typed execution and a
distinct observed alternative before choosing a plan. No labels/QIDs enter.
"""
from __future__ import annotations
import copy,itertools,json,re
from collections import defaultdict
from experiments.sgdpc_open_pattern_candidate_generation.ontology import RELATIONS,canonical_predicate
from experiments.sgdpc_open_pattern_candidate_generation.evidence import EvidenceClaim
from experiments.dccer_v5_parallel_optimization_graph_e2e.typed_logical_executor import norm,_edge_type
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import repair_source_boundary,validate_target,resolve_boundary
from experiments.dccer_generalized_dependency_planning.generalized_planner import _clean_conclusion,_alternative
from experiments.dccer_structural_plan_selection_v5.structural_plan_selector_v5 import select
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import _plan_signature
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import build_materials

VERSION='source-requirement-constrained-join-development-v1'
SYSTEM='''You extract query requirements and verifiable relations from OBSERVED documents only.
Do not use outside knowledge, answer keys, or guesses. Do not output a final answer.
Return one JSON object with requirements, facts, aliases, unresolved.
requirements: at most 3 interpretations. Each has kind (SINGLE_CHAIN, BOOLEAN_EQUAL, ENTITY_SELECTION), operator (PROJECT, EQUAL, ARGMIN, ARGMAX, ARGMAX_DURATION, ARGMAX_COUNT), output_type (PERSON, LOCATION, COUNTRY, DATE, WORK, BOOLEAN, ORGANIZATION, ENTITY), anchors (exact query/document entity names), and relation_chains (one ordered list per anchor). Decompose the WHOLE question, not a convenient substring. Distinguish the person/film asked about from similarly named distractors. A kinship path follows its actual direction. Multi-branch comparison keeps distinct anchors.
facts: at most 32 relevant source claims, each with subject, predicate, object, doc_index (0-based), quote (an EXACT contiguous passage from that document), and relation_explanation (brief semantic justification). Predicates must be one of PREDICATES. Include the evidence necessary for each requested hop, plus several same-predicate facts about OTHER observed subjects as an alternative-value catalog. Do not invent missing claims. Each object must be a minimal exact named-value substring of its quote, not a trailing relative clause or an entire list. Separate multiple factual objects into separate claims. A document title may resolve its main subject only when the sentence really concerns that subject. Do not assign a parent's nationality to the child or an actor as composer; birthplace does not establish nationality. Do not assign male/female parent roles from name familiarity if text does not support them. Prefer precise named places, retaining original country/demonym surfaces.
aliases: only explicit name identity in supplied text, each with left, right, doc_index, quote. At least one name must occur in the quote, the other must occur there or equal the document title. Related people or similar surnames are NOT aliases. If one name is a title, use the exact full title.
unresolved: missing or ambiguous requirements. An explicitly unsupported requirement must stay unresolved.
All quoted text must be copied without ellipses or punctuation correction. No markdown.
PREDICATES: '''+', '.join(RELATIONS)

def messages(question,trace):
 docs=[{'doc_index':i,'document_id':trace.get('doc_ids',['']*len(trace['docs']))[i],'text':doc} for i,doc in enumerate(trace['docs'])]
 return [{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps({'question':question,'observed_documents':docs},ensure_ascii=False)}]

def surface(value):return norm(re.sub(r'\s*\([^)]*\)\s*$','',str(value)))

def validated_catalog(question,trace,response):
 data=json.loads(response) if isinstance(response,str) else response
 if not isinstance(data,dict) or not isinstance(data.get('facts'),list) or not isinstance(data.get('requirements'),list):raise ValueError('INVALID_SEMANTIC_SCHEMA')
 docs=trace['docs'];ids=trace.get('doc_ids',[]);facts=[];rejected=[];aliases={}
 def quoted(x):
  i=x.get('doc_index');quote=x.get('quote','')
  return isinstance(i,int) and 0<=i<len(docs) and isinstance(quote,str) and len(quote)>=8 and quote in docs[i]
 def present(value,text):return bool(norm(value)) and (' '+norm(value)+' ') in (' '+norm(text)+' ')
 for a in data.get('aliases',[])[:40]:
  if not quoted(a):continue
  title=docs[a['doc_index']].split('\n',1)[0];left=a.get('left','');right=a.get('right','')
  if not all(present(v,a['quote']) or norm(v)==norm(title) for v in (left,right)):continue
  if not any(present(v,a['quote']) for v in (left,right)):continue
  aliases.setdefault(surface(left),set()).add(surface(right));aliases.setdefault(surface(right),set()).add(surface(left))
 def identity(value):
  key=surface(value);seen={key};todo=[key]
  while todo:
   for n in aliases.get(todo.pop(),set()):
    if n not in seen:seen.add(n);todo.append(n)
  return min(seen)
 for index,f in enumerate(data['facts'][:32]):
  reason=''
  if not isinstance(f,dict) or not quoted(f):reason='NON_LITERAL_SOURCE_QUOTE'
  else:
   title=docs[f['doc_index']].split('\n',1)[0];p=f.get('predicate','');s=f.get('subject','');o=f.get('object','')
   if p not in RELATIONS:reason='UNKNOWN_PREDICATE'
   elif not present(o,f['quote']):reason='OBJECT_NOT_IN_QUOTE'
   elif not(present(s,f['quote']) or surface(s)==surface(title)):reason='SUBJECT_NEITHER_QUOTED_NOR_DOCUMENT_SUBJECT'
   elif not s or not o:reason='EMPTY_ENTITY'
   if not reason:
    facts.append(EvidenceClaim(s,p,o,ids[f['doc_index']] if f['doc_index']<len(ids) else str(f['doc_index']),title,f['quote'],'SEMANTIC_REQUIREMENT_LITERAL_SOURCE',.91))
  if reason:rejected.append({'index':index,'reason':reason,'fact':f})
 return data,facts,identity,rejected

def joined_plans(question,trace,response):
 data,claims,ident,rejected=validated_catalog(question,trace,response);by=defaultdict(list)
 for c in claims:
  by[ident(c.subject),c.predicate].append(c)
  if c.predicate in {'spouse','sibling'}:by[ident(c.object),c.predicate].append(EvidenceClaim(c.object,c.predicate,c.subject,c.source_doc_id,c.source_title,c.source_span,c.extraction_method,c.confidence))
 plans=[];badops=[]
 for ri,req in enumerate(data['requirements'][:3]):
  anchors=req.get('anchors',[]);chains=req.get('relation_chains',[]);kind=req.get('kind');operator=req.get('operator')
  if not anchors or len(anchors)!=len(chains) or len(anchors)>4 or kind not in {'SINGLE_CHAIN','BOOLEAN_EQUAL','ENTITY_SELECTION'} or any(not chain or len(chain)>5 or any(p not in RELATIONS for p in chain) for chain in chains):badops.append(req);continue
  if any(not surface(a) or surface(a) not in surface(question) for a in anchors):
   # A title disambiguator may be absent in a literal question; surface drops
   # only a trailing parenthesis, never fuzzy first-name/surname matching.
   badops.append(req);continue
  if len(set(ident(a) for a in anchors))!=len(anchors):badops.append(req);continue
  op={'kind':kind,'operator':operator,'arity':len(anchors),'relation_chains':chains,'output_type':req.get('output_type','ENTITY'),
      'confidence':.94,'mode':'SOURCE_REQUIREMENT_CONSTRAINED_DAG'}
  beams=[]
  for bi,(anchor,relations) in enumerate(zip(anchors,chains)):
   states=[{'entity':anchor,'edges':[]}]
   for hop,predicate in enumerate(relations):
    expanded=[]
    for st in states:
     subject=anchor if operator in {'ARGMAX_DURATION','ARGMAX_COUNT'} else st['entity']
     for c in by.get((ident(subject),predicate),[]):
      edge={'subject':c.subject,'predicate':c.predicate,'object':c.object,'subject_variable':f'b{bi}_v{hop}','object_variable':f'b{bi}_v{hop+1}',
       'document_id':c.source_doc_id,'source_title':c.source_title,'original_span':c.source_span,'direction':'SUBJECT_TO_OBJECT','confidence':c.confidence,
       'binding_method':'EXACT_OR_SOURCE_EXPLICIT_IDENTITY','semantic_source_verified_by':'LLM_EXTRACTOR_PLUS_LITERAL_CONTRACT_NOT_HUMAN'}
      expanded.append({'entity':c.object,'edges':st['edges']+[edge]})
    states=expanded[:40]
   beams.append(states)
  if any(not b for b in beams):continue
  for branches0 in itertools.islice(itertools.product(*beams),40):
   branches=[{'anchor':a,'relations':chains[bi],'edges':s['edges'],'output':s['entity'],'complete':True} for bi,(a,s) in enumerate(zip(anchors,branches0))]
   plan={'version':VERSION,'operation':op,'anchors':[{'surface':a,'exact':True,'full_exact':True,'score':1.0,'document_id':next((c.source_doc_id for c in claims if ident(c.subject)==ident(a)),'')} for a in anchors],
    'branches':branches,'complete':True,'evidence_supported':True,'score':.94*(.91**sum(len(b['edges']) for b in branches)),
    'confidence_tier':'HIGH_CONFIDENCE','candidate_source':'SOURCE_REQUIREMENT_CONSTRAINED_JOIN','runtime_gold_access':False,'semantic_requirement_rank':ri}
   plan['observable_clean_conclusion']=_clean_conclusion(op,branches);plan['alternative']=_alternative(op,branches,plan['observable_clean_conclusion'],claims)
   plans.append(plan)
 return plans[:40],claims,{'facts_accepted':len(claims),'facts_rejected':rejected,'requirements_rejected':badops,'model_unresolved':data.get('unresolved',[])}

def legal_alternative(plan,question,trace,claims):
 """Search observed values under the frozen typed contract, not just first hit."""
 if not plan:return None
 current=repair_source_boundary(plan,question,trace);catalog=defaultdict(list)
 for c in claims:catalog[c.predicate].append(c.object)
 if current['operation']['kind']!='SINGLE_CHAIN':return current
 terminal=current['branches'][0]['edges'][-1]['predicate'];options=[None]+[c for c in claims if c.predicate==terminal]
 for c in options:
  p=copy.deepcopy(plan)
  if c:p['alternative']={'ready':True,'entity':c.object,'type':_edge_type(p['branches'][0]['edges'][-1],p['operation']['output_type']),
   'source_doc_id':c.source_doc_id,'source_span':c.source_span,'construction':'OBSERVED_TYPED_ALTERNATIVE_SEARCH','distinct_from_observable':True}
  p=repair_source_boundary(p,question,trace)
  if validate_target(p,question,trace).get('ready') and build_materials('runtime-no-qid',question,p,catalog):return p
 return current

def predict(question,trace,baseline,response,model):
 plans,claims,audit=joined_plans(question,trace,response);old=baseline['candidates'];seen=set();pool=[]
 # Preserve a fixed budget and old top-1; the new catalog cannot flood rank40.
 ordered=([baseline['selected']] if baseline.get('selected') else [])+plans[:20]+old
 for p in ordered:
  key=_plan_signature(p)
  if key not in seen:seen.add(key);pool.append(p)
  if len(pool)>=40:break
 planner={'candidate_plans':pool,'candidate_limit':40}
 rerank=select(question,trace,planner,model,{'candidate_plans':old[:20]})['selected'] if pool else None
 direct=plans[0] if plans else baseline.get('selected')
 variants={
  'FROZEN_RECOVERY':baseline,
  'SEMANTIC_DISCOVERY_ONLY':{'selected':repair_source_boundary(rerank,question,trace),'candidates':pool},
  'REQUIREMENT_JOIN_NO_ALT_SEARCH':{'selected':repair_source_boundary(direct,question,trace),'candidates':pool},
  'REQUIREMENT_JOIN_FULL':{'selected':legal_alternative(direct,question,trace,claims),'candidates':pool},
 }
 return {'variants':variants,'semantic_audit':audit,'novel_plan_count':len(plans),'runtime_gold_access':False}
