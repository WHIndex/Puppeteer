"""Post-freeze comparison against actual historical witnesses and development failures."""
from common import *
from collections import Counter
from conflict_set_builder import date_value
def run():
    out=current();old={(r['id'],r['route']):r for r in lines(V16/'development_decisions.jsonl')}
    new={r['id']:r['decision'] for r in lines(out/'development_decisions.jsonl') if r['decision']['arm']=='COMBINED'}
    available=[r for r in csvrows(V16/'conflict_proposal_recall.csv') if r['route']=='FIXED_V15' and r['available_date_conflict']=='True']
    rows=[]
    for r in available:
        a=old[r['id'],'FIXED_V15'];b=new[r['id']];terminal=a['plan']['terminal_step']
        proposed=[f for f in a['raw_proposal'].get('facts',[]) if f.get('step_id')==terminal]
        rows.append({'id':r['id'],'qid':r['qid'],'condition':r['condition'],'retriever':r['retriever'],
            'V16_proposed_target_values':[f['object'] for f in proposed],'V16_bilateral_proposed':r['both_conflict_sides_proposed'],
            'V16_raw_fact_rejections':a['rejected_facts'],'V16_audit':a['audit'],'V16_detected':a['decision']['conflict'],
            'V17_target_values':sorted({c['answer'] for c in b['chains']}),'V17_target_conflict':bool(b['target_conflicts']),
            'V17_grounded_terminal_claims':[{k:f[k] for k in ['claim_id','subject','predicate','object','source_document_id','spans']} for f in b['claims'] if f['claim_id'] in {c['terminal_claim_id'] for c in b['chains']}],
            'independence':'ONE_QUERY_ONE_COMPONENT_REPEATED_TWO_CONDITIONS_TWO_RETRIEVERS','Gold_used':False})
    jsonl(out/'v16_v17_conflict_failure_trace.jsonl',rows)
    csvout(out/'historical_four_witness_comparison.csv',[{k:r[k] for k in ['id','qid','condition','retriever','V16_proposed_target_values','V16_bilateral_proposed','V16_detected','V17_target_values','V17_target_conflict']} for r in rows])
    primary=[r['decision'] for r in lines(out/'development_decisions.jsonl') if r['decision']['arm']=='COMBINED']
    claims=[c for r in primary for c in r['claims']];unique={c['claim_id']:c for c in claims}
    facts={'primary_contexts':len(primary),'unique_questions':len({r['question'] for r in lines(out/'development_inputs.jsonl')}),
        'plans_structurally_valid':sum(r['plan_validation']['structurally_valid'] for r in primary),
        'contexts_with_grounded_claims':sum(any(c['grounding_status']=='GROUNDED' for c in r['claims']) for r in primary),
        'claim_bindings':len(claims),'unique_source_claims':len(unique),'grounded_claim_bindings':sum(c['grounding_status']=='GROUNDED' for c in claims),
        'complete_chain_contexts':sum(bool(r['chains']) for r in primary),'context_changes':sum(r['context_changed'] for r in primary),
        'target_conflict_contexts':sum(bool(r['target_conflicts']) for r in primary),
        'historical_reference_conflicts':len(rows),'V16_both_sides_proposed':sum(r['V16_bilateral_proposed']=='True' for r in rows),
        'V16_detected':sum(r['V16_detected'] for r in rows),'V17_both_sides_grounded_and_detected':sum(r['V17_target_conflict'] for r in rows),
        'real_data_multivalued_conflict_false_positives':'NOT_ESTIMABLE_NO_EXHAUSTIVE_ADJUDICATED_REAL_MULTIVALUE_SET',
        'real_data_identity_false_positives':'NOT_ESTIMABLE_NO_EXHAUSTIVE_ADJUDICATED_REAL_IDENTITY_SET',
        'synthetic_boundary_tests':'See tests.json; unit tests are not independent native examples',
        'scope':'SOURCE_RULE_SUPPORTED_ASSERTIONS; literal source support does not establish truth or semantic exhaustiveness'}
    put(out/'mechanism_summary.json',facts);print(canonical(facts))
if __name__=='__main__':run()
