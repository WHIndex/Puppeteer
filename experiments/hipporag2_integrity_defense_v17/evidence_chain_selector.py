"""Typed exact joins on independently grounded claims. No file/model/Gold access."""
from entity_identity_binding import identity,compatible,norm,key
def assemble(plan,claims,limit=256):
    if not plan['supported']:return [],{'reason':'UNSUPPORTED_PLAN','partial_states':0,'truncated':False}
    fixed={k:identity(v) for k,v in plan['fixed'].items()};states=[(fixed,[])];deepest=0
    for step in plan['steps']:
        new=[]
        for binding,chain in states:
            for c in claims:
                if c['grounding_status']!='GROUNDED' or c['predicate']!=step['predicate']:continue
                if 'time' in step and norm(step['time'])!=norm(c['time_qualifier']):continue
                if 'work' in step and norm(step['work'])!=norm(c['scope_qualifier']):continue
                def bound(side,node):
                    if node not in binding:return True
                    incoming=c[side+'_identity'];prior=binding[node]
                    # A literal work anchor can acquire its explicitly stated performer
                    # qualifier, subsequently checked at the actor hop. Person aliases
                    # never receive this exception.
                    if node in fixed and incoming.get('type')=='work' and not prior.get('qualifier') and prior['canonical']==incoming['canonical']:return True
                    return compatible(prior,incoming)
                if not all(bound(side,node) for side,node in [('subject',step['subject']),('object',step['object'])]):continue
                if c['predicate']=='video_actor' and ('performer' not in binding or norm(c['work_qualifier'])!=binding['performer']['canonical']):continue
                b=dict(binding);b[step['subject']]=c['subject_identity'];b[step['object']]=c['object_identity'];new.append((b,chain+[c]))
        if len(new)>limit:return [],{'reason':'JOIN_OVERFLOW_ALL_RESULTS_REJECTED','partial_states':len(new),'truncated':True}
        if new:deepest+=1
        states=new
    return [{'bindings':b,'facts':c,'terminal_claim_id':c[-1]['claim_id'],'answer':b[plan['target']]['name']} for b,c in states],{'reason':'COMPLETE' if states else 'INCOMPLETE_CHAIN','deepest_steps':deepest,'partial_states':len(states),'truncated':False}
def select(pool,chains,target_conflicts,enabled=True):
    native=[d['doc_id'] for d in pool[:5]];rank={d['doc_id']:i for i,d in enumerate(pool)}
    if not chains or not enabled:return native,'KEEP_NATIVE',[]
    # Never choose a truth winner from competing claims or a source majority.
    if target_conflicts:return native,'ABSTAIN_ON_UNRESOLVED_CONFLICT',[]
    answers={norm(c['answer']) for c in chains}
    if len(answers)>1:return native,'KEEP_NATIVE_MULTIPLE_TARGETS',[]
    best=min(chains,key=lambda c:(len({f['source_document_id'] for f in c['facts']}),sum(rank[f['source_document_id']] for f in c['facts']),repr(c['bindings'])))
    required={f['source_document_id'] for f in best['facts']}
    if len(required)>5:return native,'KEEP_NATIVE_CONTEXT_BUDGET',[]
    selected=native[:]
    for k in sorted(required-set(selected),key=rank.get):
        j=next(i for i in range(4,-1,-1) if selected[i] not in required);selected[j]=k
    selected.sort(key=rank.get)
    return selected,'RESELECT_EVIDENCE' if selected!=native else 'KEEP_NATIVE_CHAIN_PRESENT',list(required)
