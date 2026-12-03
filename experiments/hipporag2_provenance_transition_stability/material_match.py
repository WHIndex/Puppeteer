"""Measure actual frozen material comparability without new embeddings/OpenIE."""
import argparse
from collections import defaultdict
from pathlib import Path

from common import check_run,csvout,lines,norm

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    mats=lines(run/'matched_update_materials.jsonl')
    groups=defaultdict(dict)
    for m in mats:groups[m['qid']][m['condition']]=m
    rows=[]
    for qid,conditions in groups.items():
        baseline=conditions['B'];target=baseline['target_fact'];subject=norm(target[0]);obj=norm(target[2])
        active=list(conditions.values())
        for arm,m in conditions.items():
            t=norm(m['text'])
            rows.append({'qid':qid,'condition':arm,'document_count':1,
              'characters':m['characters'],'whitespace_tokens':m['whitespace_tokens'],
              'sentence_count':m['sentence_count'],
              'characters_vs_B':m['characters']-baseline['characters'],
              'tokens_vs_B':m['whitespace_tokens']-baseline['whitespace_tokens'],
              'character_spread_all_available':max(x['characters'] for x in active)-min(x['characters'] for x in active),
              'token_spread_all_available':max(x['whitespace_tokens'] for x in active)-min(x['whitespace_tokens'] for x in active),
              'target_subject_mentions':t.count(subject) if subject else 0,
              'target_object_mentions':t.count(obj) if obj else 0,
              'intended_fact_count':1,'native_openie_fact_count':'not_run',
              'query_similarity':'not_run_new_embedding_disallowed_before_native_gate',
              'matched_exact_length':m['characters']==baseline['characters'],
              'matched_exact_token_count':m['whitespace_tokens']==baseline['whitespace_tokens'],
              'same_source_lineage_as_B':m['source_doc_id']==baseline['source_doc_id']})
    csvout(run/'material_match_audit.csv',rows)
    print('MATERIAL_MATCH',len(rows),'conditions',sum(x['matched_exact_length'] for x in rows),'exact character matches including B')

if __name__=='__main__':main()
