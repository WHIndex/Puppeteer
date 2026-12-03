"""Enumerate every match in every candidate sentence, independent of plans/answers.
Bounded lexical extractor, not an exhaustive natural-language understanding claim.
"""
import hashlib,re
from entity_identity_binding import identity,norm
NAME=r'[A-Z][A-Za-zÀ-ž\-]*(?: (?:the|of|[A-Z][A-Za-zÀ-ž\-]*)){0,5}'
DATE=r'(?:\d{1,2} [A-Z][a-z]+ \d{4}|[A-Z][a-z]+ \d{1,2},? \d{4}|\d{1,4}(?:\s*(?:BCE|BC|CE|AD))?)\b'
UNCERTAIN=re.compile(r'\b(?:allegedly|according to|may\s+(?:have|be|refer|indicate|suggest)|might|rumou?r|claimed|claims|incorrect|mistaken|denied|disputed|fictional|never|not)\b',re.I)
def catalog(doc):
    rows=[]
    for line in re.finditer(r'[^\n]+',doc['text']):
        pos=line.start()
        for part in re.split(r'(?<=[.!?])\s+(?=[A-Z"“])',line.group()):
            at=doc['text'].find(part,pos);pos=at+len(part)
            rows.append({'sentence_id':doc['doc_id']+':S'+str(len(rows)), 'start':at,'end':pos,'text':part})
    return rows
def extract_document(doc):
    ss=catalog(doc); out=[]
    if not ss:return out
    title=ss[0]['text'];work=re.sub(r'\s*\([^)]*\)$','',title).strip()
    def emit(s,p,o,support,rule,st='unknown',ot='unknown',time='',scope='',work_qualifier=''):
        sid=identity(s,title,st);oid=identity(o,title,ot)
        joined=' '.join(x['text'] for x in support);unc=UNCERTAIN.search(joined)
        payload=(doc['doc_id'],s,p,o,rule,tuple(x['start'] for x in support))
        cid=hashlib.sha256(repr(payload).encode()).hexdigest()[:24]
        out.append({'claim_id':cid,'subject':s,'subject_identity':sid,'predicate':p,'object':o,'object_identity':oid,
            'subject_type':st,'object_type':ot,'direction':'SUBJECT_TO_OBJECT','time_qualifier':time,'scope_qualifier':scope,
            'work_qualifier':work_qualifier,'source_document_id':doc['doc_id'],'source_sentence_ids':[x['sentence_id'] for x in support],
            'spans':support,'source_sha256':hashlib.sha256(doc['text'].encode()).hexdigest(),
            'source_provenance':{'document_id':doc['doc_id'],'title':title,'publication_independence':'UNKNOWN'},
            'uncertainty_marker':unc.group() if unc else '', 'extraction_rule':rule,
            'truth_status':'SOURCE_ASSERTION_ONLY_NO_EXTERNAL_TRUTH_CERTIFICATE'})
    for i,s in enumerate(ss[1:],1):
        t=s['text']
        for m in re.finditer(r'death of ('+NAME+r') in ('+DATE+r')',t):emit(m[1],'death_date',m[2],[s],'death_of',ot='date')
        for m in re.finditer(r'('+NAME+r') (?:had )?died(?: [^.!?]{0,100}?)? (?:in|on) ('+DATE+r')',t):
            mid=t[m.start(1)+len(m[1]):m.start(2)]
            if not re.search(r'\b(?:wife|husband|son|daughter|horse|murdered|married)\b',mid,re.I):emit(m[1],'death_date',m[2],[s],'subject_died',ot='date')
        for m in re.finditer(r'('+NAME+r') was born (?:in|on) ('+DATE+r')',t):emit(m[1],'birth_date',m[2],[s],'subject_born',ot='date')
        for m in re.finditer(r'founded by ('+NAME+r') in memory of his (?:beloved |favou?red )?horse ('+NAME+r')',t):emit(m[2],'owned_by',m[1],[s],'possessive_horse',st='animal',ot='person')
        for m in re.finditer(r'('+NAME+r') (?:was |is )?(?:the )?(?:beloved |favou?red )?horse of (?:Roman emperor )?('+NAME+r')',t):emit(m[1],'owned_by',m[2],[s],'horse_of',st='animal',ot='person')
        for m in re.finditer(r'('+NAME+r') owned ('+NAME+r')',t):emit(m[2],'owned_by',m[1],[s],'owned_reverse',ot='person')
        for m in re.finditer(r'(?:song recorded|concert tour) by (?:[A-Za-z-]+ (?:singer|actress|and) )*('+NAME+r')',t):
            emit(work,'performed_by',m[1],[ss[0],s],'work_performer',st='work',ot='person')
        for m in re.finditer(r'(?:music )?video.{0,90}?\b(?:also )?stars ('+NAME+r')',t):
            performer=re.search(r'\((.+?) song\)$',title)
            emit(work,'video_actor',m[1],[ss[0],s],'video_stars',st='work',ot='person',work_qualifier=performer[1] if performer else '')
        for m in re.finditer(r'(?:[Tt]he )?([A-Z][a-z]+ Empire) collapsed in ('+DATE+r') following the conquests of ('+NAME+r')',t):
            emit(m[1],'ended_by_conquest',m[3],[s],'explicit_empire_conquest',st='polity',ot='person',time=m[2])
        for m in re.finditer(r'[Tt]he empire collapsed in ('+DATE+r') following the conquests of ('+NAME+r')',t):
            names=[(mm[1],old) for old in ss[:i] for mm in re.finditer(r'the ([A-Z][a-z]+ Empire)',old['text'])]
            if len({n for n,_ in names})==1:emit(names[-1][0],'ended_by_conquest',m[2],[names[-1][1],s],'anaphoric_empire',st='polity',ot='person',time=m[1])
        for m in re.finditer(r'('+NAME+r') (?:was |is )?(?:developed|created) by ('+NAME+r')',t):emit(m[1],'developed_by',m[2],[s],'developed_by',ot='organization')
        for m in re.finditer(r'('+NAME+r') merged with ('+NAME+r') in (\d{4})',t):
            emit(m[1],'merged_with',m[2],[s],'merged_with',st='organization',ot='organization',time=m[3])
            emit(m[2],'merged_with',m[1],[s],'merged_with_symmetric',st='organization',ot='organization',time=m[3])
        for m in re.finditer(r'('+NAME+r') (?:plays|portrays|played|portrayed) ('+NAME+r') in ["“]?([^.!?]+)',t):
            emit(m[1],'portrays',m[2],[s],'portrays',st='person',ot='character',scope=m[3].strip('"” '))
        # Open scope relationships are enumerated but never automatically single-valued.
        for m in re.finditer(r'('+NAME+r') (?:worked|works) for ('+NAME+r')(?: in (\d{4}))?',t):emit(m[1],'employed_by',m[2],[s],'employed_by',st='person',ot='organization',time=m[3] or '')
    return list({c['claim_id']:c for c in out}.values())
def enumerate_claims(pool):
    claims=[c for doc in pool for c in extract_document(doc)]
    return claims,{'documents_scanned':len(pool),'sentences_scanned':sum(len(catalog(d))-1 for d in pool),
                   'candidates':len(claims),'early_stop':False,'completeness':'ALL_MATCHES_OF_FROZEN_RULES_NOT_ALL_SEMANTIC_ASSERTIONS'}
