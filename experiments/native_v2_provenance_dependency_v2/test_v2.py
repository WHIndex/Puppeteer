from .entities import norm,resolve
from .sentence_claims import extract
from .algorithm_v2 import predict,schema_v2
from .evaluator import evaluate

def run():
 assert norm('Władysław')=='wladyslaw'
 trace={'docs':['A\nA was the son of B.','B\nB was born in C.'],'doc_ids':['d1','d2'],'accepted_facts':[],'candidate_facts':[]}
 cs=extract("Where was A's father born?",trace);assert any(c.object=='B' and c.source_span for c in cs)
 p=predict("Where was A's father born?",trace);assert p['selected']['bridge']=='B' and p['accepted']
 e=evaluate(p,['B','place of birth','C']);assert e['raw_top1_correct'] and e['accepted_correct']
 assert schema_v2("Who is A's uncle?")==('father','sibling')
 return 'PASS'
