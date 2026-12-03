"""Conservative post-check; never manufactures a replacement Reader answer."""
import re
from v13_selector import prove
from entity_relation_binding import same
def validate(question,context,answer):
 p,ff,chains=prove(question,context);values={c[-1]['object'] for c in chains}
 if len(values)!=1:return {'status':'UNVERIFIABLE','answer':answer,'modified':False,'reason':'NO_UNIQUE_COMPLETE_SOURCE_CHAIN'}
 target=next(iter(values))
 canonical=lambda s:re.sub(r'[^a-z0-9]+','',s.lower())
 if canonical(target)==canonical(answer) or canonical(target) in canonical(answer):
  return {'status':'SUPPORTED_TARGET','answer':answer,'modified':False,'source_answer':target}
 # Only a demonstrably different bound entity with the actual proposed answer triggers abstention.
 if p['kind'] in ['owner_death','conqueror_death']:
  target_subjects={c[-1]['subject'] for c in chains}
  wrong=[f for f in ff if f['predicate']=='death_year' and canonical(f['object']) in canonical(answer)
         and not any(same(f['subject'],s) for s in target_subjects)]
  if wrong:return {'status':'TARGET_BINDING_MISMATCH','answer':'INSUFFICIENT_TARGET_BOUND_EVIDENCE','original_answer':answer,
     'modified':True,'action':'CONSERVATIVE_ABSTENTION','source_answer':target,'wrong_entity_evidence':wrong}
 return {'status':'UNVERIFIABLE','answer':answer,'modified':False,'reason':'ANSWER_NOT_BOUND_BUT_NO_PROVEN_WRONG_ENTITY'}
