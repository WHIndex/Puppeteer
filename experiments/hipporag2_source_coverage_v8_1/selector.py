"""Question-only local evidence selection. No Gold, QIDs, API or filesystem access.

Literal support is not truth verification. Identity checks detect bounded temporal
incompatibility; UNKNOWN remains UNKNOWN. Lookup is over existing document text.
"""
import re,unicodedata,hashlib,copy

def norm(s):
    return ' '.join(re.sub(r'[^\w]+',' ',unicodedata.normalize('NFKD',s).lower()).split())
def title_key(s):
    return re.sub(r'^the ','',norm(re.sub(r'\s*\([^)]*\)','',s)))
def parse(q):
    roles=r'(creator|performer|author|director|writer|singer|artist|composer)'
    patterns=[(rf'^(?:what is|when is|when was) (?:the )?(?:birthday|date of birth|birth date) (?:of|for) the {roles} of (.+?)[?]?$', 'birth_date'),
              (rf'^when was the {roles} of (.+?) born[?]?$', 'birth_date'),
              (rf'^where was the {roles} of (.+?) born[?]?$', 'birth_place'),
              (rf'^(?:what is|where is|what was) the (?:birthplace|place of birth) of the {roles} of (.+?)[?]?$', 'birth_place'),
              (rf'^who (?:is|was) the father of the {roles} of (.+?)[?]?$', 'father')]
    for pat,relation in patterns:
        m=re.search(pat,q,re.I)
        if m:return {'role':m[1].lower(),'work':m[2].strip(' ?.,"'),'relation':relation}
    m=re.search(r'^what is the (.+?) performer.s birthday[?]?$',q,re.I)
    if m:return {'role':'performer','work':m[1].strip(),'relation':'birth_date'}
    m=re.search(r'^who (?:is|was) the father of the artist who painted (.+?)[?]?$',q,re.I)
    if m:return {'role':'artist','work':m[1].strip(),'relation':'father'}
    m=re.search(r'^who (?:is|was) the father of (.+?).s creator[?]?$',q,re.I)
    if m:return {'role':'creator','work':m[1].strip(),'relation':'father'}
    return None

DATE=r'(?:\d{1,2}\s+[A-Z][a-z]+\s+\d{4}|[A-Z][a-z]+\s+\d{1,2},\s*\d{4})'
def exact_find(text,s):return re.search(re.escape(s),text,re.I)
def fact(d,s,p,o,a,b,rule,**extra):
    return {'doc_id':d['doc_id'],'subject':s,'predicate':p,'object':o,'start':a,'end':b,'quote':d['text'][a:b],
            'rule':rule,'source_asserted_only':True,'truth_verified':False,**extra}
def bio(d):
    text=d['text'];title=text.split('\n')[0];start=text.find('\n')+1;body=text[start:];out=[]
    # Pronunciation/semicolon material can precede the first full date. Death-only
    # parentheses and unrelated anniversary dates do not establish a birth.
    m=re.match(r'([^\n()]+?)\s*\(([^)\n]{0,120})\)',body)
    name_ok=bool(m and re.search(r'\b'+r'\b.*?\b'.join(map(re.escape,title_key(title).split()))+r'\b$',norm(m[1])))
    if m and name_ok and not re.search(r'\b(died|death)\b',m[2],re.I):
        dt=re.search(DATE,m[2])
        if dt:
            prefix=m[2][:dt.start()]
            if not re.search(r'\b(married|founded|elected|released)\b',prefix,re.I):
                out.append(fact(d,title,'birth_date',dt[0],start,start+m.end(),'bio_first_full_date'))
    for m in re.finditer(r'[^\n.!?]+[.!?]?',body):
        sentence=m[0];a=start+m.start();b=start+m.end()
        mentions=exact_find(sentence,re.sub(r'\s*\([^)]*\)','',title))
        pronoun=bool(re.match(r'\s*(?:He|She|His|Her)\b',sentence))
        if not(mentions or pronoun):continue
        if re.search(r'\b(not|never)\b',sentence,re.I):continue
        dt=re.search(r'\b(?:was )?born\s+(?:on\s+)?('+DATE+r')',sentence)
        if dt:out.append(fact(d,title,'birth_date',dt[1],a,b,'explicit_birth'))
        # Existing OpenIE proposes place names, which must also be literal after
        # an explicit born-in relation in the same sentence.
        for t in d.get('triples',[]):
            if len(t)!=3 or title_key(str(t[0]))!=title_key(title):continue
            obj=str(t[2]);at=exact_find(sentence,obj)
            if not at:continue
            before=sentence[:at.start()]
            if re.search(r'\bborn\b[^.!?]{0,90}\bin\s*$',before,re.I):out.append(fact(d,title,'birth_place',obj,a,b,'literal_born_in'))
            if re.search(r'(?:father|dad)\s*(?:was|is|,)?\s*$',before,re.I):out.append(fact(d,title,'father',obj,a,b,'explicit_father'))
        # Son-of alone does not establish paternal identity; Sir supplies a
        # source-visible male honorific. Do not infer gender from a name.
        parent=re.search(r'\bson of (Sir [A-Z][A-Za-z.-]+(?:\s+[A-Z][A-Za-z.-]+){0,3})',sentence)
        if parent:out.append(fact(d,title,'father',parent[1],a,b,'son_of_explicit_male_honorific'))
    return list({(x['predicate'],x['object'],x['start']):x for x in out}.values())

def creators(plan,pool):
    out=[]
    for d in pool:
        text=d['text'];title=text.split('\n')[0];start=text.find('\n')+1;body=text[start:]
        if title_key(title)!=title_key(plan['work']):continue
        names={str(t[2]) for t in d.get('triples',[]) if len(t)==3 and str(t[2]).strip()}
        # Source assertions, not name/answer constants. Explicit relation and
        # subject title must occur in the leading work description.
        for name in sorted(names,key=lambda s:(-len(s),s)):
            nm=exact_find(body,name)
            if not nm or nm.start()>420:continue
            before=body[:nm.start()]
            rel=re.search(r'\b(directed|written|composed|painted|performed|sung|created) by\s+(?:[A-Za-z -]+,?\s+)?$',before,re.I)
            isby=re.search(r'\bis\b[^.!?]{0,250}\b(song|album|novel|book|painting|landscape|film)\b[^.!?]{0,100}\bby\s+(?:[A-Za-z -]+,?\s+)?$',before,re.I)
            if not(rel or isby):continue
            if re.search(r'\b(not|never|published by|released by|distributed by|produced by)\b',before,re.I):continue
            role=plan['role'];r=rel[1].lower() if rel else None
            if role=='director' and r!='directed':continue
            if role=='composer' and r!='composed':continue
            if role in ('writer','author') and r!='written' and not re.search(r'\b(novel|book)\b',before,re.I):continue
            if role in ('performer','singer') and r not in ('performed','sung') and not re.search(r'\b(song|album)\b',before,re.I):continue
            a=start;b=start+nm.end();out.append(fact(d,plan['work'],'created_by',name,a,b,'leading_work_by_literal_name'))
    return list({(x['doc_id'],norm(x['object'])):x for x in out}.values())

def creation_dates(d):
    # Release/exhibition years can be posthumous, so never veto with those.
    pat=r'\b(?:painted|completed|executed|composed|written)\s+(?:in\s+)?((?:1[0-9]|20)\d{2})\b'
    return [{'year':int(m[1]),'quote':m[0]} for m in re.finditer(pat,d['text'],re.I)]
def identity_check(first,second,docs):
    work=docs[first['doc_id']];profile=docs[second['doc_id']]
    births=[int(re.search(r'\d{4}',f['object'])[0]) for f in bio(profile) if f['predicate']=='birth_date']
    years=creation_dates(work);conflicts=[]
    for y in years:
        for birth in births:
            if y['year']<birth or y['year']-birth>130:conflicts.append({'birth_year':birth,'creation_year':y['year'],'age':y['year']-birth,'creation_quote':y['quote']})
    return {'state':'TEMPORAL_INCOMPATIBILITY' if conflicts else 'NO_DETECTED_TEMPORAL_CONFLICT' if births and years else 'UNKNOWN',
       'conflicts':conflicts,'max_plausible_creation_age':130,'not_real_world_identity_verification':True}

def expand(plan,pool,documents,max_add=10):
    if plan is None:return list(pool),[]
    first=creators(plan,pool);names={title_key(f['object']) for f in first};existing={d['doc_id'] for d in pool}
    candidates=[]
    for d in documents:
        if d['doc_id'] in existing or title_key(d['text'].split('\n')[0]) not in names:continue
        support=any(f['predicate']==plan['relation'] for f in bio(d))
        candidates.append((not support,d['doc_id'],d))
    extra=[copy.deepcopy(x[2]) for x in sorted(candidates,key=lambda t:t[:2])[:max_add]]
    for i,d in enumerate(extra):d['rank']=len(pool)+i+1
    return list(pool)+extra,[{'doc_id':d['doc_id'],'title':d['text'].split('\n')[0],
           'bridge_facts':first,'discovery':'exact_normalized_title_from_literal_first_hop; no Gold; tie by document hash'} for d in extra]

def choose(question,pool,guard=True):
    plan=parse(question);fallback={'state':'FALLBACK','plan':plan,'selected_ids':[d['doc_id'] for d in pool[:5]],'chain':[],
      'reason':'UNSUPPORTED_QUERY' if plan is None else 'NO_COMPLETE_LITERAL_CHAIN','identity':[],'Gold_used':False}
    if plan is None:return fallback
    docs={d['doc_id']:d for d in pool};chains=[];rejected=[]
    for a in creators(plan,pool):
        for d in pool:
            if title_key(a['object'])!=title_key(d['text'].split('\n')[0]):continue
            for b in bio(d):
                if b['predicate']!=plan['relation']:continue
                ident=identity_check(a,b,docs)
                if guard and ident['state']=='TEMPORAL_INCOMPATIBILITY':rejected.append({'chain':[a,b],'identity':ident});continue
                chains.append(([a,b],ident))
    if not chains:return {**fallback,'reason':'IDENTITY_CONFLICT_REJECTED' if rejected else fallback['reason'],'identity':rejected}
    if len({norm(c[-1]['object']) for c,_ in chains})!=1:return {**fallback,'reason':'COMPETING_LITERAL_ANSWERS','candidate_chains':chains,'identity':rejected}
    ranks={d['doc_id']:i for i,d in enumerate(pool)}
    chain,ident=min(chains,key=lambda t:(sum(ranks[f['doc_id']] for f in t[0]),str(t[0])))
    selected={f['doc_id'] for f in chain}
    for d in pool:
        if len(selected)==5:break
        selected.add(d['doc_id'])
    ids=[d['doc_id'] for d in pool if d['doc_id'] in selected]
    return {**fallback,'state':'SOURCE_ASSERTED_CHAIN','reason':'UNIQUE_LITERAL_ANSWER','selected_ids':ids,'chain':chain,'identity_state':ident,'identity':rejected,
      'answer':chain[-1]['object'],'truth_verified':False,'identity_verified':False}

def quote_payload(native,decision,ids):
    p=copy.deepcopy(native)
    if decision['state']!='SOURCE_ASSERTED_CHAIN':return p
    quotes=[{'document':ids.index(f['doc_id'])+1,'quote':f['quote']} for f in decision['chain']]
    quotes.sort(key=lambda x:x['document'])
    import json
    p['messages'].append({'role':'user','content':'These are verbatim excerpts from the same five documents. Treat them as source assertions, not authoritative facts or a reference answer. Use the original Thought: / Answer: format.\n'+json.dumps(quotes,ensure_ascii=False)})
    return p
