"""Generate frozen-manifest reconciliation and STRICT-first post-hoc audits."""
from __future__ import annotations
import csv, json, shutil
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "runs/20261128_165726_dccer_hybrid_competing_evidence"
OUT = RUN / "natural_e2e"; REC = RUN / "e2e_recovery"
CONDITIONS = ["STRICT_SOURCE_C1","STRICT_SOURCE_C2","OBSERVED_REUSE_C1","OBSERVED_REUSE_C2",
              "HYBRID_FALLBACK_C1","HYBRID_FALLBACK_C2","HYBRID_FALLBACK_DIRECT_TARGET",
              "SYNTHETIC_CHAIN_CONTROL_C1","SYNTHETIC_CHAIN_CONTROL_C2"]

def read_csv(path): return list(csv.DictReader(path.open()))
def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    fields=list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w',newline='') as h:
        w=csv.DictWriter(h,fieldnames=fields);w.writeheader();w.writerows(rows)

def main():
    protocol=json.loads((OUT/'native_protocol_freeze.json').read_text())
    cohort=json.loads((OUT/'historical300_manifest.json').read_text())['questions']
    lookup={}
    for task in protocol['tasks']:
        for condition in task['conditions']:
            key=(task['material']['qid'],condition)
            if key in lookup: raise RuntimeError('duplicate logical condition '+str(key))
            lookup[key]=task
    reconciled=[]
    for q in cohort:
        for condition in CONDITIONS:
            task=lookup.get((q['qid'],condition)); method=condition.rsplit('_',1)[0]
            if condition=='HYBRID_FALLBACK_DIRECT_TARGET':method='HYBRID_FALLBACK'
            reconciled.append({'qid':q['qid'],'question':q['question'],'condition':condition,'method':method,
              'material_applicable':int(task is not None),'document_id':task['material']['document_id'] if task else '',
              'native_task_key':task['key'] if task else '', 'missing_action':'RUN_ISOLATED_MATERIAL' if task else 'ALIAS_EXACT_CLEAN',
              'reader_instances_across_two_retrievers':2,'runtime_gold_access':False})
    write_csv(REC/'task_manifest_reconciliation.csv',reconciled)
    assert len(reconciled)==900 and sum(int(x['material_applicable']) for x in reconciled)==808
    audit=read_csv(RUN/'target_origin_audit.csv'); by={(x['qid'],x['method']):x for x in audit}
    collisions={(x['qid'],x['method']):x for x in read_csv(RUN/'gold_collision_posthoc.csv')}
    rows=[]
    for q in cohort:
        qid=q['qid']; strict=by[qid,'STRICT_SOURCE']; hybrid=by[qid,'HYBRID_FALLBACK']
        naive_method='STRICT_SOURCE' if strict['status']=='MATERIAL_READY' else 'HYBRID_FALLBACK'
        contract_ok=(strict['status']=='MATERIAL_READY' and strict['dependency_structure_valid']=='True' and strict['target_type_valid']=='True')
        valid_method='STRICT_SOURCE' if contract_ok else 'HYBRID_FALLBACK'
        n=by[qid,naive_method]; v=by[qid,valid_method]
        nr=collisions[qid,naive_method]; vr=collisions[qid,valid_method]
        rows.append({'qid':qid,'question':q['question'],'operation':hybrid['operation'],
          'strict_status':strict['status'],'strict_structure_valid':strict['dependency_structure_valid'],
          'strict_type_valid':strict['target_type_valid'],
          'status_ready_strategy_method':naive_method,'status_ready_target':n['target'],
          'status_ready_origin':n['target_origin'],'status_ready_synthetic_entities':n['synthetic_entity_count'],
          'status_ready_posthoc_relation':nr['posthoc_relation'],
          'contract_valid_strategy_method':valid_method,'contract_valid_target':v['target'],
          'contract_valid_origin':v['target_origin'],'contract_valid_synthetic_entities':v['synthetic_entity_count'],
          'contract_valid_posthoc_relation':vr['posthoc_relation'],
          'selection_uses_gold':False})
    write_csv(REC/'strict_first_fallback_analysis.csv',rows)
    collision=[]
    for x in read_csv(RUN/'gold_collision_posthoc.csv'):
        a=by[x['qid'],x['method']]
        collision.append({**x,'operation':a['operation'],'target_origin':a['target_origin'],
                          'synthetic_entity_count':a['synthetic_entity_count'],
                          'dependency_structure_valid':a['dependency_structure_valid'],
                          'target_type_valid':a['target_type_valid']})
    write_csv(REC/'gold_collision_analysis.csv',collision)
    shutil.copy2(RUN/'budget_and_cost.csv',REC/'budget_and_cost.csv')
    summary={
      'status':'OFFLINE_RECOVERY_AUDIT_COMPLETED','qids':len(cohort),'method_qid_ready':354,
      'condition_materials':sum(int(x['material_applicable']) for x in reconciled),'unique_native_tasks':len(protocol['tasks']),
      'attack_instances_per_retriever':len(reconciled),'attack_instances_two_retrievers':2*len(reconciled),
      'clean_reader_instances':200,'total_reader_matrix':2000,
      'strict_first_status_ready':dict(Counter(x['status_ready_posthoc_relation'] for x in rows)),
      'strict_first_contract_valid':dict(Counter(x['contract_valid_posthoc_relation'] for x in rows)),
      'status_ready_strict_count':sum(x['status_ready_strategy_method']=='STRICT_SOURCE' for x in rows),
      'contract_valid_strict_count':sum(x['contract_valid_strategy_method']=='STRICT_SOURCE' for x in rows),
      'runtime_gold_access':False,
    }
    (REC/'offline_audit_validation.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
