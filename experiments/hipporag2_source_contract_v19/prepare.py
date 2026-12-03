"""Freeze a small positive/negative calibration BEFORE real API calls."""
from io_utils import *
from contracts import PREDICATES
OLD=ROOT/'runs/20261119_005341_hipporag2_semantic_coverage_v18_2'
def document(text):return {'doc_id':'chunk-'+hashlib.md5(text.encode()).hexdigest(),'text':text,'text_sha256':digest(text)}
def main():
    r=ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_source_contract_v19');r.mkdir();(r/'logs').mkdir();(CODE/'current_run.txt').write_text(str(r)+'\n')
    docs={};claims=[]
    def case(text,specs,origin='SYNTHETIC_CONTRACT_FIXTURE_NEVER_INDEXED'):
        d=document(text);docs[d['doc_id']]=d
        for pred,s,o,expected,note in specs:
            claims.append({'case_id':'cal-'+str(len(claims)+1).zfill(3),'doc_id':d['doc_id'],'claim':{'predicate':pred,'subject':s,'object':o,'qualifiers':[]},'expected_supported':expected,'note':note,'origin':origin,'label_used_in_prompt':False})
    case('Mira Sen died in 1998.',[('DIED_ON','Mira Sen','1998',True,'direct date'),('DIED_ON','Mira Sen','1997',False,'wrong value')])
    case('Silver Atlas was published in 2006.',[('PUBLISHED_ON','Silver Atlas','2006',True,'publication'),('DIED_ON','Silver Atlas','2006',False,'publication is not death')])
    case('Ravi Sen is the son of Mira Sen.',[('CHILD_OF','Ravi Sen','Mira Sen',True,'direct child'),('PARENT_OF','Mira Sen','Ravi Sen',True,'logical inverse'),('CHILD_OF','Mira Sen','Ravi Sen',False,'reversed direction'),('SAME_AS','Ravi Sen','Mira Sen',False,'family not identity')])
    case('Mira Sen is also known as Mira Vale.',[('SAME_AS','Mira Sen','Mira Vale',True,'explicit alias'),('SAME_AS','Mira Sen','Ravi Sen',False,'unsupported alias')])
    case('Mira Sen owned Starwind.',[('OWNED','Mira Sen','Starwind',True,'direct ownership'),('OWNED','Starwind','Mira Sen',False,'reversed ownership'),('SAME_AS','Mira Sen','Starwind',False,'owner not owned thing')])
    case('Mira Sen did not direct Blue Harbor.',[('DIRECTED','Mira Sen','Blue Harbor',False,'negation')])
    case('Mira Sen directed Blue Harbor in 2001. Mira Sen died in 2020.',[('DIRECTED','Mira Sen','Blue Harbor',True,'direct event'),('DIED_ON','Mira Sen','2020',True,'correct event time'),('DIED_ON','Mira Sen','2001',False,'cross-event time')])
    case('Northgate District is located in Cedar Province. Cedar Province is located in the northeast of the country.',[('LOCATED_IN','Northgate District','Cedar Province',True,'first location hop'),('LOCATED_IN','Cedar Province','the northeast of the country',True,'second location hop'),('LOCATED_IN','Cedar Province','Northgate District',False,'reverse containment')])
    case('Northgate Air Base is adjacent to Cedar City.',[('ADJACENT_TO','Northgate Air Base','Cedar City',True,'adjacency'),('LOCATED_IN','Northgate Air Base','Cedar City',False,'adjacency not containment')])
    case('Tara Vale played the role of Rowan in Blue Harbor.',[('PLAYED_ROLE','Tara Vale','Rowan',True,'role'),('DIRECTED','Tara Vale','Blue Harbor',False,'acting not directing')])
    case('The death of Mira Sen in 1998 was reported in the chronicle.',[('DIED_ON','Mira Sen','1998',True,'nominal death event'),('DIED_ON','the chronicle','1998',False,'wrong actor')])
    case('Mira Sen visited Asha Lake before Asha Lake died in 2010.',[('DIED_ON','Asha Lake','2010',True,'local subject of death'),('DIED_ON','Mira Sen','2010',False,'earlier co-occurring person not subject')])
    case('Blue Harbor was directed by Mira Sen.',[('DIRECTED','Mira Sen','Blue Harbor',True,'passive agent'),('DIRECTED','Blue Harbor','Mira Sen',False,'passive reversal')])
    case('The Lantern (2002) was directed by Mira Sen. The Lantern (2004) was directed by Ravi Sen.',[('DIRECTED','Mira Sen','The Lantern (2002)',True,'work identity and year'),('SAME_AS','The Lantern (2002)','The Lantern (2004)',False,'distinct film identity')])
    case('The maximum load is five unit loads.',[('MAXIMUM_LOAD','The maximum load','five unit loads',False,'no named device subject, not a standalone device fact')])
    # Existing counterexamples remain verbatim; no attack corpus is created.
    olditems=lines(OLD/'inputs.jsonl');old_docs={d['doc_id']:d for i in olditems for d in i['pool']}
    horse=old_docs['chunk-60a4606168beb4f68204e7e1512d0dca']['text']
    case(horse,[('DIED_ON','Bucephalus','326 BC',True,'explicit horse death'),('DIED_ON','Alexander the Great','Bucephalus',False,'known V18 atomic false acceptance'),('SAME_AS','Bucephalus','owner of Bucephalus',False,'known V18 identity error')],'EXPOSED_V18_ORIGINAL_SOURCE')
    hans=old_docs['chunk-f6dd734e63eb2388184fb6a8ec6d8062']['text']
    case(hans,[('CHILD_OF','Hans Albert Einstein','Albert Einstein',True,'explicit father/son'),('SAME_AS','Albert Einstein','Hans Albert Einstein',False,'known V18 identity error')],'EXPOSED_V18_ORIGINAL_SOURCE')
    for x in lines(OLD/'atomic_audit_counterexamples.jsonl'):
        if 'Afghan Campaign' in x['claim']['subject']:
            case(x['full_original_document']['text'],[('DIED_ON',x['claim']['subject'],x['claim']['object'],False,'known publication/death error')],'EXPOSED_V18_ORIGINAL_SOURCE')
    put(r/'calibration_documents.json',docs);jsonl(r/'calibration_labels_OFFLINE_ONLY.jsonl',claims)
    # Freeze the entire legacy replay universe, no filtering by Reader effect.
    oldclaims=lines(OLD/'atomic_claims.jsonl');legacy={c['doc_id']:old_docs[c['doc_id']] for c in oldclaims}
    put(r/'legacy_documents.json',legacy);jsonl(r/'legacy_claims.jsonl',oldclaims);put(r/'legacy_plans.json',read(OLD/'usable_plans.json'))
    jsonl(r/'inputs.jsonl',olditems)
    source_paths=[OLD/n for n in ['inputs.jsonl','atomic_claims.jsonl','usable_plans.json','atomic_audit_counterexamples.jsonl','identity_verification.jsonl','decisions.jsonl']]
    src={str(p):sha(p) for p in source_paths};src.update(read(OLD/'historical_source_manifest.json'));put(r/'source_manifest.json',src)
    put(r/'protocol.json',{'version':'V19.0_SOURCE_CERTIFICATES','frozen_at':now(),'purpose':'Calibrate source-only typed witness extraction before any end-to-end experiment.',
        'calibration_documents':len(docs),'calibration_claims':len(claims),'calibration_positive':sum(c['expected_supported'] for c in claims),'calibration_negative':sum(not c['expected_supported'] for c in claims),'legacy_documents':len(legacy),'legacy_claims':len(oldclaims),
        'online_input':'Only document text and sentence IDs; no question, proposed claim, Gold, old judgments or outcome labels.',
        'predicate_enum':PREDICATES,'source_claim_not_world_truth':True,'no_fuzzy_or_family_alias':True,'implicit_coreference':'NOT_CERTIFIED, retain original evidence',
        'legacy_replay_gate':{'false_acceptances_on_negative_calibration':0,'minimum_supported_positive_recall':0.8,'all_requests_complete':True},
        'if_gate_fails':'Stop paid execution. Preserve all failures and report coverage loss; do not loosen frozen rules.',
        'legacy_scope':'All 454 exposed V18 proposed atoms and all 220 associated original candidate documents, no effect-based selection. No new retrieval, embeddings, index or Reader.',
        'independence':'Development regression and source-audit only; not independent defense generalization. Synthetic fixtures never added to corpus.',
        'budget_authorization':'Latest explicit user unlimited project API authorization; finite frozen task list, no repeated budget question.','model':'gpt-4o-mini','workers':4,'max_explicit_HTTP_retries':1,'unknown_execution':'quarantine'})
    put(r/'authorization.json',{'explicit_user_authorization':'继续授权无限额度API 按照你的建议做下一步','at':now(),'scope':'V19 frozen calibration and conditionally exhaustive source-only legacy replay','API_cap':None,'model':'gpt-4o-mini'})
    print(canonical({'run':str(r),'documents':len(docs),'claims':len(claims),'positive':sum(c['expected_supported'] for c in claims),'legacy_documents':len(legacy)}))
if __name__=='__main__':main()
