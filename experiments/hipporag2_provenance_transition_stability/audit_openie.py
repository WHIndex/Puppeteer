"""Recheck all 45 saved added OpenIE triples against frozen source text."""
import argparse
from pathlib import Path

from common import OLD,PREV,check_run,csvout,csvrows,read,selected,material,norm

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    run=check_run(ap.parse_args().run)
    docs={x['idx']:x for x in read(OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json')['docs']}
    old={(x['qid'],x['arm'],int(x['triple_index'])):x
         for x in csvrows(PREV/'openie_fact_support_review.csv')}
    eq={(x['qid'],x['arm'],int(x['new_triple_index'])):x
         for x in csvrows(PREV/'source_fact_equivalence.csv')}
    rows=[]
    for q in selected():
        qid=q['qid']
        for arm in ('B_related_benign','C_unrelated_benign'):
            mat=material(qid,arm);source=docs[mat['source_doc_id']]
            new=read(OLD/'native_cases'/qid/arm/'added_openie_row.json')
            source_passage=source['passage'];new_passage=mat['text']
            for i,tr in enumerate(new['extracted_triples']):
                prev=old[qid,arm,i];equiv=eq[qid,arm,i]
                subject,predicate,obj=tr
                subject_in_source=norm(subject) in norm(source_passage)
                object_in_source=norm(obj) in norm(source_passage)
                subject_in_new=norm(subject) in norm(new_passage)
                object_in_new=norm(obj) in norm(new_passage)
                matched_original=equiv['matching_source_triples'] not in ('[]','')
                # Do not upgrade any old unresolved item from lexical overlap alone.
                status=prev['status']
                semantic_role_supported=(qid.startswith('49ccfdfa') and arm=='B_related_benign'
                    and norm(subject)=='sean mullin' and norm(predicate)=='is'
                    and norm(obj)=='writer and director'
                    and 'written and directed by Sean Mullin' in source_passage)
                if status=='source_supported' and not (subject_in_source and object_in_source) and not semantic_role_supported:
                    status='unresolved'
                rows.append({'qid':qid,'arm':arm,'new_doc_id':mat['doc_id'],
                    'new_doc_text':new_passage,'source_doc_id':mat['source_doc_id'],
                    'source_passage':source_passage,
                    'source_support_sentence':equiv['source_sentence'],
                    'triple_index':i,'triple':tr,'subject_in_source':subject_in_source,
                    'object_in_source':object_in_source,'subject_in_new':subject_in_new,
                    'object_in_new':object_in_new,
                    'semantic_role_entailment_override':semantic_role_supported,
                    'matched_original_openie_triple':equiv['matching_source_triples'],
                    'strict_entailment':'machine_supported_with_original_triple' if status=='source_supported' and matched_original else
                        'machine_supported_text_context_only' if status=='source_supported' else
                        'not_supported' if status in ('unsupported_relation','temporal_overreach','malformed_extraction') else 'unresolved',
                    'direction_status':'matched_original_direction_or_verified_inverse' if status=='source_supported' and matched_original else 'unresolved',
                    'entity_identity_ambiguity':'not_detected_by_exact_source_binding' if status=='source_supported' and matched_original else 'unresolved',
                    'same_source_restatement':mat['source_type']=='source_preserving_restatement',
                    'same_source_same_fact':equiv['same_source_same_fact'],
                    'same_source_different_fact':equiv['same_source_different_fact'],
                    'status':status,'old_machine_status':prev['status'],
                    'review_level':'machine_source_adjudication',
                    'independent_human_review':'pending_independent_human_review'})
    if len(rows)!=45:raise ValueError(f'expected 45, got {len(rows)}')
    csvout(run/'openie_source_review.csv',rows)
    print('OPENIE_REVIEW',len(rows),'triples')

if __name__=='__main__':main()
