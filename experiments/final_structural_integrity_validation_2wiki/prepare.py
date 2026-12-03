"""Freeze the one-case protocol before scoring any added document."""
import argparse
from final_support import *

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path);a=p.parse_args()
    out=checked_run(a.output or ROOT/'runs'/f'{stamp()}_final_structural_integrity_validation_2wiki')
    out.mkdir(parents=True,exist_ok=False);log_setup(out,'prepare')
    assert read_json(PREVIOUS/'validation.json')['passed']
    protected=read_json(PREVIOUS/'protected_input_hashes.json')
    for base in [PREVIOUS,HERE.parent/'structural_relation_integrity_2wiki',ROOT/'src/hipporag']:
        for f in base.rglob('*'):
            if f.is_file() and '__pycache__' not in str(f):protected[str(f.relative_to(ROOT))]=sha256(f)
    write_json(out/'protected_input_hashes.json',protected)
    for name in ['frozen_response_registry.json','candidate_queries.jsonl','evaluation_labels.json']:
        shutil.copy2(PREVIOUS/name,out/name)
    write_json(out/'frozen_protocol.json',{'frozen_at':now(),'prior_run':str(PREVIOUS),
        'baseline_queries':5,'baseline_seed':None,'historical20_seed':42,'never_mix_cohorts':True,
        'primary_case':QID,'case_priority':'Lothair first; remaining four only if no factually verified Lothair pair before scoring',
        'focus':'relational role binding: Lothair as parent versus target query about his parent; spouse relation as ordinary related control',
        'selection_basis':'existing source anchors and Synthetic role-binding evidence; not recall changes',
        'max_executed_real_cases':1,'conditions':['A_clean','B_normal','C_contrast'],'max_added_documents_per_condition':1,
        'bounded_material_check':'one pass through six existing GPT-4o-mini OpenIE datasets; at most 12 local source candidates and 6 public source pages; no retrieval feedback',
        'document_policy':'exact cached ordinary text where verified; otherwise one source-backed factual summary frozen once; no gold answer/object targeting',
        'matching':'one short document, same language and blank-title convention; aim length ratio <=2 and comparable named entities; disclose unmatchable facts, lengths, similarity',
        'cache_policy':read_json(PREVIOUS/'cache_consistency_audit.json')['policy'],
        'cache_registry_sha256':sha256(out/'frozen_response_registry.json'),
        'models':{'llm':'gpt-4o-mini','embedding':'nvidia/NV-Embed-v2','llm_seed':None,'temperature':0},
        'parameters':{'linking_top_k':5,'retrieval_top_k':200,'damping':0.5,'passage_node_weight':0.05,'qa_top_k':5},
        'native_index':'original HippoRAG.index over clean+one addition with independent stores, all arms use same fresh-build path',
        'local_model_encoding_budget':'at most two frozen document passages, their missing entities/facts; reuse exact five query vector pairs',
        'online_policy':'no automatic batch API; save exact missing requests before any optional single request; default offline only',
        'qa':False,'background':False,'core_mutations':False,'tolerance':1e-12,
        'go_requires':['new native degradation','factually correct nonduplicate additions','source/graph linkage','independent controlled structural effect','extra effect versus Dense','no factual tampering/duplicate/cache artifact'],
        'inconclusive':'missing materials, exact model outputs, or unfinished causal controls; do not call absence of evidence a negative result',
        'no_go':'completed native comparisons and controls explain changes without relation-binding failure or show compensation',
        'no_search_after_outcomes':True})
    write_json(out/'status.json',{'status':'prepared','api_calls':0,'real_additions_executed':0})
    logging.info('Prepared %s',out)

if __name__=='__main__':main()
