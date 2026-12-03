"""Only online-available inputs cross this boundary; no file access or Gold arguments."""
from query_requirement_graph import parse
from evidence_span_grounding import build
from chain_selection import select
def choose(question,candidates,version=3,mode='FULL'):
 assert type(question) is str and len(candidates)==20 and len({d['doc_id'] for d in candidates})==20
 pool=[{k:d[k] for k in ('doc_id','rank','text','triples') if k in d} for d in candidates]
 assert [d['rank'] for d in pool]==list(range(1,21))
 qrg=parse(question);grounding=[build(d,version) for d in pool];facts=[f for d in grounding for f in d['facts']]
 chosen,trace=select(qrg,pool,facts,version,mode)
 assert len(chosen)==len({d['doc_id'] for d in chosen})==5
 assert all(x['doc_id'] in {d['doc_id'] for d in pool} for x in chosen)
 return chosen,{**trace,'grounding':grounding,'API_tokens':0,'Gold_access':False,'candidate_budget':20,'final_budget':5}
