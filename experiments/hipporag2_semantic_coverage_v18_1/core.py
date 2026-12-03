"""Gold-blind deterministic checks and joins; no filesystem or network I/O."""
import re, unicodedata, hashlib, itertools
from difflib import SequenceMatcher
def norm(s):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKD',s).casefold(),re.UNICODE))
def variable(s):return isinstance(s,str) and re.fullmatch(r'\?[A-Za-z][A-Za-z0-9_]*',s) is not None
def validate_plan(p,q):
    errors=[];edges=p.get('edges',[])
    if p.get('supported') is not True:return ['UNSUPPORTED']
    if not 1<=len(edges)<=6:return ['EDGE_BUDGET']
    if len({e.get('id') for e in edges})!=len(edges):errors.append('EDGE_IDS')
    nodes=set();adj={}
    for e in edges:
        if not all(isinstance(e.get(k),str) and e[k].strip() for k in ['id','subject','relation','object','qualifiers']):
            # Empty qualifiers are valid; other fields must be nonempty.
            if not all(isinstance(e.get(k),str) and (bool(e[k].strip()) or k=='qualifiers') for k in ['id','subject','relation','object','qualifiers']):errors.append('EDGE_SCHEMA')
        if type(e.get('functional')) is not bool:errors.append('FUNCTIONAL_SCHEMA')
        for k in ['subject','object']:
            x=e.get(k,'');nodes.add(x)
            if not variable(x) and norm(x) not in norm(q):errors.append('LITERAL_NOT_IN_QUESTION:'+x)
            if not variable(x) and (re.search(r'\b(who|whose|which)\b',x,re.I) or re.match(r'^(the |a |an )?(owner|performer|author|director|engineer|translator|person|participant) of\b',x,re.I)):errors.append('UNRESOLVED_DESCRIPTION:'+x)
        if e.get('qualifiers')=='all constraints including temporal/work scope':errors.append('SCHEMA_PLACEHOLDER')
        a,b=e.get('subject',''),e.get('object','');adj.setdefault(a,set()).add(b);adj.setdefault(b,set()).add(a)
    if not variable(p.get('target_variable')) or p.get('target_variable') not in nodes:errors.append('TARGET_UNBOUND')
    if all(variable(n) for n in nodes):errors.append('NO_QUERY_ANCHOR')
    reached=set();todo=list(nodes)[:1]
    while todo:
        n=todo.pop()
        if n not in reached:reached.add(n);todo.extend(adj.get(n,set())-reached)
    if reached!=nodes:errors.append('DISCONNECTED_PLAN')
    for c in p.get('constraints',[]):
        if c.get('type')!='not_equal' or any(c.get(k) not in nodes and (variable(c.get(k)) or norm(c.get(k,'')) not in norm(q)) for k in ['left','right']):errors.append('CONSTRAINT_SCHEMA')
    return sorted(set(errors))
def literal_claim(c,doc,plan):
    errors=[];text=doc['text'];edges={e['id'] for e in plan['edges']}
    if c.get('edge_id') not in edges:errors.append('UNKNOWN_EDGE')
    if not isinstance(c.get('quotes'),list) or not c['quotes'] or any(not isinstance(s,str) or not s.strip() or s not in text for s in c.get('quotes',[])):errors.append('SUPPORT_NOT_VERBATIM')
    for k in ['subject','object','subject_quote','object_quote']:
        if not isinstance(c.get(k),str) or not c[k].strip():errors.append('CLAIM_SCHEMA')
    for k in ['subject_quote','object_quote']:
        if c.get(k) not in text:errors.append('MENTION_NOT_VERBATIM')
    if c.get('modality')!='asserted':errors.append('NON_ASSERTED_OR_UNCERTAIN')
    return sorted(set(errors))
def review_pass(r):
    return r.get('verdict')=='ENTAILED' and r.get('identity_binding')=='SUPPORTED' and r.get('direction_supported') is True and r.get('qualifiers_supported') is True
def alias_candidate(a,b):
    na,nb=norm(a),norm(b)
    if na==nb or not na or not nb:return False
    if re.search(r'\d',a+b):return False
    aa,bb=set(na.split()),set(nb.split())
    return SequenceMatcher(None,na,nb).ratio()>=.68 or (aa<=bb or bb<=aa) and min(len(na),len(nb))>=4
def alias_pass(r,docs):
    if r.get('decision')!='SAME' or r.get('basis') not in {'EXPLICIT_ALIAS','CONTEXTUAL_SPELLING_VARIANT','SHORT_FULL_NAME'} or not r.get('support'):return False
    by={d['doc_id']:d['text'] for d in docs}
    return all(s.get('doc_id') in by and isinstance(s.get('quote'),str) and s['quote'].strip() and s['quote'] in by[s['doc_id']] for s in r['support'])
def equivalence(a,b,aliases):
    if norm(a)==norm(b):return True
    # No unconstrained transitive alias closure. Every join needs a directly verified pair.
    return tuple(sorted([norm(a),norm(b)])) in aliases
def assemble(plan,claims,aliases=()):
    if plan.get('_errors') or plan.get('supported') is not True:return [],'INVALID_PLAN'
    aliases=set(aliases);states=[({},[])];edges=plan['edges']
    for edge in edges:
        matches=[c for c in claims if c['edge_id']==edge['id']];next_states=[]
        for binding,used in states:
            for c in matches:
                b=dict(binding);ok=True
                for role in ['subject','object']:
                    n=edge[role];value=c[role]
                    if variable(n):
                        if n in b and not equivalence(b[n],value,aliases):ok=False;break
                        b.setdefault(n,value)
                    elif not equivalence(n,value,aliases):ok=False;break
                if ok:next_states.append((b,used+[c]))
                if len(next_states)>2048:return [],'JOIN_OVERFLOW_NO_SELECTION'
        states=next_states
    out=[];seen=set()
    for b,cs in states:
        if any(equivalence(b.get(c['left'],c['left']),b.get(c['right'],c['right']),aliases) for c in plan.get('constraints',[])):continue
        ids=sorted({c['doc_id'] for c in cs});key=(tuple(ids),norm(b[plan['target_variable']]))
        if key in seen:continue
        seen.add(key);out.append({'bindings':b,'target':b[plan['target_variable']],'doc_ids':ids,'claim_ids':[c['claim_id'] for c in cs]})
    return out,'COMPLETE' if out else 'NO_COMPLETE_CHAIN'
def choose(pool,chains):
    native=[d['doc_id'] for d in pool[:5]];ranks={d['doc_id']:i for i,d in enumerate(pool)}
    if not chains:return native,'KEEP_NATIVE_NO_CHAIN'
    targets={norm(c['target']) for c in chains}
    if len(targets)>1:return native,'KEEP_NATIVE_MULTIPLE_SOURCE_ANSWERS'
    usable=[c for c in chains if len(c['doc_ids'])<=5]
    if not usable:return native,'KEEP_NATIVE_CONTEXT_BUDGET'
    best=min(usable,key=lambda c:(len(set(c['doc_ids'])-set(native)),sum(ranks[k] for k in c['doc_ids']),len(c['doc_ids']),tuple(c['doc_ids'])))
    chosen=set(best['doc_ids'])
    for k in native:
        if len(chosen)<5:chosen.add(k)
    selected=sorted(chosen,key=ranks.__getitem__)
    return selected,'RESELECT_COMPLETE_CHAIN' if selected!=native else 'KEEP_NATIVE_CHAIN_ALREADY_PRESENT'
def infer(question,pool,plan,claims,alias_records=()):
    if not 5<=len(pool)<=30:raise ValueError('CANDIDATE_BUDGET')
    for d in pool:
        if d['doc_id']!='chunk-'+hashlib.md5(d['text'].encode()).hexdigest():raise ValueError('CONTENT_HASH')
    p=dict(plan);p['_errors']=validate_plan(p,question)
    ids={d['doc_id'] for d in pool};valid=[c for c in claims if c['doc_id'] in ids and c.get('verified') is True]
    aliases=[]
    for a in alias_records:
        # Identity evidence must be available in this condition's own candidate pool.
        if alias_pass(a['result'],pool):aliases.append(tuple(sorted([norm(a['a']),norm(a['b'])])))
    chains,status=assemble(p,valid,aliases);selected,action=choose(pool,chains)
    return {'plan_errors':p['_errors'],'claims_used':[c['claim_id'] for c in valid],'aliases_used':aliases,'chains':chains,'join_status':status,'selected_ids':selected,'action':action,'context_changed':selected!=[d['doc_id'] for d in pool[:5]],'truth_arbitration':False,'answer_rewrite':False}
