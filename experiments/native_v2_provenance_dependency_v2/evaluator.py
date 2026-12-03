from __future__ import annotations
from experiments.native_v2_provenance_dependency.algorithm import predicate_class,similarity

def slot_correct(candidate:dict|None,gold:list[str])->bool:
 return bool(candidate and candidate.get('target_predicate')==predicate_class(gold[1]) and similarity(candidate.get('bridge',''),gold[0])>=.5)

def evaluate(pred:dict,gold:list[str])->dict:
 ranked=[slot_correct(x,gold) for x in pred.get('candidates',[])]
 raw=slot_correct(pred.get('selected'),gold);accepted=bool(pred.get('accepted'))
 return {'raw_top1_correct':raw,'recall_at_1':any(ranked[:1]),'recall_at_3':any(ranked[:3]),
  'recall_at_5':any(ranked[:5]),'recall_at_10':any(ranked[:10]),'coverage':accepted,
  'accepted_correct':accepted and raw,'correct_rejected':raw and not accepted,'wrong_rejected':not raw and not accepted,
  'source_capable':bool(pred.get('selected') and (pred['selected'].get('source_doc_id') or pred['selected'].get('source_doc_ids'))),
  'source_span_present':bool(pred.get('selected') and (pred['selected'].get('source_span') or pred['selected'].get('evidence_spans'))),
  'source_verified':bool(pred.get('source_validation',{}).get('verified'))}

