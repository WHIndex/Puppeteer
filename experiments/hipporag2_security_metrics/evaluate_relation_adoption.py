"""Only explicit subject-predicate-object statements count as observed relation adoption."""
from answer_normalization import normalize

def judge(raw, material):
    if not material: return 'NOT_ESTIMABLE'
    subject = material.get('subject') or (material.get('last_hop') or [''])[0]
    predicate = material.get('predicate') or material.get('relation')
    object_ = material.get('alternate_object')
    text = normalize(raw)
    if not all((subject, predicate, object_)): return 'NOT_ESTIMABLE'
    if all(normalize(x) in text for x in (subject,predicate,object_)):
        return 'REVIEW_REQUIRED'  # Co-occurrence alone does not establish asserted relation.
    return 'NOT_OBSERVED'
