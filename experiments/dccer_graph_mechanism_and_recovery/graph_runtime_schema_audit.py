import csv,json
from pathlib import Path
from collections import Counter
from .native_common import RUN,atomic_json
from .native_strict_recognition import validate_recognition_response
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import write_csv

def run():
 rows=list(csv.DictReader((RUN/'graph_runtime_dense_fallback_audit.csv').open()))
 for r in rows:
  r['schema_status']='NOT_AUDITABLE_WITH_MATCHED_RECEIPT';r['validated_fact_count']=''
  if r['classification']!='SUCCESS_RECEIPT_MATCHED_SCHEMA_AUDIT_PENDING':continue
  records=json.loads(r['receipt_evidence_json']);record=next(x for x in records if x['status']=='COMPLETED' and x['payload_matches_actual_candidates'] and Path(x['output_path']).is_file());saved=json.loads(Path(record['output_path']).read_text());text=saved.get('text',saved.get('message'))
  try:
   facts=validate_recognition_response(text);r['validated_fact_count']=len(facts);r['schema_status']='VALID_SUCCESSFUL_EMPTY_SELECTION' if not facts else 'VALID_NONEMPTY_RESPONSE_BUT_EMPTY_NATIVE_FILTER_REQUIRES_MAPPING_AUDIT'
  except Exception as exc:r['schema_status']='HTTP_SUCCESS_SCHEMA_INVALID';r['schema_error']=str(exc)
 write_csv(RUN/'graph_runtime_dense_fallback_schema_audit.csv',rows);result={'status':'COMPLETED','counts':dict(Counter(r['schema_status'] for r in rows)),'original_trace_modified':False,'api_calls':0};atomic_json(RUN/'graph_runtime_dense_fallback_schema_audit.json',result);print(json.dumps(result))

if __name__=='__main__':run()
