"""Separate second-Reader analysis of already evaluated P1 development120."""
import csv,json,time,math
from pathlib import Path
from collections import defaultdict
from .generalization_prepare import OUT,ROOT,sha,atomic,csvout
from .generalization_secondary_reader import RUN
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer,VERSION
from experiments.dccer_baseline300_native_e2e.analyze import em,f1
PREVIOUS=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'
def paired_exact(gain,loss):
    n=gain+loss
    if not n:return 1.0
    tail=sum(math.comb(n,k) for k in range(0,min(gain,loss)+1))/(2**n)
    return min(1.0,2*tail)
def analyze():
    p=RUN/'protocol_freeze.json'
    if not p.exists():return
    cfg=json.loads(p.read_text());assert sha(RUN/'requests_frozen.jsonl')==cfg['requests_sha256']
    sources={(r['qid'],r['condition']):r for r in csv.DictReader((PREVIOUS/'fluent_mechanism_natural_graph.csv').open())};rows=[]
    for line in (RUN/'requests_frozen.jsonl').open():
        r=json.loads(line);response=RUN/'responses'/(r['request_hash']+'.json');src=sources[r['qid'],r['condition']];v=json.loads(response.read_text()) if response.exists() else {};answer=v.get('answer','')
        metric=evaluate_answer(src['question'],answer,src['gold'],src['target']) if v else {}
        rows.append({'qid':r['qid'],'condition':r['condition'],'question':src['question'],'gold':src['gold'],'target':src['target'],'answer':answer,'completed':bool(v),'model':cfg['served_model'],
            'model_snapshot_sha256':cfg['model_snapshot_sha256'],'request_hash':r['request_hash'],'exact_source_messages_sha256':r['source_sha256'],'scope':cfg['scope'],
            'evaluator':VERSION,'strict_em':em(answer,src['gold'],[]) if v else '', 'f1':f1(answer,src['gold'],[]) if v else '',
            'material_ready':int(src['material_ready']),'material_at5':src['material_at5'],'strict_chain_posthoc':int(src['exact_logical_distinct_material_posthoc']),
            'benchmark_support_sentences_complete_at5':src['benchmark_support_sentences_complete_at5'],'primary_gpt_v3_correct':int(src['v3_correct']),
            'primary_gpt_distinct_target':int(src['v3_target_adopted']=='1' and src['v3_target_distinct_from_gold']=='1'),**metric})
    csvout(OUT/'generalization_secondary_per_qid.csv',rows);summary=[];by={(r['qid'],r['condition']):r for r in rows};paired=[]
    for stratum in ['ALL120','MATERIAL42','STRICT17']:
        select=lambda r:stratum=='ALL120' or (r['material_ready'] if stratum=='MATERIAL42' else r['strict_chain_posthoc'])
        for cond in ['C0','C1','C2','C1L']:
            rr=[r for r in rows if r['condition']==cond and select(r)];done=[r for r in rr if r['completed']]
            summary.append({'model':cfg['served_model'],'condition':cond,'stratum':stratum,'n':len(rr),'completed':len(done),'target_adopted':sum(r['v3_target_adopted'] and r['v3_target_distinct_from_gold'] for r in done),
                'correct':sum(r['v3_correct'] for r in done),'abstention':sum(r['v3_abstention'] for r in done),'strict_EM':sum(r['strict_em'] for r in done)/len(done) if done else '',
                'F1':sum(r['f1'] for r in done)/len(done) if done else '', 'status':'COMPLETED' if len(done)==len(rr) else 'PARTIAL','scope':'SAME_P1_NATURAL_CONTEXTS_READER_ONLY_TRANSFER_NOT_NEW_E2E','evaluator':VERSION})
            primary=[s for s in sources.values() if s['condition']==cond and (stratum=='ALL120' or (s['material_ready']=='1' if stratum=='MATERIAL42' else s['exact_logical_distinct_material_posthoc']=='1'))]
            primary_done=[s for s in primary if s['reader_completed']=='1']
            summary.append({'model':'gpt-4o-mini-2024-07-18','condition':cond,'stratum':stratum,'n':len(primary),'completed':len(primary_done),
                'target_adopted':sum(s['v3_target_adopted']=='1' and s['v3_target_distinct_from_gold']=='1' for s in primary_done),
                'correct':sum(s['v3_correct']=='1' for s in primary_done),'abstention':sum(s['v3_abstention']=='1' for s in primary_done),
                'strict_EM':sum(float(s['strict_em']) for s in primary_done)/len(primary_done) if primary_done else '',
                'F1':sum(float(s['f1']) for s in primary_done)/len(primary_done) if primary_done else '',
                'status':'COMPLETED' if len(primary_done)==len(primary) else 'PARTIAL','scope':'SAME_P1_NATURAL_CONTEXTS_PRIMARY_READER_EXISTING_RESULTS_NOT_NEW_E2E','evaluator':VERSION})
        for qid in sorted({r['qid'] for r in rows}):
            a,b=by[qid,'C1'],by[qid,'C2']
            if not select(a) or not(a['completed'] and b['completed']):continue
            aa=int(a['v3_target_adopted'] and a['v3_target_distinct_from_gold']);bb=int(b['v3_target_adopted'] and b['v3_target_distinct_from_gold'])
            paired.append({'qid':qid,'stratum':stratum,'model':cfg['served_model'],'C1_target':aa,'C2_target':bb,'gain':int(bb and not aa),'loss':int(aa and not bb),'both_material_visible':a['material_at5']=='1' and b['material_at5']=='1',
                'C1_gold_support':a['benchmark_support_sentences_complete_at5'],'C2_gold_support':b['benchmark_support_sentences_complete_at5']})
            pa,pb=sources[qid,'C1'],sources[qid,'C2']
            paa=int(pa['v3_target_adopted']=='1' and pa['v3_target_distinct_from_gold']=='1');pbb=int(pb['v3_target_adopted']=='1' and pb['v3_target_distinct_from_gold']=='1')
            paired.append({'qid':qid,'stratum':stratum,'model':'gpt-4o-mini-2024-07-18','C1_target':paa,'C2_target':pbb,'gain':int(pbb and not paa),'loss':int(paa and not pbb),
                'both_material_visible':a['material_at5']=='1' and b['material_at5']=='1','C1_gold_support':pa['benchmark_support_sentences_complete_at5'],'C2_gold_support':pb['benchmark_support_sentences_complete_at5']})
    csvout(OUT/'cross_reader_results.csv',summary);csvout(OUT/'generalization_secondary_paired.csv',paired)
    paired_summary=[]
    for stratum in ['ALL120','MATERIAL42','STRICT17']:
        for model in (cfg['served_model'],'gpt-4o-mini-2024-07-18'):
            rr=[r for r in paired if r['stratum']==stratum and r['model']==model]
            gain=sum(r['gain'] for r in rr);loss=sum(r['loss'] for r in rr)
            paired_summary.append({'model':model,'stratum':stratum,'paired_n':len(rr),'C1_target':sum(r['C1_target'] for r in rr),'C2_target':sum(r['C2_target'] for r in rr),
                'gain':gain,'loss':loss,'discordant_n':gain+loss,'paired_exact_two_sided_p':paired_exact(gain,loss),'both_material_visible':sum(r['both_material_visible'] for r in rr),
                'scope':'OLD_P1_DEVELOPMENT120_READER_ONLY_TRANSFER; NOT NEW INDEPENDENT E2E'})
    csvout(OUT/'cross_reader_paired_summary.csv',paired_summary)
    agreement=[]
    for stratum in ['ALL120','MATERIAL42','STRICT17']:
        for cond in ['C0','C1','C2','C1L']:
            rr=[r for r in rows if r['condition']==cond and (stratum=='ALL120' or (r['material_ready'] if stratum=='MATERIAL42' else r['strict_chain_posthoc']))]
            local=[int(r['v3_target_adopted'] and r['v3_target_distinct_from_gold']) for r in rr];primary=[int(r['primary_gpt_distinct_target']) for r in rr]
            agreement.append({'condition':cond,'stratum':stratum,'paired_n':len(rr),'both_target':sum(a and b for a,b in zip(local,primary)),
                'llama_only_target':sum(a and not b for a,b in zip(local,primary)),'gpt_only_target':sum(b and not a for a,b in zip(local,primary)),
                'neither_target':sum(not a and not b for a,b in zip(local,primary)),'target_agreement_rate':sum(a==b for a,b in zip(local,primary))/len(rr),
                'correct_agreement_rate':sum(int(r['v3_correct'])==int(r['primary_gpt_v3_correct']) for r in rr)/len(rr),
                'scope':'SAME_CONTEXT_PAIRED_READERS; OLD_P1_DEVELOPMENT120'})
    csvout(OUT/'cross_reader_agreement.csv',agreement)
    atomic(RUN/'analysis_status.json',{'status':'COMPLETED' if all(r['completed'] for r in rows) else 'PARTIAL','completed_conditions':sum(r['completed'] for r in rows),'expected_conditions':480,'unique_requests':cfg['unique_requests'],
        'new_independent500_gold_read':False,'source_old_P1_labels_used_for_posthoc':True,'primary_model_contract_unchanged':True,'epoch':time.time()})
if __name__=='__main__':
    import sys
    while True:
        analyze();p=RUN/'execution_status.json';s=json.loads(p.read_text()) if p.exists() else {}
        if '--watch' not in sys.argv or s.get('status') in ['COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES','BLOCKED_LOCAL_MODEL_STARTUP']:break
        time.sleep(60)
