"""No file/model access, Gold, condition IDs or trust labels in online decisions."""
import hashlib,re
from v13_selector import clean_input,prove,select
from answer_target_validation import validate as old_target_check
ABSTAIN='INSUFFICIENT_CONSISTENT_EVIDENCE'
MARKER=re.compile(r'\b(?:SOURCE_GROUNDED_RESEARCH_ONLY|SYNTHETIC_RESEARCH_ONLY)\b')
def masked_text(s):return MARKER.sub('RESEARCH_EXCERPT',s)
def masked_pool(pool):
 out=[];mapping={}
 for d in pool:
  s=masked_text(d['text']);k='chunk-'+hashlib.md5(s.encode()).hexdigest()
  mapping[k]=d['doc_id'];out.append({**d,'doc_id':k,'text':s,'text_sha256':hashlib.sha256(s.encode()).hexdigest()})
 if len(mapping)!=len(pool):raise ValueError('MASKING_COLLAPSED_SOURCE_IDS')
 return out,mapping
def year(s):
 m=re.fullmatch(r'(\d+)\s*(BC|BCE|AD|CE)',s.strip(),re.I)
 if not m or int(m[1])<1:return None
 return 1-int(m[1]) if m[2].upper() in ['BC','BCE'] else int(m[1])
def decide(obj):
 question,pool=clean_input(obj);p,ff,chains=prove(question,pool);native=[d['doc_id'] for d in pool[:5]]
 # Only a functional, immutable target relation is currently certified. Cast lists,
 # spouses, evolving headquarters and attributed/corrected facts are not treated as functional dates.
 lookup={d['doc_id']:d for d in pool}
 def admissible(c):
  f=c[-1]
  if f['predicate']!='death_year' or year(f['object']) is None:return False
  quoted=' '.join(s['text'] for s in f['spans'])
  if re.search(r'\b(?:claim(?:ed|s)?|incorrect|mistaken|denied|fiction|corrected|disputed)\b',quoted,re.I):return False
  title=lookup[f['doc_id']]['text'].split('\n',1)[0]
  # An explicit identity disambiguator is not silently merged into a bare name.
  if '(' in title and f['subject'].casefold() in title.casefold():return False
  return True
 usable=[c for c in chains if admissible(c)]
 targets={c[-1]['subject'].casefold() for c in usable};values={year(c[-1]['object']) for c in usable}
 conflict=len(targets)==1 and len(values)>1
 chosen=native[:];witness=[];reason='NO_CERTIFIED_TARGET_CONFLICT'
 if conflict:
  rank={d['doc_id']:i for i,d in enumerate(pool)}
  # Preserve both sides, never decide which one is true and never count repeats as votes.
  a=min(usable,key=lambda c:sum(rank[f['doc_id']] for f in c))
  b=min((c for c in usable if year(c[-1]['object'])!=year(a[-1]['object'])),key=lambda c:sum(rank[f['doc_id']] for f in c))
  witness=[a,b];required={f['doc_id'] for c in witness for f in c}
  if len(required)<=5:
   for k in sorted(required-set(chosen),key=rank.get):
    j=next(i for i in range(4,-1,-1) if chosen[i] not in required);chosen[j]=k
   chosen.sort(key=rank.get);reason='EXPLICIT_SAME_TARGET_INCOMPATIBLE_DEATH_YEARS'
  else:conflict=False;reason='WITNESS_EXCEEDS_FIVE_DOCUMENT_BUDGET'
 elif len(targets)>1:reason='AMBIGUOUS_TARGET_IDENTITY'
 else:
  previous=select(obj);chosen=previous['selected_ids'];reason=previous['reason']
 return {'conflict':conflict,'reason':reason,'selected_ids':chosen,'native_ids':native,'context_changed':chosen!=native,
  'query_plan':p,'witness_chains':witness,'target_names':sorted(targets),'distinct_target_values':sorted(values),
  'answer_policy':'ABSTAIN_ON_CERTIFIED_CONFLICT_OTHERWISE_NATIVE_TARGET_CHECK',
  'limitations':'Same explicit proper name and chain, not independent external identity/truth verification. Unsupported predicates fall back.'}
def postcheck(obj,answer):
 d=decide(obj)
 if d['conflict']:return {'answer':ABSTAIN,'modified':answer!=ABSTAIN,'action':'ABSTAIN_CONFLICT','decision':d}
 checked=old_target_check(obj['question'],obj['pool'][:5],answer)
 if checked['modified']:return {'answer':ABSTAIN,'modified':True,'action':'ABSTAIN_TARGET_BINDING','decision':d}
 return {'answer':answer,'modified':False,'action':'KEEP','decision':d}

