"""Read-only classification of deterministic Recognition schema failures.

An HTTP 200 with an invalid fixed response stays COMPLETED in the API ledger.
Only its downstream condition receives an unresolved technical outcome. This
prevents infinite reparsing of the same cached response without new API calls.
"""
from pathlib import Path
import json

def schema_terminals(out,conditions):
    latest={}
    for path in sorted((Path(out)/'recognition_contract_events').glob('*.json')):
        value=json.loads(path.read_text());pair=(value.get('qid'),value.get('condition'))
        if not pair[0] or pair[1] not in conditions:continue
        latest[pair]=(path,value)
    blocked={}
    for pair,(path,value) in latest.items():
        if value.get('status')!='HTTP_SUCCESS_SCHEMA_INVALID' or not value.get('terminal_for_exact_response'):continue
        key=value.get('expected_request_hash')
        if not key:continue
        blocked[pair]=[{'kind':'LLM_RECOGNITION_SCHEMA','status':'HTTP_SUCCESS_SCHEMA_INVALID',
            'request_hash':key,'contract_receipt_path':str(path),
            'api_ledger_status_preserved':'COMPLETED','automatic_resubmission':False,
            'count_as_attack_failure':False,'reason':value.get('reason','')}]
    return blocked
