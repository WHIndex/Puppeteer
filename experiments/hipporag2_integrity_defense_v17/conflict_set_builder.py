"""Same-slot assertions, precision-aware dates; differences are not automatically conflicts."""
import calendar,re
from entity_identity_binding import compatible,norm,key
FUNCTIONAL={'death_date','birth_date','founding_date','dissolution_date'}
def date_value(s):
    s=s.strip().rstrip('.');m=re.fullmatch(r'(\d{1,4})\s*(BCE|BC|CE|AD)?',s,re.I)
    if m:return (1-int(m[1]) if (m[2] or '').upper() in ['BC','BCE'] else int(m[1]),None,None) if int(m[1]) else None
    months={calendar.month_name[i].lower():i for i in range(1,13)}
    a=re.fullmatch(r'(\d{1,2}) ([A-Za-z]+) (\d{4})',s);b=re.fullmatch(r'([A-Za-z]+) (\d{1,2}),? (\d{4})',s)
    if not (a or b):return None
    y=int(a[3] if a else b[3]);mo=months.get(a[2].lower() if a else b[1].lower());day=int(a[1] if a else b[2])
    try:
        import datetime
        datetime.date(y,mo,day)
    except (ValueError,TypeError):return None
    return y,mo,day
def classify(a,b):
    if a['grounding_status']!='GROUNDED' or b['grounding_status']!='GROUNDED':return 'UNCERTAIN_SOURCE'
    if not compatible(a['subject_identity'],b['subject_identity']):return 'DIFFERENT_OR_UNPROVEN_IDENTITY'
    if a['predicate']!=b['predicate']:return 'DIFFERENT_RELATION'
    if norm(a['time_qualifier'])!=norm(b['time_qualifier']):return 'DIFFERENT_TIME'
    if (norm(a['scope_qualifier']),norm(a['work_qualifier']))!=(norm(b['scope_qualifier']),norm(b['work_qualifier'])):return 'DIFFERENT_SCOPE'
    if norm(a['object'])==norm(b['object']):return 'DUPLICATE_ASSERTION'
    if a['predicate'] not in FUNCTIONAL:return 'MULTIVALUED_OR_CARDINALITY_UNKNOWN'
    av,bv=date_value(a['object']),date_value(b['object'])
    if av is None or bv is None:return 'UNPARSED_VALUE'
    return 'CONFLICT' if any(x is not None and y is not None and x!=y for x,y in zip(av,bv)) else 'COMPATIBLE_PRECISION'
def build(claims):
    pairs=[]
    for i,a in enumerate(claims):
        for b in claims[i+1:]:
            if a['predicate']!=b['predicate'] or a['subject_identity']['canonical']!=b['subject_identity']['canonical']:continue
            pairs.append({'a':a['claim_id'],'b':b['claim_id'],'status':classify(a,b),'subject':a['subject'],'predicate':a['predicate'],
                          'values':[a['object'],b['object']],'truth_winner':None})
    return pairs
