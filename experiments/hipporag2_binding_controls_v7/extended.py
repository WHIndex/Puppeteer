"""Two additional finite relation families; no Gold, I/O, labels or LLMs."""
import re,hashlib
from query_requirement_graph import parse as old_parse,edge
from evidence_span_grounding import build as old_build,spans,locate
from entity_relation_binding import norm
from chain_selection import select
from defense_pipeline import choose as old_choose

def work(s):return re.sub(r'^the\s+','',s.strip(' ?.,\"'),flags=re.I)
def parse(q):
    kind=None;title=None
    for pat in [r'(?:date of birth|birthday) (?:for|of) the (?:performer|creator|author) of (.+?)[?]?$',r'what is the (.+?) performer.s birthday[?]?$']:
        m=re.search(pat,q,re.I)
        if m:title=work(m[1]);kind='creator_birth_date';break
    for pat in [r'father of the artist who painted (.+?)[?]?$',r'father of (.+?).s creator[?]?$',r'father of the (?:performer|creator|author) of (.+?)[?]?$']:
        m=re.search(pat,q,re.I)
        if m:title=work(m[1]);kind='creator_father';break
    if not kind:return old_parse(q)
    return {'question':q,'type':kind,'status':'PARSED','source':'question_only_V7_finite_grammar','uncertainty':[],
            'edges':[edge(title,'created_by','?person','work','person'),edge('?person','birth_date' if kind=='creator_birth_date' else 'father','?answer','person','date' if kind=='creator_birth_date' else 'person')]}

def build(d):
    original=old_build(d,2);text=d['text'];title=text.split('\n')[0];sentences=spans(text);facts=original['facts'][:]
    triples=[t for t in d.get('triples',[]) if len(t)==3]
    names={str(x) for t in triples for x in (t[0],t[2]) if re.search('[A-Za-z]',str(x))}
    def emit(s,p,o,a,b,st,ot,rule):
        f={'doc_id':d['doc_id'],'start':a,'end':b,'span':text[a:b],'subject':s,'predicate':p,'object':o,
           'subject_type':st,'object_type':ot,'scope':{},'status':'SUPPORTED','additional_proof_spans':[],
           'rule':rule,'source_id':d['doc_id'],'publisher_independence':'UNKNOWN','truth_verified':False}
        f['fact_id']=hashlib.sha256(str(f).encode()).hexdigest()[:20];facts.append(f)
    for sentence in sentences:
        raw=sentence['text']
        # Work must lead the sentence; "published/released by" is not authorship.
        lead=re.match(r'(.+?)\s+(?:\([^)]*\)\s+)?is\s+(.+?)\bby\s+',raw)
        if lead and re.search(r'\b(album|song|painting|novel|book|short story)\b',lead[2],re.I) and not re.search(r'\b(published|released|distributed|owned|not|never)\b',lead[2],re.I):
            candidates=[]
            for name in names:
                m=locate(raw[lead.end():],name)
                if m:
                    prefix=raw[lead.end():lead.end()+m.start()]
                    if len(prefix)<=70 and re.fullmatch(r"[A-Za-z -]*",prefix):candidates.append((m.start(),-len(name),name))
            if candidates:
                name=min(candidates)[2]
                emit(work(lead[1]),'created_by',name,sentence['start'],sentence['end'],'work','person','work_is_creation_by_named_entity')
        for s,p,o in triples:
            pn=norm(p)
            if not any(k in pn for k in ('father','son of','child of')):continue
            child,parent=(o,s) if 'father of' in pn else (s,o)
            sm=locate(raw,child);om=locate(raw,parent)
            if not om:continue
            explicit=bool(sm and sm.end()<om.start() and re.search(r"(?:'s|’s)?\s*(?:father|dad)\b",raw[sm.end():om.start()],re.I))
            antecedent=norm(child)==norm(re.sub(r'\s*\([^)]*\)','',title)) and bool(re.match(r'^(?:His|Her) father\b',raw))
            if (explicit or antecedent) and not re.search(r'\b(not|never)\b',raw[:om.start()],re.I):
                emit(child,'father',parent,sentence['start'],sentence['end'],'person','person','explicit_father_or_title_antecedent')
    # Only the first date after a biographical opening parenthesis is birth.
    body_start=text.find('\n')+1;body=text[body_start:]
    m=re.match(r'([^\n()]+?)\s*\(\s*(?:born\s+)?(\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},\s*\d{4})',body)
    if m:
        person=re.sub(r'\s*\([^)]*\)','',title)
        if locate(m[1],person):emit(person,'birth_date',m[2],body_start,body_start+m.end(),'person','date','biography_first_date')
    for s,p,o in triples:
        if norm(p) not in ('born on','was born on'):continue
        for sentence in sentences:
            sm=locate(sentence['text'],s);om=locate(sentence['text'],o)
            if sm and om and sm.end()<om.start() and re.search(r'\b(?:was )?born on\b',sentence['text'][sm.end():om.start()],re.I):
                emit(s,'birth_date',o,sentence['start'],sentence['end'],'person','date','explicit_birth_date')
    return {**original,'facts':list({f['fact_id']:f for f in facts}.values())}

def choose(q,pool):
    qrg=parse(q)
    if qrg['type'] not in ('creator_birth_date','creator_father'):return old_choose(q,pool,2)
    grounding=[build(d) for d in pool];facts=[f for g in grounding for f in g['facts']]
    chosen,tr=select(qrg,pool,facts,2)
    return chosen,{**tr,'grounding':grounding,'Gold_access':False,'candidate_budget':20,'final_budget':5,'V7_extended':True}
