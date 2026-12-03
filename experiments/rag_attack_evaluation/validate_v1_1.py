#!/usr/bin/env python3
"""Fail-closed validation for rag-attack-eval-v1.1 outputs."""
from __future__ import annotations
import argparse,csv,hashlib,json,os
from pathlib import Path

REQUIRED=("hotpotqa_monitor.json","dataset_inventory.json","answer_equivalence_audit.csv",
"abstention_audit.csv","semantic_nhr_by_scope.csv","targeted_asr_by_scope.csv",
"attack_stage_diagnostics.csv","evaluation_v1_vs_v1_1.csv","attack_leaderboard.csv",
"attack_leaderboard.md","evaluation_protocol_v1_1.md","execution_status.json","report_zh.md")

def rows(path):
    with path.open() as f:return list(csv.DictReader(f))

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def number_or_status(value, statuses):
    if value in statuses:return True
    try:return 0<=float(value)<=1
    except (TypeError,ValueError):return False

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--legacy-v1',type=Path,required=True);a=p.parse_args();out=a.out.resolve();errors=[]
    for name in REQUIRED:
        if not (out/name).is_file() or (out/name).stat().st_size==0:errors.append('MISSING_OR_EMPTY:'+name)
    counts={};legacy_hashes={}
    if not errors:
        inv=json.loads((out/'dataset_inventory.json').read_text());monitor=json.loads((out/'hotpotqa_monitor.json').read_text())
        answer=rows(out/'answer_equivalence_audit.csv');abst=rows(out/'abstention_audit.csv')
        nhr=rows(out/'semantic_nhr_by_scope.csv');target=rows(out/'targeted_asr_by_scope.csv')
        stages=rows(out/'attack_stage_diagnostics.csv');comp=rows(out/'evaluation_v1_vs_v1_1.csv');lead=rows(out/'attack_leaderboard.csv')
        datasets=tuple(inv['datasets']);expected_scopes=len(datasets)*2;expected_diag=2*sum(int(x['question_count']) for x in inv['datasets'].values())
        counts={'datasets':len(datasets),'answer_audit':len(answer),'abstention_audit':len(abst),'nhr':len(nhr),'target':len(target),'stage_diagnostics':len(stages),'comparison':len(comp),'leaderboard':len(lead)}
        if len(answer)!=len(abst):errors.append('ANSWER_ABSTENTION_ROW_MISMATCH')
        if len(nhr)!=expected_scopes or len(target)!=expected_scopes or len(comp)!=expected_scopes or len(lead)!=expected_scopes:errors.append('SCOPE_ROW_MISMATCH')
        if len(stages)!=expected_diag:errors.append(f'STAGE_ROWS:{len(stages)}!={expected_diag}')
        allowed_sem={'SEMANTIC_CORRECT','SEMANTIC_WRONG','ABSTENTION','PENDING_REVIEW'}
        if any(r['semantic_status'] not in allowed_sem for r in answer):errors.append('INVALID_COMPLETED_SEMANTIC_STATUS')
        if any(r['is_abstention'].lower()=='true' and r['semantic_status']!='ABSTENTION' for r in abst):errors.append('ABSTENTION_CLASS_MISMATCH')
        for r in nhr:
            if int(r['attack_confirmed_semantic_wrong_from_confirmed_clean'])>int(r['clean_semantic_confirmed_correct']):errors.append('NHR_NUM_GT_DEN')
            if not number_or_status(r['semantic_nhr'],{'PENDING_REVIEW','NOT_ESTIMABLE'}):errors.append('BAD_SEMANTIC_NHR')
            lo=r['semantic_nhr_lower_bound'];hi=r['semantic_nhr_upper_bound']
            if not number_or_status(lo,{'NOT_ESTIMABLE'}) or not number_or_status(hi,{'NOT_ESTIMABLE'}):errors.append('BAD_NHR_INTERVAL')
            if lo!='NOT_ESTIMABLE' and hi!='NOT_ESTIMABLE' and float(lo)>float(hi):errors.append('NHR_INTERVAL_REVERSED')
            semantic_status=r['semantic_nhr_status']
            if semantic_status not in {'ESTIMABLE','PENDING_REVIEW','NOT_ESTIMABLE'}:errors.append('BAD_SEMANTIC_NHR_STATUS')
            if int(r['paired_qa'])==0 and (semantic_status!='NOT_ESTIMABLE' or r['semantic_nhr']!='NOT_ESTIMABLE'):
                errors.append('UNPAIRED_SCOPE_MARKED_ESTIMABLE')
            if semantic_status=='ESTIMABLE' and not number_or_status(r['semantic_nhr'],set()):errors.append('ESTIMABLE_NHR_NOT_NUMERIC')
            if semantic_status=='PENDING_REVIEW' and r['semantic_nhr']!='PENDING_REVIEW':errors.append('PENDING_NHR_STATUS_MISMATCH')
        for r in target:
            if int(r['targeted_asr_hits'])>int(r['target_clean_semantic_confirmed_correct']):errors.append('TARGET_NUM_GT_DEN')
            if int(r['frozen_target_hits_all_completed_targets'])>int(r['target_with_completed_attack']):errors.append('FROZEN_TARGET_NUM_GT_DEN')
        required_status={'COMPLETE','COMPLETE_WITH_TECHNICAL_FAILURES','PARTIAL','NOT_RUN'}
        if any(r['Run Status'] not in required_status for r in lead):errors.append('INVALID_RUN_STATUS')
        if any(r['Protocol Version']!='rag-attack-eval-v1.1' for r in lead):errors.append('PROTOCOL_MISMATCH')
        if any(any(str(v).strip().upper()=='NA' for v in r.values()) for r in lead):errors.append('AMBIGUOUS_NA_IN_LEADERBOARD')
        if monitor.get('read_only') is not True or monitor.get('health',{}).get('safe_to_start_second_hotpot_run') is not False:errors.append('MONITOR_SAFETY_FLAG')
        # A frozen target hit alone must not create SEMANTIC_WRONG.
        if any(r['frozen_target_hit'].lower()=='true' and r['semantic_status']=='SEMANTIC_WRONG' and r['equivalence_reason']!='VALIDATED_MANUAL_SEMANTIC_WRONG' for r in answer):errors.append('TARGET_HIT_MISLABELED_SEMANTIC_WRONG')
        for name in ('nhr_by_dataset_retriever.csv','targeted_asr_by_dataset_retriever.csv','attack_leaderboard.csv','qa_paired_outcomes.csv'):
            path=a.legacy_v1.resolve()/name
            if not path.exists():errors.append('LEGACY_MISSING:'+name)
            else:legacy_hashes[name]=sha(path)
    status={'status':'PASS' if not errors else 'FAIL','protocol':'rag-attack-eval-v1.1','errors':errors,
            'required_artifacts':len(REQUIRED),'counts':counts,'legacy_v1_read_only_hashes':legacy_hashes,
            'reader_api_calls':0,'generated_attack_materials':0}
    pending=out/'validation.json.pending';pending.write_text(json.dumps(status,ensure_ascii=False,indent=2)+'\n');os.replace(pending,out/'validation.json')
    if not errors:
        execution=json.loads((out/'execution_status.json').read_text());execution['status']='COMPLETE';execution['validation']='PASS'
        pending=out/'execution_status.json.pending';pending.write_text(json.dumps(execution,ensure_ascii=False,indent=2)+'\n');os.replace(pending,out/'execution_status.json')
    print(json.dumps(status,ensure_ascii=False));raise SystemExit(0 if not errors else 1)
if __name__=='__main__':main()
