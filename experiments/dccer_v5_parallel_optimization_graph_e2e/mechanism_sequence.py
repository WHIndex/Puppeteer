"""Serialize exact-overlap Reader versions; leave Graph work independent."""
import json,time
from .protocol import OUT
from .mechanism_reader import prepare,execute,status as refresh_status,policy_filtered_qids,analyze
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import dump

def main():
    dependency=OUT/'mechanism_v5/reader_execution_status.json'
    while True:
        status=json.loads(dependency.read_text()) if dependency.exists() else {}
        if status.get('status') in {'COMPLETED','COMPLETED_WITH_SERVICE_FILTERED'}:break
        if status.get('status')=='PARTIAL_REVIEW_TECHNICAL_FAILURES':
            status=refresh_status(OUT/'mechanism_v5')
            if status['status']=='COMPLETED_WITH_SERVICE_FILTERED':break
            dump(OUT/'mechanism_sequence_status.json',{'status':'BLOCKED_BASE_REQUEST_REVIEW','dependency':str(dependency),'reason':'avoid cross-version resubmission of unresolved exact requests'});return
        dump(OUT/'mechanism_sequence_status.json',{'status':'WAITING_BASE_EXACT_CACHE','dependency_completed':status.get('completed_instances',0)})
        time.sleep(15)
    analyze(OUT/'mechanism_v5')
    filtered=policy_filtered_qids(OUT/'mechanism_v5')
    for name,renderer in [('mechanism_best','LEGACY'),('mechanism_fluent','DECLARATIVE')]:
        out=OUT/name
        prepare(out,'BEST_DEV',OUT/'bestdev_development_predictions.jsonl',renderer)
        if filtered:dump(out/'blocked_qids.json',{'qids':sorted(filtered),'source':str(dependency),'reason':'Preserve terminal service rejection, no bypass or changed-input retry'})
        dump(OUT/'mechanism_sequence_status.json',{'status':'RUNNING','phase':name})
        execute(out,10)
        status=json.loads((out/'reader_execution_status.json').read_text())
        if not status['status'].startswith('COMPLETED'):
            dump(OUT/'mechanism_sequence_status.json',{'status':'BLOCKED_REQUEST_REVIEW','phase':name});return
    dump(OUT/'mechanism_sequence_status.json',{'status':'COMPLETED','total_qa_condition_instances':900,'exact_requests_reused':True})

if __name__=='__main__':main()
