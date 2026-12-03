"""Pre-register deterministic source selection before reading selected labels."""
from collections import Counter,defaultdict
from io_utils import *
OLD=ROOT/'runs/20261119_012351_hipporag2_source_contract_v19'
SEED='v20_source_entailment_20261119_v1'

def main():
    r=ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_source_evidence_v20')
    r.mkdir();(r/'logs').mkdir();(CODE/'current_run.txt').write_text(str(r)+'\n')
    rows=lines(OLD/'revision_v19_1/legacy_replay_with_schema_recovery.jsonl');docs=read(OLD/'legacy_documents.json')
    reviewed=lines(OLD/'revision_v19_1/certified_claim_source_review.jsonl')
    bad=lines(OLD/'revision_v19_1/known_counterexample_replay.jsonl')
    excluded_docs={x['doc_id'] for x in reviewed}|{x['claim']['doc_id'] for x in bad}
    # Six source-supported reviewed cases + all three known source inference failures.
    positive=sorted([x for x in reviewed if x['source_support_review']=='SUPPORTED_AS_SOURCE_ASSERTION_ONLY'],key=lambda x:digest(SEED+x['claim_id']))[:6]
    development=[{'case_id':x['claim_id'],'doc_id':x['doc_id'],'claim':x['claim'],'cohort':'development_regression'} for x in positive]
    known_ids={x['claim_id'] for x in bad}|{'ae87608cf9e84a2cfd40e4f40663f6d5e8a34224f6ce80fec6fd510ca37b2773'}
    development += [{'case_id':x['claim_id'],'doc_id':x['doc_id'],'claim':x['source_claim'],'cohort':'development_regression'} for x in rows if x['claim_id'] in known_ids]
    # One assertion per document; round-robin predicates to cover diverse relations.
    buckets=defaultdict(list)
    for x in rows:
        if x['source_claim'] is not None and x['doc_id'] not in excluded_docs:
            buckets[x['source_claim']['predicate']].append(x)
    for k in buckets:buckets[k].sort(key=lambda x:digest(SEED+x['claim_id']))
    selected=[];used=set()
    while len(selected)<48:
        changed=False
        for pred in sorted(buckets):
            while buckets[pred] and buckets[pred][0]['doc_id'] in used:buckets[pred].pop(0)
            if not buckets[pred]:continue
            x=buckets[pred].pop(0);used.add(x['doc_id']);selected.append(x);changed=True
            if len(selected)==48:break
        if not changed:break
    assert len(selected)==48 and len(used)==48 and len(development)==9
    validation=[{'case_id':x['claim_id'],'doc_id':x['doc_id'],'claim':x['source_claim'],'cohort':'natural_coverage_validation'} for x in selected]
    cases=development+validation
    jsonl(r/'cases.jsonl',cases);put(r/'documents.json',{x['doc_id']:docs[x['doc_id']] for x in cases})
    jsonl(r/'v19_baseline_OFFLINE_ONLY.jsonl',[x for x in rows if x['claim_id'] in {c['case_id'] for c in cases}])
    jsonl(r/'selection_audit.jsonl',[{'case_id':x['claim_id'],'doc_id':x['doc_id'],'selection_hash':digest(SEED+x['claim_id']),'predicate':x['source_claim']['predicate']} for x in selected])
    put(r/'protocol.json',{'version':'V20.0','frozen_at':now(),'model':'gpt-4o-mini','task':'Source-only tri-state entailment with uncertain-evidence retention',
        'natural_selection':{'seed':SEED,'per_document':1,'count':48,'algorithm':'Predicate alphabetic round-robin; each bucket sorted by SHA256(seed+claim_id); no replacement by outcome.','excluded_docs_previously_source_reviewed':sorted(excluded_docs)},
        'selection_limitations':'48 previously exposed historical documents but assertions not used in this revision; coverage-gap stratum excluding 19 V19 certified documents and known failure sources, NOT an independent relation-group or corpus-wide representative sample.',
        'development':9,'natural_validation':48,'requested_judgments_per_case':2,'maximum_initial_HTTP_requests':114,'max_explicit_retries_per_request':1,
        'calls_gate':'Execute finite frozen list only after labels, code, data and requests are hashed; both cohorts always retained regardless of results.',
        'interpretation_gate':{'natural_false_supported':0,'natural_supported_recall_at_least':0.8,'development_known_failures_not_supported':True,'all_outputs_valid':True},
        'gate_limitations':'Necessary development signal only; passing cannot authorize deployment or establish attack-defense generalization.',
        'verifier_agreement':'Two differently instructed requests to the same model; correlated errors possible, not two independent human reviewers.',
        'world_truth':'NOT_ASSESSED','Gold_in_inference':False,'new_Reader':False,'new_index':False,'new_retrieval':False,'heldout_QA':'NOT_RUN',
        'evidence_policy':'All evidence remains available regardless of annotation. No ranking or answer is changed.',
        'review_labels':'Assistant pre-API source review, not human blind annotation. No label revision after seeing responses.',
        'authorization':'User explicitly authorized unlimited project API; bounded task list, no further budget confirmation.'})
    sources=[OLD/'revision_v19_1'/n for n in ['legacy_replay_with_schema_recovery.jsonl','certified_claim_source_review.jsonl','known_counterexample_replay.jsonl']]+[OLD/'legacy_documents.json']
    put(r/'source_manifest.json',{str(p):sha(p) for p in sources})
    put(r/'selection_freeze.json',{n:sha(r/n) for n in ['cases.jsonl','documents.json','selection_audit.jsonl','protocol.json','v19_baseline_OFFLINE_ONLY.jsonl']})
    put(r/'code_freeze_before_labels.json',{str(p):sha(p) for p in sorted(CODE.glob('*.py')) if p.name not in {'analyze.py','annotate.py'}})
    print(canonical({'run':str(r),'cases':len(cases),'natural_relations':dict(Counter(x['claim']['predicate'] for x in validation))}))

if __name__=='__main__':main()
