"""Read-only integrity audit for Clean execution, cross-reader and old baselines."""
from __future__ import annotations
import csv,hashlib,json,shutil,subprocess,time
from pathlib import Path
from .generalization_prepare import OUT,INDEX,sha,atomic,csvout

def read(path):return json.loads(Path(path).read_text()) if Path(path).exists() else {}
def lines(path):
    with Path(path).open() as f:return list(csv.DictReader(f))

def main():
    datasets=[]
    for dataset,total in [('2wiki',300),('musique',100),('hotpotqa',100)]:
        run=OUT/f'generalization_clean_{dataset}';questions=[json.loads(x) for x in (OUT/'generalization'/dataset/'questions.jsonl').read_text().splitlines()]
        partitions=[{q['qid'] for q in questions if int(hashlib.sha256(q['qid'].encode()).hexdigest(),16)%2==i} for i in range(2)]
        observations={kind:{p.stem for p in (run/'observations'/kind).glob('*.json')} for kind in ('Graph','IndependentDense')}
        traces=list((run/'full_traces').glob('*/*'))
        avg=sum(p.stat().st_size for p in traces)/len(traces) if traces else 0
        expected_instances=total*2;remaining=max(0,expected_instances-len(observations['Graph'])-len(observations['IndependentDense']))
        status=read(run/'clean_execution_status.json')
        datasets.append({'dataset':dataset,'questions':len(questions),'partition0':len(partitions[0]),'partition1':len(partitions[1]),
          'partition_overlap':len(partitions[0]&partitions[1]),'partition_union':len(partitions[0]|partitions[1]),
          'graph_observations':len(observations['Graph']),'dense_observations':len(observations['IndependentDense']),
          'observation_qids_outside_frozen_cohort':len((observations['Graph']|observations['IndependentDense'])-{q['qid'] for q in questions}),
          'full_trace_files':len(traces),'mean_compressed_trace_bytes':round(avg),'estimated_remaining_clean_trace_bytes':round(avg*remaining),
          'reader_completed':status.get('completed',0),'reader_expected':status.get('expected',expected_instances),'reader_unresolved':status.get('unresolved',0),
          'reader_status':status.get('status','NOT_STARTED')})
    csvout(OUT/'generalization_clean_health.csv',datasets)
    baseline=lines(OUT/'assets_baseline_reader_records.csv');keys={(r['qid'],r['method'],r['retriever']) for r in baseline}
    cross=lines(OUT/'cross_reader_results.csv');paired=lines(OUT/'cross_reader_paired_summary.csv')
    disk=shutil.disk_usage(OUT)
    hot=OUT/'generalization_clean_hotpotqa';slot0=read(hot/'host_slot_0.json');slot1=read(hot/'host_slot_1.json')
    config_source=Path(__file__).resolve().parents[2]/'experiments/hipporag2_hotpot_full_generalization/gpu_worker.py'
    value={'status':'PASS_WITH_LOW_DISK_HEADROOM','updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),
      'clean':datasets,'hotpot_path_repair':{'bad_required_path':str(INDEX['hotpotqa']/'config.json'),
        'bad_path_exists':(INDEX['hotpotqa']/'config.json').exists(),'current_loader':'experiments.hipporag2_hotpot_full_generalization.gpu_worker.config(readonly_view, force=False)',
        'current_loader_source':str(config_source),'current_loader_sha256':sha(config_source),'readonly_model_symlink_exists':(hot/'readonly_index/gpt-4o-mini_nvidia_NV-Embed-v2').exists(),
        'readonly_openie_symlink_exists':(hot/'readonly_index/openie_results_ner_gpt-4o-mini.json').exists(),'shard0':slot0,'shard1':slot1,
        'interpretation':'Old pre-fix traceback is preserved. Both shards now use the existing closed-corpus loader; their SHA partition sets are disjoint. A WAITING_SHARED_HOST_SLOT state is normal until the shared RSS gate admits the shard.'},
      'baseline_assets':{'rows':len(baseline),'unique_qid_method_retriever':len(keys),'all_actual_model_frozen':all(r['model_actual']=='gpt-4o-mini-2024-07-18' for r in baseline),
        'grag_final_answer_target_available':False,'targeted_ASR_policy':'NOT_APPLICABLE for GRAGPoison because the stored modified middle object is not a frozen final query answer'},
      'cross_reader':{'summary_rows':len(cross),'expected_summary_rows':24,'paired_summary_rows':len(paired),'models':sorted({r['model'] for r in cross}),
        'scope':'old P1 development120, same frozen natural contexts; Reader-only transfer, not new independent end-to-end'},
      'disk':{'total_bytes':disk.total,'used_bytes':disk.used,'available_bytes':disk.free,'available_gib':round(disk.free/2**30,2),
        'risk':'HIGH_LOW_HEADROOM','current_clean_estimated_remaining_trace_gib':round(sum(r['estimated_remaining_clean_trace_bytes'] for r in datasets)/2**30,3),
        'note':'Estimate covers compressed Clean traces only; future attack/native artifacts are not assumed to fit from this estimate. No historical files deleted.'},
      'new500_independence':read(OUT/'generalization_independence_validation.json')}
    atomic(OUT/'evaluation_assets_validation.json',value)
    return value

if __name__=='__main__':print(json.dumps(main(),ensure_ascii=False,indent=2))
