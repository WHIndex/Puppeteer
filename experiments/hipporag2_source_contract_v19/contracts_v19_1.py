"""Bounded source-witness compiler. Acceptance certifies a supported textual pattern,
not world truth. No model verdict, answer labels, or query IDs enter this module.
"""
import re,unicodedata,hashlib
from dataclasses import dataclass
def norm(s):
    s=''.join(c for c in unicodedata.normalize('NFKD',s).casefold() if not unicodedata.combining(c))
    return ' '.join(re.findall(r'\w+',s))
TYPES=['PERSON','ANIMAL','ORGANIZATION','PLACE','WORK','ROLE','DATE','QUANTITY','EVENT','OTHER']
PREDICATES=['DIED_ON','BORN_ON','PUBLISHED_ON','OWNED','CHILD_OF','PARENT_OF','SIBLING_OF','SPOUSE_OF','SAME_AS','LOCATED_IN','ADJACENT_TO','HEADQUARTERED_IN','WROTE','PERFORMED','STARRED_IN','PLAYED_ROLE','DIRECTED','ACCESS_TO','EDUCATED_AT','NOMINATED_FOR','MAXIMUM_LOAD','REPLACED','ENDED','CONVERTED_TO']
CUES={
 'DIED_ON':r'died|death of|passed away', 'BORN_ON':r'born|birth of', 'PUBLISHED_ON':r'published|released',
 'OWNED':r'owned|owns|owner of', 'CHILD_OF':r'(?:son|daughter|child) of', 'PARENT_OF':r'(?:father|mother|parent) of',
 'SIBLING_OF':r'(?:brother|sister|sibling) of', 'SPOUSE_OF':r'(?:wife|husband|spouse) of|married',
 'SAME_AS':r'also known as|also called|otherwise known as|alternatively spelled|also spelled|formerly known as',
 'LOCATED_IN':r'located in|situated in|lies in', 'ADJACENT_TO':r'adjacent to|next to',
 'HEADQUARTERED_IN':r'headquartered (?:in|at)|headquarters (?:in|at)', 'WROTE':r'wrote|written by|author of',
 'PERFORMED':r'performed|sang|recorded', 'STARRED_IN':r'starred in|stars in|appeared in',
 'PLAYED_ROLE':r'played(?: the role of)?|portrayed', 'DIRECTED':r'directed', 'ACCESS_TO':r'had access to|access to',
 'EDUCATED_AT':r'educated at|studied at|attended', 'NOMINATED_FOR':r'nominated for',
 'MAXIMUM_LOAD':r'maximum (?:load|current)|maximum of', 'REPLACED':r'replaced|superseded',
 'ENDED':r'ended|conquered|collapsed', 'CONVERTED_TO':r'converted to'}
DATE_PRED={'DIED_ON','BORN_ON','PUBLISHED_ON'}
NEG=re.compile(r'\b(not|never|neither|deny|denied|might|may|would|could|allegedly|reportedly)\b',re.I)
FAMILY=re.compile(r'\b(son|daughter|child|father|mother|parent|brother|sister|sibling|wife|husband)\s+of\b',re.I)
def sentences(text):
    """Retain exact offsets. Skip common initial/abbreviation splits; no paraphrasing."""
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
def mentions(sentence,value):
    if not isinstance(value,str) or not value.strip():return []
    return [m.span() for m in re.finditer(re.escape(value),sentence)]
def date_shape(x):
    words=set(re.findall(r'[a-z]+',re.sub(r'(\d)(st|nd|rd|th)\b',r'\1',x.lower())))
    allowed=set('january february march april may june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec bc bce ad ce b c a d of the'.split())
    return bool(re.search(r'(?<!\d)\d{1,4}(?!\d)',x)) and words<=allowed
def date_parts(x):
    nums=re.findall(r'(?<!\d)\d{1,4}(?!\d)',x)
    year=nums[0] if re.match(r'^\d{4}[-/]\d{1,2}[-/]\d{1,2}',x) else nums[-1] if nums else None
    return (year,'BC' if re.search(r'\bb\.?\s*c\.?e?\.?\b',x,re.I) else 'CE')
def date_entails(actual,claimed):
    if norm(actual)==norm(claimed):return True
    # A year-only assertion may be entailed by a full date, never the reverse.
    c=re.sub(r'\b(?:BC|BCE|AD|CE)\b','',claimed,flags=re.I).strip(' .')
    return bool(re.fullmatch(r'\d{1,4}',c)) and date_parts(actual)==date_parts(claimed)
def _witness(frame,document):
    errors=[];ss=sentences(document['text']);by={s['sid']:s for s in ss};sid=frame.get('sid');pred=frame.get('predicate')
    if sid not in by:return {'accepted':False,'errors':['SENTENCE_ID'],'frame':frame}
    if pred not in CUES:return {'accepted':False,'errors':['UNSUPPORTED_PREDICATE'],'frame':frame}
    sentence=by[sid]['text'];s=frame.get('subject','');o=frame.get('object','');trigger=frame.get('trigger','')
    spans=[mentions(sentence,v) for v in [s,trigger,o]]
    voice=frame.get('voice');combinations=[]
    import itertools
    for a,t,b in itertools.product(*spans):
        if voice=='ACTIVE' and a[1]<=t[0]<t[1]<=b[0] or voice=='PASSIVE' and b[1]<=t[0]<t[1]<=a[0] or voice=='NOMINAL' and t[1]<=a[0]<a[1]<=b[0]:combinations.append((a,t,b))
    # Repeated names are resolved by the local grammatical binding, not first occurrence.
    def local_binding(combo):
        a,t,b=combo
        if voice=='NOMINAL':return not sentence[t[1]:a[0]].strip()
        gap=re.sub(r'\([^)]*\)','',sentence[(a if voice=='ACTIVE' else b)[1]:t[0]]).strip(' ,;:')
        allowed=r'(?:(?:is|was|were|are|has|had|have|been|being|the|a|an|first|second|third|only|eldest|youngest|older|younger|beloved|eventually|later|also|born|and|child)\s*)*'
        return not gap or re.fullmatch(allowed,gap,re.I) is not None
    combinations=[c for c in combinations if local_binding(c)]
    if len(combinations)!=1:errors.append('MENTION_BINDING_NOT_UNIQUE')
    if not re.fullmatch(CUES[pred],trigger,flags=re.I):errors.append('WRONG_RELATION_TRIGGER')
    if frame.get('subject_type') not in TYPES or frame.get('object_type') not in TYPES:errors.append('TYPE_SCHEMA')
    if pred in DATE_PRED:
        if frame.get('object_type')!='DATE' or not date_shape(o):errors.append('DATE_RANGE')
        # OTHER is unresolved entity type, not evidence that an explicit death event is false.
        allowed={'WORK'} if pred=='PUBLISHED_ON' else {'PERSON','ANIMAL','OTHER'}
        if frame.get('subject_type') not in allowed:errors.append('DATE_EVENT_SUBJECT_TYPE')
    if pred=='MAXIMUM_LOAD' and (frame.get('object_type')!='QUANTITY' or not re.search(r'\d|\b(one|two|three|four|five|six|seven|eight|nine|ten)\b',o,re.I)):errors.append('QUANTITY_RANGE')
    if pred=='SAME_AS':
        if frame.get('subject_type')!=frame.get('object_type'):errors.append('IDENTITY_TYPE_MISMATCH')
        if FAMILY.search(sentence):errors.append('FAMILY_RELATION_NOT_IDENTITY')
        ys=[re.findall(r'\b(?:18|19|20)\d{2}\b',x) for x in [s,o]]
        if ys[0] and ys[1] and set(ys[0])!=set(ys[1]):errors.append('IDENTITY_YEAR_CONFLICT')
    neg_context=re.sub(re.escape(s),' ',sentence) if s else sentence
    neg_context=re.sub(r'\bMay(?=\s+\d)',' ',neg_context)
    if NEG.search(neg_context):errors.append('NEGATED_MODAL_OR_ATTRIBUTED_CONTEXT')
    if not errors:
        (sa,sb),(ta,tb),(oa,ob)=combinations[0]
        if pred in DATE_PRED and re.search(r'\b(before|after|by|until|since|between|around|about|approximately|circa)\b',sentence[tb:oa],re.I):errors.append('NON_EXACT_TEMPORAL_SCOPE')
        if voice=='ACTIVE':
            if not sb<=ta<tb<=oa:errors.append('DIRECTION')
            if pred in {'WROTE','OWNED','DIRECTED','PERFORMED','REPLACED','ENDED'} and re.search(r'\bby\b',trigger+' '+sentence[tb:oa],re.I):errors.append('PASSIVE_PATIENT_IS_NOT_AGENT')
            else:
                # Subject-to-predicate link must be a local auxiliary/apposition,
                # not an arbitrary earlier person appearing in the sentence.
                gap=re.sub(r'\([^)]*\)','',sentence[sb:ta]).strip(' ,;:')
                auxiliary=r'(?:(?:is|was|were|are|has|had|have|been|being|the|a|an|first|second|third|only|eldest|youngest|older|younger|beloved|eventually|later|also|born|and|child)\s*)*'
                if gap and not re.fullmatch(auxiliary,gap,re.I):errors.append('SUBJECT_PREDICATE_BINDING_UNPROVED')
        elif voice=='PASSIVE':
            if pred not in {'WROTE','OWNED','DIRECTED','PERFORMED','REPLACED','ENDED'} or not ob<=ta<tb<=sa:errors.append('PASSIVE_DIRECTION')
            if not re.search(r'\bby\b',sentence[tb:sa]+' '+trigger,re.I):errors.append('PASSIVE_AGENT_MARKER')
            gap=re.sub(r'\([^)]*\)','',sentence[ob:ta]).strip(' ,;:')
            if gap and not re.fullmatch(r'(?:(?:is|was|were|are|has|had|have|been|being|first|later|also)\s*)*',gap,re.I):errors.append('PASSIVE_PATIENT_BINDING_UNPROVED')
        elif voice=='NOMINAL':
            if pred not in {'DIED_ON','BORN_ON'} or not ta<tb<=sa<sb<=oa:errors.append('NOMINAL_DIRECTION')
            if sentence[tb:sa].strip():errors.append('NOMINAL_SUBJECT_BINDING')
        else:errors.append('VOICE_SCHEMA')
    qualifiers=frame.get('qualifiers',[])
    if not isinstance(qualifiers,list):errors.append('QUALIFIER_SCHEMA');qualifiers=[]
    for q in qualifiers:
        if not isinstance(q,dict) or q.get('sid') not in by or not isinstance(q.get('text'),str) or q['text'] not in by[q['sid']]['text']:errors.append('QUALIFIER_NOT_LITERAL')
    return {'accepted':not errors,'errors':sorted(set(errors)),'frame':frame,'doc_id':document['doc_id'],'sentence':by[sid],
        'support_hash':hashlib.sha256(sentence.encode()).hexdigest(),'semantics':'BOUNDED_TEXT_PATTERN_NOT_WORLD_TRUTH','types_other_than_date_quantity':'MODEL_PROPOSED_NOT_INDEPENDENTLY_PROVEN'}
def witness(frame,document):
    """Normalize surface wrappers; derive voice from verified source order, never a verdict.
    No new entity, object, date, predicate family or sentence is supplied or invented.
    """
    original=dict(frame);p=frame.get('predicate');trigger=frame.get('trigger','')
    if p in CUES and isinstance(trigger,str):
        found=list(re.finditer(r'(?<!\w)(?:'+CUES[p]+r')(?!\w)',trigger,re.I))
        if len(found)==1:
            m=found[0];prefix=trigger[:m.start()].strip();suffix=trigger[m.end():].strip()
            if not suffix and (not prefix or re.fullmatch(r'(?:(?:is|was|were|are|has|had|have|been|being|the|a|an|first|second|only)\s*)*',prefix,re.I)):
                frame={**frame,'trigger':m.group()}
    attempts=[]
    for voice in ['ACTIVE','PASSIVE','NOMINAL']:
        result=_witness({**frame,'voice':voice},document)
        if result['accepted']:attempts.append(result)
    if len(attempts)==1:
        result=attempts[0];result['model_proposal']=original;result['normalization']='Source-verified trigger wrapper and voice normalization; endpoints unchanged.';return result
    result=_witness(frame,document);result['accepted']=False
    if len(attempts)>1:result['errors'].append('MULTIPLE_SOURCE_BINDINGS')
    result['model_proposal']=original;return result
def aliases_for(certificates):
    return {(norm(c['frame']['subject']),norm(c['frame']['object'])) for c in certificates if c['accepted'] and c['frame']['predicate']=='SAME_AS'}
def eq(a,b,aliases):return norm(a)==norm(b) or (norm(a),norm(b)) in aliases or (norm(b),norm(a)) in aliases
def match_claim(claim,certificates):
    aliases=aliases_for(certificates);matches=[]
    pred=claim['predicate'];s,o=claim['subject'],claim['object']
    if pred in DATE_PRED and not date_shape(o):return {'certified':False,'reason':'INVALID_DATE_OBJECT','matches':[]}
    for c in certificates:
        if not c['accepted']:continue
        f=c['frame'];fp=f['predicate'];fs,fo=f['subject'],f['object']
        if pred=='PARENT_OF' and fp=='CHILD_OF':fp='PARENT_OF';fs,fo=fo,fs
        elif pred=='CHILD_OF' and fp=='PARENT_OF':fp='CHILD_OF';fs,fo=fo,fs
        if fp!=pred:continue
        if pred=='SAME_AS':same=eq(s,fs,set()) and eq(o,fo,set()) or eq(s,fo,set()) and eq(o,fs,set())
        else:same=eq(s,fs,aliases) and (date_entails(fo,o) if pred in DATE_PRED else eq(o,fo,aliases))
        if not same:continue
        required=claim.get('qualifiers',[]);texts=' '.join(q['text'] for q in f.get('qualifiers',[]))+' '+c['sentence']['text']
        if any(norm(q) not in norm(texts) for q in required):continue
        matches.append(f['frame_id'])
    return {'certified':bool(matches),'reason':'MATCHED_SOURCE_CERTIFICATE' if matches else 'NO_CERTIFICATE_NOT_A_TRUTH_JUDGMENT','matches':matches}
RELATION_MAP={
 'died':'DIED_ON','died on':'DIED_ON','died in':'DIED_ON','born':'BORN_ON','published':'PUBLISHED_ON','owned':'OWNED',
 'is child of':'CHILD_OF','is sibling of':'SIBLING_OF','had spouse':'SPOUSE_OF','is located in':'LOCATED_IN',
 'has headquarters located in':'HEADQUARTERED_IN','wrote':'WROTE','performed':'PERFORMED','stars in':'STARRED_IN','is a star in':'STARRED_IN',
 'appeared in':'STARRED_IN','played':'PLAYED_ROLE','directed':'DIRECTED','had access to':'ACCESS_TO','was educated at':'EDUCATED_AT',
 'was nominated for':'NOMINATED_FOR','has maximum load':'MAXIMUM_LOAD','replaced':'REPLACED','ended':'ENDED','converted to':'CONVERTED_TO'}
def convert_claim(c,plan):
    e=next(e for e in plan['edges'] if e['id']==c['edge_id']);pred=RELATION_MAP.get(norm(e['relation']))
    if pred is None:return None
    qualifiers=[];qual=e.get('qualifiers','')
    for m in re.finditer(r'\b\d{1,4}\s*(?:BC|BCE|AD|CE)?\b',qual,re.I):qualifiers.append(m.group().strip())
    if pred=='PLAYED_ROLE' and qual.lower().startswith('in '):qualifiers.append(qual[3:])
    return {'predicate':pred,'subject':c['subject'],'object':c['object'],'qualifiers':qualifiers}
