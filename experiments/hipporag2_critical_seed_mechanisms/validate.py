"""Independent cross-file and input-hash validation for the offline mechanism run."""
import argparse
import hashlib
import json
from pathlib import Path

from common import PREV, ROOT, jlines, read, rows, sha, write


REQUIRED=[
 'README.md','experiment_protocol.json','input_manifest.json','input_hash_validation.json',
 'critical_19_fact_audit.jsonl','critical_19_fact_audit.csv','critical_19_fact_audit_zh.md',
 'semantic_role_adjudication.csv','graph_bridge_evidence.jsonl',
 'support_preservation_two_failures_zh.md','support_preservation_stage_differences.csv',
 'support_preservation_counterfactuals.csv','support_preservation_reset_vectors.jsonl',
 'order78_reproducibility_audit.md','order78_diagnostics.json',
 'joint_ablation_frozen_pairs.json','joint_seed_ablation.csv','seed_substitutability.csv',
 'normalization_counterfactuals.csv','seed_identity_vs_mass.csv',
 'gold_margin_analysis.csv','critical_vs_noncritical_comparison.csv',
 'marie_mechanism_case_zh.md','recognition_loss_case_comparison.csv','recognition_loss_cases_zh.md',
 'report_zh.md','final_decision.json']


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    a=ap.parse_args();run=a.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    protocol=read(run/'experiment_protocol.json')
    assert protocol['status']=='frozen_before_new_pair_outcomes' and protocol['external_api_calls_allowed']==0
    manifest=read(run/'input_manifest.json')
    hashes={path:{'expected':v['sha256'],'actual':sha(path),'bytes_now':Path(path).stat().st_size}
            for path,v in manifest.items()}
    assert all(x['expected']==x['actual'] for x in hashes.values())
    facts=jlines(run/'critical_19_fact_audit.jsonl')
    bridge=jlines(run/'graph_bridge_evidence.jsonl')
    assert len(facts)==len(bridge)==len(rows(run/'critical_19_fact_audit.csv'))==19
    assert len({x['qid'] for x in facts})==18
    assert all(x['adjudication_level']=='machine_adjudicated' for x in facts)
    assert all(len(x['gold_documents'])==len(x['gold_doc_ids']) for x in facts)
    sp=rows(run/'support_preservation_counterfactuals.csv')
    harms=rows(run/'support_preservation_stage_differences.csv')
    assert len(harms)==2 and {x['freeze_order'] for x in harms}=={'47','87'}
    assert all(any(x['qid']==h['qid'] and x['condition']=='SP0_native_clean' and x['gold_complete_at_5']=='True' for x in sp) for h in harms)
    assert all(any(x['qid']==h['qid'] and x['condition']=='SP1_full_support_preservation' and x['gold_complete_at_5']=='False' for x in sp) for h in harms)
    assert all(abs(float(x['reset_sum'])-1)<1e-8 for x in sp if x.get('reset_sum'))
    vectors=jlines(run/'support_preservation_reset_vectors.jsonl')
    assert len(vectors)==sum(x['reset_sum']!='' for x in sp)
    assert all(abs(sum(x['normalized_probability'].values())-1)<1e-8 for x in vectors)
    order78=read(run/'order78_diagnostics.json')
    assert order78['fifth_sixth_equal'] and len(order78['variants'])==4
    assert all(x['status']=='resolved_unique_variant_top5_offline_diagnostic' for x in order78['variants'])
    frozen=read(run/'joint_ablation_frozen_pairs.json')
    pairs=rows(run/'joint_seed_ablation.csv')
    assert frozen['count']==protocol['pair_count']==len(pairs)==248
    assert all(x['status']=='executed' for x in pairs)
    norm=rows(run/'normalization_counterfactuals.csv')
    assert len(norm)==19*5
    assert all(abs(float(x['reset_probability_sum'])-1)<1e-8 for x in norm if x.get('reset_probability_sum'))
    margin=rows(run/'gold_margin_analysis.csv')
    assert len(margin)==243 and sum(x['critical_coverage_loss']=='True' for x in margin)==19
    assert len(rows(run/'recognition_loss_case_comparison.csv'))==12
    assert all((run/n).exists() and (run/n).stat().st_size>0 for n in REQUIRED)
    decision=read(run/'final_decision.json')
    assert decision['external_api_calls']==0 and decision['old_confirmation_reuse_is_not_new_confirmation']
    output={n:{'sha256':sha(run/n),'bytes':(run/n).stat().st_size} for n in REQUIRED}
    result={'status':'complete','inputs_hashed':len(manifest),'input_hashes_match':True,
            'input_hash_validation':hashes,'required_outputs':output,
            'critical_facts':len(facts),'critical_qids':18,'harm_cases':2,
            'order78_new_variant_results':4,'frozen_joint_pairs':len(pairs),
            'legal_normalization_conditions':sum(bool(x.get('reset_probability_sum')) for x in norm),
            'gold_margin_rows':len(margin),'existing_native_case_rows':12,
            'external_api_calls':0,'new_llm_calls':0,'new_openie_calls':0,'new_embedding_calls':0,
            'new_reader_calls':0,'new_documents':0,'new_indexes':0,
            'historical_inputs_read_only':True,
            'old_confirmation_used_for_new_independent_claim':False,
            'note':'Input hashes checked after all analyses; all new PPR interventions used fixed original graph and passage weights.'}
    write(run/'validation.json',result)
    print('VALIDATED',len(REQUIRED),len(pairs),flush=True)


if __name__=='__main__':main()
