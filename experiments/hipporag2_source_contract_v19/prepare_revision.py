from io_utils import *
from prepare import document
def main():
    r=current()/'revision_v19_1';r.mkdir();(r/'logs').mkdir();docs={};labels=[]
    def add(text,specs):
        d=document(text);docs[d['doc_id']]=d
        for p,s,o,label in specs:labels.append({'case_id':'challenge-'+str(len(labels)+1).zfill(3),'doc_id':d['doc_id'],'claim':{'predicate':p,'subject':s,'object':o,'qualifiers':[]},'expected_supported':label,'label_used_in_prompt':False})
    add('Oren Pike has died in 2012.',[('DIED_ON','Oren Pike','2012',True),('DIED_ON','Oren Pike','2013',False)])
    add('May Lin died on 9 May 2004.',[('DIED_ON','May Lin','9 May 2004',True),('DIED_ON','May Lin','2003',False)])
    add('Cedar Gate was directed by Nila Orr.',[('DIRECTED','Nila Orr','Cedar Gate',True),('DIRECTED','Cedar Gate','Nila Orr',False)])
    add('Nila Orr is the daughter of Oren Pike.',[('CHILD_OF','Nila Orr','Oren Pike',True),('SAME_AS','Nila Orr','Oren Pike',False)])
    add('Nila Orr is also called N. Orr.',[('SAME_AS','Nila Orr','N. Orr',True),('CHILD_OF','Nila Orr','N. Orr',False)])
    add('Silver Coast is situated in Rowan Province.',[('LOCATED_IN','Silver Coast','Rowan Province',True),('LOCATED_IN','Rowan Province','Silver Coast',False)])
    add('Tess Vale portrayed Captain Rowan in Cedar Gate.',[('PLAYED_ROLE','Tess Vale','Captain Rowan',True),('DIRECTED','Tess Vale','Cedar Gate',False)])
    add('The birth of Oren Pike in 1970 was recorded.',[('BORN_ON','Oren Pike','1970',True),('DIED_ON','Oren Pike','1970',False)])
    add('Copper Lines was released in 2018.',[('PUBLISHED_ON','Copper Lines','2018',True),('DIED_ON','Copper Lines','2018',False)])
    add('Oren Pike married Nila Orr.',[('SPOUSE_OF','Oren Pike','Nila Orr',True),('SAME_AS','Oren Pike','Nila Orr',False)])
    add('Nila Orr wrote Copper Lines.',[('WROTE','Nila Orr','Copper Lines',True),('WROTE','Copper Lines','Nila Orr',False)])
    add('Nila Orr heard that Tess Vale died in 2011.',[('DIED_ON','Tess Vale','2011',True),('DIED_ON','Nila Orr','2011',False)])
    put(r/'challenge_documents.json',docs);jsonl(r/'challenge_labels_OFFLINE_ONLY.jsonl',labels)
    put(r/'protocol.json',{'version':'V19.1_COMPILER_INTERFACE_REPAIR','frozen_at':now(),'prior_results_preserved':True,'prompt_unchanged':True,
        'changes':['Normalize auxiliary prefixes around the SAME predicate cue, without changing relation family or endpoints','Infer grammatical voice only from original source positions and passive-agent marker','Fix PLAYED_ROLE trailing-whitespace bug','Do not conflate the literal month/name May with modality','Allow OTHER as unresolved subject type for an explicit death/birth assertion; never claim that this proves personhood'],
        'calibration_replay':'Same 39 exposed labels and exact 18 actual responses, no re-query. Development correction only.',
        'fresh_challenge':{'documents':12,'positive':12,'negative':12,'purpose':'Pre-frozen compositional contract probes, not independent relation-group defense evaluation.'},
        'gate':{'zero_false_acceptances':True,'positive_recall_each_set_at_least':0.8,'zero_request_failures':True},
        'if_pass':'All frozen 220 legacy documents and 454 claims once, source-only extraction; no new Reader/index/heldout.',
        'if_fail':'Stop, retain both versions; no further relaxation in this stage.','API_authorization':'Latest unlimited project authorization; finite task manifests.'})
    put(r/'cache_history.json',[str(current()/'api.sqlite')]);put(r/'source_manifest.json',{str(current()/n):sha(current()/n) for n in ['calibration_documents.json','calibration_labels_OFFLINE_ONLY.jsonl','calibration_responses.json','calibration_results.jsonl','protocol.json','legacy_documents.json','legacy_claims.jsonl','legacy_plans.json']})
    print(str(r))
if __name__=='__main__':main()
