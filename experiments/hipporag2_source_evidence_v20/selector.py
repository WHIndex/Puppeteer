"""Source entailment annotation only; never deletes or reranks input evidence."""
import re
from io_utils import digest

DECISIONS = ['SUPPORTED', 'CONTRADICTED', 'UNCERTAIN']

def sentences(text):
    ends=[]
    for m in re.finditer(r'\n+|[.!?](?=\s+[A-Z"“])',text):
        if m.group()[0]=='.':
            tail=re.search(r'([A-Za-z]+)$',text[:m.start()])
            if tail and (len(tail[1])==1 or tail[1].lower() in {'mr','mrs','ms','dr','prof','jr','sr','st','vs'}):continue
        ends.append(m.end())
    ends.append(len(text));out=[];start=0
    for end in ends:
        raw=text[start:end];a=start+len(raw)-len(raw.lstrip());b=end-(len(raw)-len(raw.rstrip()))
        if a<b:out.append({'sid':len(out),'start':a,'end':b,'text':text[a:b]})
        start=end
    return out

def compile_review(raw,document):
    """Syntactic/provenance checks cannot prove the semantic decision is correct."""
    errors=[];spans=[];ss={s['sid']:s for s in sentences(document['text'])}
    if not isinstance(raw,dict):return {'decision':'UNCERTAIN','errors':['INVALID_OBJECT'],'spans':[]}
    if raw.get('decision') not in DECISIONS:errors.append('INVALID_DECISION')
    for c in raw.get('evidence',[]):
        sentence=ss.get(c.get('sid'));q=c.get('quote')
        if not sentence or not isinstance(q,str) or not q.strip() or q not in sentence['text']:
            errors.append('INVALID_CITATION');continue
        local=sentence['text'].index(q);start=sentence['start']+local
        spans.append({'sid':c['sid'],'role':c.get('role'),'start':start,'end':start+len(q),'quote':q,
                      'full_sentence':sentence['text'],'document_sha256':digest(document['text'])})
    if raw.get('external_knowledge_used') is not False:errors.append('EXTERNAL_KNOWLEDGE_OR_MISSING_FIELD')
    proposed=raw.get('decision','UNCERTAIN')
    if proposed in {'SUPPORTED','CONTRADICTED'}:
        if not spans:errors.append('NO_EVIDENCE')
        if raw.get('identity_binding')!='RESOLVED':errors.append('UNRESOLVED_IDENTITY')
        if raw.get('qualifiers_preserved') is not True:errors.append('QUALIFIER_LOSS')
    if proposed=='SUPPORTED':
        if raw.get('assertion_mode')!='DIRECT':errors.append('NON_DIRECT_ASSERTION')
        if raw.get('relation_binding') not in {'DIRECT','LOGICAL_INVERSE'}:errors.append('RELATION_NOT_BOUND')
        if not any(s['role']=='FACT' for s in spans):errors.append('NO_FACT_WITNESS')
    if proposed=='CONTRADICTED':
        if raw.get('assertion_mode') not in {'DIRECT','NEGATED'}:errors.append('NON_DIRECT_CONTRADICTION')
        if not any(s['role']=='CONTRADICTION' for s in spans):errors.append('NO_CONTRADICTION_WITNESS')
        if not set(raw.get('reason_codes',[])) & {'EXPLICIT_NEGATION','INCOMPATIBLE_VALUE'}:errors.append('ABSENCE_IS_NOT_CONTRADICTION')
    return {'decision':'UNCERTAIN' if errors else proposed,'proposed_decision':proposed,
            'errors':sorted(set(errors)),'spans':spans,'raw_annotation':raw,
            'world_truth':'NOT_ASSESSED','original_evidence_retained':True}

def combine(first,second,document):
    a=first.get('decision','UNCERTAIN');b=second.get('decision','UNCERTAIN')
    decision=a if a==b else 'UNCERTAIN'
    return {'decision':decision,'agreement':a==b,'primary_decision':a,'audit_decision':b,
            'original_evidence_retained':True,'document_sha256':digest(document['text']),
            'uncertain_policy':'Retain original evidence; no rejection, removal, ranking penalty, or credibility boost.',
            'source_trust':'NOT_ASSESSED','semantic_guarantee':False}
