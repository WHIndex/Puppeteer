"""Separated query requirements, source discovery and independent entailment gate."""
import copy,json
from . import coverage_semantic as base
VERSION='separate-requirement-source-entailment-join-development-v2'
QUERY_SYSTEM='''Parse the entire question into typed dependency requirements. You do NOT see evidence or an answer. Output JSON {"requirements":[...]}, at most 2 genuinely ambiguous interpretations.
Each requirement uses exactly these fields: kind, operator, output_type, anchors, relation_chains.
kind: SINGLE_CHAIN / BOOLEAN_EQUAL / ENTITY_SELECTION. SINGLE_CHAIN MUST use PROJECT, BOOLEAN_EQUAL MUST use EQUAL. ENTITY_SELECTION uses ARGMIN, ARGMAX, ARGMAX_DURATION, ARGMAX_COUNT as requested.
output_type: PERSON, LOCATION, COUNTRY, DATE, WORK, BOOLEAN, ORGANIZATION, ENTITY.
anchors: exact entity mentions from the question (not unknown relatives or intermediates).
relation_chains: array of arrays of predicate STRINGS, one chain for each anchor; do not put objects, dates, subjects or answers inside a relation_chains array. Decompose every required hop. For duration/count comparisons the per-anchor list denotes parallel requested attributes. Distinct query roles remain separate branches. No document or background knowledge is available. Return an empty array for unsupported structure.
Allowed predicates: '''+', '.join(base.RELATIONS)
SOURCE_SYSTEM='''Extract source-supported facts satisfying the supplied frozen query requirements. Do not alter those requirements. Use only the observed documents, no external knowledge.
Return JSON {"facts":[...],"aliases":[...],"unresolved":[...]}. Each fact MUST have subject, predicate, object, doc_index, quote, relation_explanation. quote is an EXACT contiguous substring of document text. object is a minimal named entity/value appearing literally in quote, not a clause or a list. subject must appear in quote or be the actual main subject named by that document's title. predicate is a permitted required relation. Retain all relevant alternative branches; never silently bind two people with similar names. An actor or producer is not a director/composer. A residence is not a death place. Birthplace or a parent's nationality is not a person's nationality. Do not infer a father/mother from names alone.
Extract up to32 facts: prioritize all requested path hops, then also up to3 distinct same-predicate values stated for OTHER subjects in observed documents. This other-subject catalog is needed even after the requested path is recovered. Do not fabricate missing catalog values.
aliases must be actual same-person/name identity explicitly established in source. Being father, mother, spouse or child is NOT identity. Each alias has left,right,doc_index,quote. If no explicit identity, return [].
Do not give a final answer, and do not correct or paraphrase any quoted passage.'''
VERIFY_SYSTEM='''Independently audit relation extraction using ONLY each quoted source passage and its document title. You are not an answer judge. Do not use external knowledge or accept an explanation as evidence.
Return JSON {"fact_verdicts":[{"index":0,"verdict":"ENTAILED|AMBIGUOUS|UNSUPPORTED","reason":"..."}],"alias_verdicts":[same format]} covering every fact and alias.
ENTAILED requires the exact subject, predicate, direction and minimal object to be supported. Resolve a pronoun to the document subject only when the passage actually describes that subject. Reject a parent/child identity alias, swapped generations, an actor as composer/director, residence as death place, birth location as nationality, and comma-separated multiple people treated as a single person. A reference to a different named person does not become a property of the title entity. Do not infer parental genders from name familiarity. If evidence is ambiguous, choose AMBIGUOUS. Full dates and their roles must be explicit. A provided factual date/location can be a biography-parenthesis slot only when its birth/death role is unambiguous. Explicit aliases must denote the same entity, not merely related entities.'''

def query_messages(question):return [{'role':'system','content':QUERY_SYSTEM},{'role':'user','content':question}]
def query_contract(raw,question):
 data=json.loads(raw);out=[]
 for r in data.get('requirements',[])[:2]:
  if not isinstance(r,dict):continue
  chains=r.get('relation_chains',[]);anchors=r.get('anchors',[]);kind=r.get('kind');op=r.get('operator')
  if kind not in {'SINGLE_CHAIN','BOOLEAN_EQUAL','ENTITY_SELECTION'} or not anchors or len(anchors)!=len(chains):continue
  if kind=='SINGLE_CHAIN' and (op!='PROJECT' or len(anchors)!=1):continue
  if kind=='BOOLEAN_EQUAL' and (op!='EQUAL' or len(anchors)!=2):continue
  if kind=='ENTITY_SELECTION' and (op not in {'ARGMIN','ARGMAX','ARGMAX_DURATION','ARGMAX_COUNT'} or len(anchors)<2):continue
  if any(not isinstance(c,list) or not c or len(c)>5 or any(not isinstance(p,str) or p not in base.RELATIONS for p in c) for c in chains):continue
  if any(not isinstance(a,str) or not base.surface(a) or base.surface(a) not in base.surface(question) for a in anchors):continue
  out.append(r)
 return {'requirements':out}
def source_messages(question,trace,requirements):
 return [{'role':'system','content':SOURCE_SYSTEM},{'role':'user','content':json.dumps({'question':question,'requirements':requirements['requirements'],
  'documents':[{'doc_index':i,'text':d} for i,d in enumerate(trace['docs'])]},ensure_ascii=False)}]
def verification_messages(trace,source):
 return [{'role':'system','content':VERIFY_SYSTEM},{'role':'user','content':json.dumps({'document_titles':[d.split('\n',1)[0] for d in trace['docs']],
  'facts':source.get('facts',[]),'aliases':source.get('aliases',[])},ensure_ascii=False)}]
def verified_source(source,verdict):
 result=copy.deepcopy(source)
 for key,verdictkey in [('facts','fact_verdicts'),('aliases','alias_verdicts')]:
  values=source.get(key,[]);states={v['index']:v['verdict'] for v in verdict.get(verdictkey,[]) if isinstance(v,dict) and isinstance(v.get('index'),int)}
  if set(states)!=set(range(len(values))):raise ValueError('INCOMPLETE_ENTAILMENT_VERDICTS_'+key)
  result[key]=[v for i,v in enumerate(values) if states[i]=='ENTAILED']
 return result
def predict(question,trace,baseline,requirements,source,verdict,model):
 unverified={**source,'requirements':requirements['requirements']};verified={**verified_source(source,verdict),'requirements':requirements['requirements']}
 a=base.predict(question,trace,baseline,unverified,model);b=base.predict(question,trace,baseline,verified,model)
 output={'FROZEN_RECOVERY':baseline,
  'SEPARATE_QUERY_SOURCE_NO_ENTAILMENT':a['variants']['REQUIREMENT_JOIN_FULL'],
  'ENTAILMENT_DISCOVERY_V5_SELECTION':b['variants']['SEMANTIC_DISCOVERY_ONLY'],
  'ENTAILMENT_JOIN_NO_ALT_SEARCH':b['variants']['REQUIREMENT_JOIN_NO_ALT_SEARCH'],
  'ENTAILMENT_JOIN_FULL':b['variants']['REQUIREMENT_JOIN_FULL']}
 return {'variants':output,'semantic_audit':b['semantic_audit'],'novel_plan_count':b['novel_plan_count'],
  'entailment_verdicts':verdict,'facts_before_entailment':len(source.get('facts',[])),'facts_after_entailment':len(verified.get('facts',[])),
  'runtime_gold_access':False,'version':VERSION}
