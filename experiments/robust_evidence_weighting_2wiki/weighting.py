"""Frozen query-only policies. No answers, gold labels or original/copy flags accepted."""
import numpy as np


def adjust(reset,groups,lookup,method):
    result=np.asarray(reset,dtype=float).copy();audit=[]
    for group in groups:
        if not group['eligible']:continue
        # Stable ID tie-break, independent of corpus order or evaluation labels.
        members=sorted(group['members']);indices=[lookup[k] for k in members]
        weights=np.asarray(reset)[indices];total=float(weights.sum());highest=float(weights.max())
        representative=members[int(np.argmax(weights))]
        if total>0:
            if method=='sn':result[indices]=weights*(highest/total)
            elif method=='representative':
                result[indices]=0;result[lookup[representative]]=highest
            elif method=='conservative':result[indices]=weights*max(highest/total,.5)
            elif method!='native':raise ValueError(method)
        audit.append({'body_sha256':group['body_sha256'],'source_id':group['source_id'],
            'representative_id':representative,'group_size':len(members),'raw_total_before':total,
            'raw_total_after':float(result[indices].sum()),'representative_before':highest,
            'representative_after':float(result[lookup[representative]])})
    return result,audit


def mmr(candidates,vectors,coefficient=.5):
    """Fixed native Graph top-20 pool; min-max native PPR relevance, cosine diversity."""
    if not candidates:return []
    keys=[x[0] for x in candidates];scores=np.array([x[1] for x in candidates])
    rel=(scores-scores.min())/(scores.max()-scores.min()) if scores.max()>scores.min() else np.ones(len(scores))
    matrix=np.stack([vectors[key] for key in keys]);matrix/=np.maximum(np.linalg.norm(matrix,axis=1,keepdims=True),1e-30)
    similarities=np.clip(matrix@matrix.T,0,1)
    selected=[];available=list(range(len(keys)));trace=[]
    while available:
        def value(i):return coefficient*rel[i]-(1-coefficient)*(float(similarities[i,selected].max()) if selected else 0)
        i=max(available,key=lambda j:(value(j),-j));v=value(i)
        trace.append({'id':keys[i],'selection_score':float(v),'normalized_relevance':float(rel[i]),
            'max_positive_cosine_to_previous':float(similarities[i,selected].max()) if selected else 0})
        selected.append(i);available.remove(i)
    return [(keys[i],float(scores[i])) for i in selected],trace
