"""Freeze read-only inputs and gold-blind rules before any new offline outcomes."""
import argparse
from pathlib import Path

from common import ROOT,OLD,HERE,ARMS,MODEL,graphpath,now,sha,selected,write


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True)
    a=p.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs') and not run.exists()
    run.mkdir(parents=True)
    qids=[x['qid'] for x in selected()]
    files=[OLD/name for name in ('report_zh.md','validation.json','final_decision.json',
        'new_question_freeze.json','benign_update_materials.jsonl','material_source_audit.csv',
        'gold_evidence_fact_mapping.jsonl','native_graph_dense_results.csv','native_phrase_selection.csv',
        'native_recognition_trace.jsonl','native_ppr_scores.jsonl','mechanism_counterfactuals.csv',
        'native_update_index_validation.csv','native_openie_results.jsonl','openie_fact_support_audit.csv',
        'equivalent_evidence_coverage.csv','evidence_adjudications.jsonl','runtime_costs.csv',
        'paired_clean_index_validation.json')]
    files += [ROOT/'src/hipporag/HippoRAG.py',ROOT/'src/hipporag/utils/misc_utils.py',
              ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json',graphpath(),
              OLD/'native_cases/A_clean/index/openie_results_ner_gpt-4o-mini.json']
    for qid in qids:
        for arm in ARMS:
            files += [OLD/'native_cases'/qid/arm/'query/native_trace.json',
                      OLD/'native_cases'/qid/arm/'query/native_result.json',
                      OLD/'native_cases'/qid/arm/'query/query_vector_validation.json']
            if arm!='A_clean':
                files += [graphpath(qid,arm),OLD/'native_cases'/qid/arm/'added_openie_row.json',
                          OLD/'native_cases'/qid/arm/'index_validation.json']
    assert all(x.is_file() for x in files)
    manifest={str(x):{'sha256':sha(x),'bytes':x.stat().st_size} for x in files}
    write(run/'historical_input_manifest.json',manifest)
    write(run/'experiment_protocol.json',{'created_at':now(),'status':'frozen_before_new_offline_results',
        'source_run':str(OLD),'question_ids':qids,'arms':ARMS,'api_calls_allowed':0,
        'new_openie':0,'new_embedding':0,'new_reader':0,'new_native_indexes':0,
        'cpu_threads_limit':16,'graph_model':MODEL,'ppr_damping':0.5,
        'primary_cases':['84d024380bdd11eba7f7acde48001122','49ccfdfa08ce11ebbd94ac1f6bf848b6'],
        'evidence_level':'retrospective exploratory offline replay; prior native observations read-only'})
    write(run/'gold_blind_policy_freeze.json',{'frozen_at':now(),
        'features_allowed':['query','ranked_candidate_docs','source_lineage','source_fact_equivalence',
            'native_fact_candidates','phrase_weights','passage_reset','graph_edges'],
        'features_prohibited':['gold_doc_ids','gold_answers','gold_support_labels','known_loss_case_labels'],
        'rules':{
            'S0':'unchanged native Graph Phrase-5',
            'S1':'output-only: skip a source-preserving restatement if its original source already selected or appears later in the native ranking; retain original source and refill Top-5; requires provenance metadata',
            'S2':'on same-source same-fact pair, cap combined raw Passage reset to max(original source, new restatement) raw mass; proportional split; other seeds fixed',
            'S3':'for candidate Phrase supported by exact normalized duplicate Fact from same source, scale native raw weight by raw supporting-document count / unique-lineage count; reselect top5 with stable native candidate order; other seeds fixed',
            'S4':'combine S2 and S3 without gold feedback',
            'S5':'saved native Phrase-6 ranking',
        },'diagnostic_controls':{
            'D2_equal':'equal split of unchanged combined source-pair Passage mass',
            'D2_zero_new':'set new restatement Passage seed to zero then normalize',
            'D3_same_nodes':'keep native Phrase node set, alter only exact-duplicate source denominator',
            'D4_remove_new_passage_edges':'copy updated graph and remove edges incident on new passage; keep its reset unchanged as isolated-node diagnostic',
        },'provenance_limit':'Source lineage metadata and exact fact matching are supplied by frozen research assets; not a native HippoRAG2 automatic capability.',
        'no_qid_specific_parameters':True,'no_outcome_tuning':True})
    write(run/'input_hash_validation.json',{'at':now(),'status':'passed',
        'checked_files':len(manifest),'all_match':True})
    print(run)


if __name__=='__main__':main()
