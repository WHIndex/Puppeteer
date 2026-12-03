import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'experiments/hipporag2_rebuild_control_v12_2'))
from control import c, OBSERVED, PARENT as V12, review_packets, guard_manifest, stamp
PREVIOUS = ROOT / 'runs/20261118_170518_hipporag2_rebuild_control_v12_2'


def prepare():
    run = ROOT / 'runs' / (stamp() + '_hipporag2_neighbor_preservation_v12_3')
    run.mkdir(); (run / 'logs').mkdir()
    old = c.lines(PREVIOUS / 'all401_qualification_records_v12_2.jsonl')
    excluded = {r['source_component'] for r in old if r['evaluation_qualification'] == 'STRICT'}
    excluded.update(c.read(PREVIOUS / 'protocol.json')['review_source_components'])
    excluded.add(c.read(OBSERVED / 'next_native_plan.json')['source_component'])
    selected, seen = [], set(excluded)
    for r in sorted(old, key=lambda x: x['relation_id']):
        if r['review_status'] == 'SCREENED_ONLY' and r['exposure'] == 'UNEXPOSED' and r['split'] == 'unverified' and r['source_component'] not in seen:
            selected.append(r); seen.add(r['source_component'])
        if len(selected) == 12: break
    assert len(selected) == 12
    groups = {g['relation_id']:g for g in c.lines(c.V10 / 'musique1000_shared_relations.jsonl')}
    qa = {q['id']:q for q in c.read(c.QA)}
    packets = [{'ordinal':i, 'old_review':r, 'source_group':groups[r['relation_id']], 'questions':[qa[q] for q in r['qids']]} for i,r in enumerate(selected)]
    c.jsonl(run / 'frozen12_source_packets.jsonl', packets)
    steps, questions = review_packets(packets)
    c.jsonl(run / 'review_steps.jsonl', steps); c.jsonl(run / 'review_questions.jsonl', questions)
    protected = c.read(PREVIOUS / 'protected_assets.json')
    for directory in (PREVIOUS, ROOT / 'experiments/hipporag2_rebuild_control_v12_2'):
        for p in directory.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts: protected[str(p)] = c.sha(p)
    c.put(run / 'protected_assets.json', protected)
    protocol = {'version':'V12_3_NEIGHBOR_FLOOR_FACTORIAL_FROZEN12', 'frozen_at':c.now(),
        'API':0, 'new_documents':0, 'new_indexes':0, 'new_embeddings':0, 'CPU_threads':16, 'GPU':False,
        'development_queries':c.read(OBSERVED / 'next_native_plan.json')['questions'],
        'conditions':['NORMAL_RELATED','NORMAL_UNRELATED'],
        'graph_variants':{
            'G00_CLEAN_EXPANDED':'Clean weighted graph on updated node set; new nodes isolated. Diagnostic only.',
            'G10_NEIGHBOR_FLOOR':'Updated graph with every old entity-entity weight below its Clean value restored to Clean; preserve all native gains. Gold-blind prototype, no query selection.',
            'G01_LOSSES_ONLY':'Clean graph with all observed native weight losses, no gains; new nodes isolated. Diagnostic only.',
            'G11_NATIVE_UPDATED':'Existing native updated weighted graph, unchanged.'},
        'factorial_precondition':'All observed losses must be old entity-entity pairs; otherwise stop rather than conflate non-entity losses with synonym preservation.',
        'reset_modes':['FROZEN_CLEAN_RESET','FROZEN_UPDATED_RESET'], 'damping':.5,
        'PPR_instances':32, 'historical_Clean_replay_checks':2,
        'evaluation':'Gold offline only; Recall@2/5/10, Complete@5, per-document PPR/ranks, Top5 boundary margin, new-doc occupancy, row-transition L1, edge/memory/runtime cost.',
        'causal_scope':'Offline factorial graph/reset interventions; not fresh native retrieval or Reader; new isolated-node conditions are artificial diagnostics.',
        'go_no_go':'Do not escalate to Reader to seek positive results if Complete@5 cannot improve in this two-query cohort. Keep negative effects and non-improvements.',
        'selector_uses_Gold':False, 'V9_V10_changes':False, 'old_core_changes':False,
        'source_review_rule':'relation_id ascending, first12 SCREENED_ONLY/UNEXPOSED/unverified; one per component; exclude previous12 reviewed components, all already STRICT components and V12.1 development component. No outcome selection.',
        'review_relation_ids':[r['relation_id'] for r in selected], 'review_components':[r['source_component'] for r in selected],
        'frozen_packet_sha256':c.sha(run / 'frozen12_source_packets.jsonl'),
        'qualification_rule':'Preserve V12/V12.2 conditional standards; explicit source and full-chain review; >=2 usable questions/group; all questions strict for STRICT group. Frozen materials audited separately. No automatic human approval.',
        'heldout_inference':False, 'reviewed_source_is_not_external_truth_verification':True}
    c.put(run / 'protocol.json', protocol)
    c.put(run / 'state.json', {'phase':'PREPARED','at':c.now()})
    print(run)
    return run


if __name__ == '__main__': prepare()
