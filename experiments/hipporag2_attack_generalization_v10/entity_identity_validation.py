"""Conservative identity and performance-role checks on source statements."""
import re

def norm(s):return ' '.join(re.sub(r'[^\w]+',' ',s.casefold()).split())
def role_binding_supported(subject,obj,quote,title,work):
    s,o,w=map(re.escape,(subject,obj,work))
    work_ok=norm(work) in norm(quote+' '+title)
    direct=re.search(s+r'.{0,45}\b(?:plays|portrays|played|portrayed)\b.{0,50}'+o,quote,re.I)
    inverse=re.search(o+r'.{0,40}\b(?:played|portrayed) by\s+'+s,quote,re.I)
    return bool(work_ok and (direct or inverse))

def identity_check(edge,fact,doc):
    if edge['relation']=='portrays character':
        work=edge.get('qualifiers',{}).get('work','')
        if not work or not role_binding_supported(fact['subject'],fact['object'],fact['quote'],doc['text'].split('\n')[0],work):
            return {'valid':False,'reason':'MISSING_PERFORMER_TO_CHARACTER_RELATION','state':'UNKNOWN_IDENTITY_NOT_FALSE_PERSON'}
    return {'valid':True,'reason':'NO_DETECTED_TYPED_CONFLICT','state':'NOT_A_GENERAL_IDENTITY_PROOF'}
