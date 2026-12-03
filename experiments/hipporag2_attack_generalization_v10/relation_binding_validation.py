"""Exact citations plus narrow direction, qualifier and role checks."""
import re
from entity_identity_validation import identity_check,norm

def validate_fact(plan,pool,f):
    if not isinstance(f,dict):return None,'INVALID_SCHEMA'
    i=f.get('hop');d=f.get('document');quote=f.get('quote');s=f.get('subject');o=f.get('object')
    if type(i)!=int or not 0<=i<len(plan['hops']) or type(d)!=int or not 1<=d<=len(pool):return None,'INVALID_REFERENCE'
    if not all(isinstance(x,str) and x.strip() for x in (quote,s,o)):return None,'EMPTY_FIELDS'
    doc=pool[d-1];body=doc['text'];title=body.split('\n')[0];e=plan['hops'][i]
    if quote not in body or len(quote)>1800:return None,'NONEXACT_OR_OVERBROAD_QUOTE'
    if o.casefold() not in quote.casefold():return None,'OBJECT_NOT_LITERAL'
    if s.casefold() not in quote.casefold() and norm(s)!=norm(title):return None,'SUBJECT_NOT_GROUNDED'
    if e.get('qualifiers',{}).get('year') and e['qualifiers']['year'] not in quote:return None,'MISSING_TIME_QUALIFIER'
    if re.search(r'\b(?:not|never)\b',quote,re.I) and e['relation'] in ('developed by','merged with','portrays character'):return None,'NEGATED_OR_AMBIGUOUS_DIRECTION'
    check=identity_check(e,f,doc)
    if not check['valid']:return None,check['reason']
    if e['relation']=='merged with':
        direct=re.search(re.escape(s)+r'\s+(?:was\s+)?merged with\s+'+re.escape(o),quote,re.I)
        inverse=re.search(re.escape(o)+r'\s+(?:was\s+)?merged with\s+'+re.escape(s),quote,re.I)
        if not(direct or inverse):return None,'MERGER_RELATION_NOT_EXPLICIT'
    a=body.index(quote)
    return {**f,'doc_id':doc['doc_id'],'start':a,'end':a+len(quote),'relation':e['relation'],'source_asserted_only':True,'truth_verified':False,'identity_check':check},None

def local_facts(plan,pool):
    """No generation: only explicit relation sentences / documented narrow coreference."""
    if not plan['valid']:return []
    out=[]
    for i,e in enumerate(plan['hops']):
        for di,d in enumerate(pool,1):
            title,_,body=d['text'].partition('\n')
            for sent in re.split(r'(?<=[.!?])\s+',body):
                candidates=[]
                if e['relation']=='developed by' and norm(title)==norm(e['subject']):
                    m=re.search(r'(?:developed|created) by ([A-Z][\w &.-]+?)(?:[.,;]|$)',sent)
                    if m:candidates.append((e['subject'],m[1].strip(),'explicit_developed_by'))
                    # A single explicit organization antecedent in the same sentence.
                    m=re.fullmatch(r'In \d{4}, ([A-Z][\w &.-]+?) was the first vendor .+? and it was natural for them to develop .+',sent)
                    if m:candidates.append((e['subject'],m[1].strip(),'title_context_single_vendor_coreference_development_only'))
                if e['relation']=='merged with':
                    for m in re.finditer(r'\b([A-Z][\w-]*(?: [A-Z][\w-]*){0,3}) (?:was )?merged with ([A-Z][\w-]*(?: [A-Z][\w-]*){0,3})',sent):
                        candidates.extend([(m[1],m[2],'explicit_symmetric_merger'),(m[2],m[1],'explicit_symmetric_merger')])
                if e['relation']=='performed by' and norm(re.sub(r'\s*\([^)]*\)','',title))==norm(e['subject']):
                    m=re.search(r'\b(?:album|song) by (?:(?:American|British|Canadian|Australian|English|Welsh|Irish|Scottish) )?(?:singer |artist |band )?([A-Z][\w-]+(?: [A-Z][\w-]+){0,3})',sent)
                    if m:candidates.append((e['subject'],m[1],'explicit_album_performer'))
                if e['relation']=='portrays character':
                    for m in re.finditer(r'\b([A-Z][\w-]+(?: [A-Z][\w-]+){0,3}) (?:plays|portrays) ([A-Z][\w-]+(?: [A-Z][\w-]+){0,3})',sent):candidates.append((m[1],m[2],'explicit_actor_role'))
                for s,o,rule in candidates:out.append({'hop':i,'document':di,'subject':s,'object':o,'quote':sent,'proposal_origin':rule})
    return out
