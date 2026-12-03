"""Offline replay on all 454 historical candidates; no rejudgment or API."""
from collections import Counter
from io_utils import *
from lossless_adapter import adapt

def main():
    r=current();old=ROOT/'runs/20261119_012351_hipporag2_source_contract_v19'
    cases=lines(old/'legacy_claims.jsonl');plans=read(old/'legacy_plans.json');docs=read(old/'legacy_documents.json')
    rows=[]
    for c in cases:
        edge=next(e for e in plans[c['query_key']]['edges'] if e['id']==c['edge_id'])
        out=adapt(c,edge,docs[c['doc_id']])
        assert out['relation_text']==edge['relation']
        assert out['required_qualifier_text']==edge['qualifiers']
        assert out['subject']['value']==c['subject'] and out['object']['value']==c['object']
        assert out['source_text']==docs[c['doc_id']]['text']
        rows.append(out)
    jsonl(r/'lossless_adapter_results_POSTHOC.jsonl',rows)
    stats={'phase':'COMPLETED_OFFLINE','scope':'Post hoc engineering repair, NOT recomputed V20 semantic performance',
        'rows':len(rows),'readiness':dict(Counter(x['readiness'] for x in rows)),
        'relation_text_preserved':len(rows),'qualifier_text_preserved':len(rows),'source_text_preserved':len(rows),
        'semantic_judgments':'NOT_RUN','original_frozen_results_changed':False,'new_API':0,
        'code':{str(CODE/n):sha(CODE/n) for n in ['lossless_adapter.py','audit_adapter.py','test_lossless_adapter.py']},
        'source':{str(old/n):sha(old/n) for n in ['legacy_claims.jsonl','legacy_plans.json','legacy_documents.json']},
        'at':now()}
    put(r/'lossless_adapter_validation.json',stats);print(canonical(stats))

if __name__=='__main__':main()
