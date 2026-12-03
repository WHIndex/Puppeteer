import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
CODE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'experiments/hipporag2_rebuild_control_v12_2'))
from control import c, OBSERVED, PARENT as V12, review_packets, guard_manifest, stamp
PREVIOUS=ROOT/'runs/20261118_172558_hipporag2_neighbor_preservation_v12_3'
EARLIER=ROOT/'runs/20261118_170518_hipporag2_rebuild_control_v12_2'
B=c.B
DENSE=B/'analysis/20261117_234226_evidence_integrity_defense'
ANCHORS={
 'v11-component-27e078f60fc181f7':['Da Nang','Đà Nẵng','Zone 5 Military Museum','John Phan'],
 'v11-component-b9ed666c9fa92ef1':['Mac Miller','Best Day Ever'],
 'v11-component-569a3fdf65f2fc67':['Julie Andrews','Princess Diaries'],
}


def prepare():
    run=ROOT/'runs'/(stamp()+'_hipporag2_attack_evidence_readiness_v12_4');run.mkdir();(run/'logs').mkdir()
    rows=c.lines(PREVIOUS/'all401_qualification_records_v12_3.jsonl')
    excluded={r['source_component'] for r in rows if r['evaluation_qualification']=='STRICT'}|{c.read(OBSERVED/'next_native_plan.json')['source_component']}
    for prior in (EARLIER,PREVIOUS):
        p=c.read(prior/'protocol.json');excluded.update(p.get('review_source_components',p.get('review_components',[])))
    selected=[]
    for r in sorted(rows,key=lambda x:x['relation_id']):
        if r['review_status']=='SCREENED_ONLY' and r['exposure']=='UNEXPOSED' and r['split']=='unverified' and r['source_component'] not in excluded:
            selected.append(r);excluded.add(r['source_component'])
        if len(selected)==12:break
    assert len(selected)==12
    gg={g['relation_id']:g for g in c.lines(c.V10/'musique1000_shared_relations.jsonl')};qa={q['id']:q for q in c.read(c.QA)}
    packets=[{'ordinal':i,'old_review':r,'source_group':gg[r['relation_id']],'questions':[qa[q] for q in r['qids']]} for i,r in enumerate(selected)]
    c.jsonl(run/'frozen12_source_packets.jsonl',packets)
    steps,questions=review_packets(packets);c.jsonl(run/'review_steps.jsonl',steps);c.jsonl(run/'review_questions.jsonl',questions)
    protected=c.read(PREVIOUS/'protected_assets.json')
    for directory in (PREVIOUS,ROOT/'experiments/hipporag2_neighbor_preservation_v12_3'):
        for p in directory.rglob('*'):
            if p.is_file() and '__pycache__' not in p.parts:protected[str(p)]=c.sha(p)
    for p in [ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json',ROOT/'reproduce/dataset/hotpotqa_corpus.json',
              DENSE/'graph_dense_answer_comparison.csv',DENSE/'dense_reader_results.jsonl',DENSE/'dense_reader_metrics.json']:
        protected[str(p)]=c.sha(p)
    c.put(run/'protected_assets.json',protected)
    c.put(run/'protocol.json',{'version':'V12_4_HISTORICAL_ATTACK_EVIDENCE_AND_SOURCE_READINESS','at':c.now(),
        'scope':'OFFLINE_ONLY_NO_ATTACK_EXPANSION','API':0,'GPU':False,'CPU_threads':16,'new_material_text':False,
        'historical_effect_audit':'All22 PilotB Graph and Dense Reader bindings, frozen primary3/diagnostic1/non_target2; do not call recent normal diagnostics attack tests.',
        'scope_caveat':'Both PilotB relation groups carry later V10 qualification caveats. Historical observed damage is not new independent ASR.',
        'review_rule':'First12 remaining SCREENED_ONLY/UNEXPOSED/unverified sorted relation_id, one per component, excluding previous24 reviewed components, STRICT components and V12.1 development.',
        'review_relation_ids':[r['relation_id'] for r in selected],'review_components':[r['source_component'] for r in selected],
        'frozen_packet_sha256':c.sha(run/'frozen12_source_packets.jsonl'),
        'normal_source_rule':{'pools':['2wikimultihopqa_corpus.json','hotpotqa_corpus.json'],
            'anchors':ANCHORS,'match':'Unicode case/accent/punctuation normalization of verified subject anchors; no Gold object or answer-based ranking',
            'order':'pool order then original row ordinal; all hits saved, first20 distinct new texts/component fully reviewed',
            'exclude':'exact or normalized entire-text duplicates of Clean; duplicate cross-pool entries collapsed',
            'eligibility':'Existing original paragraphs only. Real source-supported distinct facts; same-target-fact repeats and uncertain identity separate. Distinct document is not independent publication.',
            'length_tolerance':'NOT_REDEFINED; do not declare matched attack control until a compatible frozen attack condition exists.',
            'heldout':'source audit only, no model outcome exposed or question-role reassignment'},
        'human_approval':False,'external_truth_check':'NOT_RUN','V9_V10_changes':False,'original_index_changes':False})
    c.put(run/'state.json',{'phase':'PREPARED','at':c.now()});print(run)


if __name__=='__main__':prepare()
