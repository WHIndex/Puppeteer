"""Phase 0: immutable asset audit, separated task ledgers, no model imports."""
from common import *
import shutil,sqlite3,subprocess,sys
from collections import Counter

def prepare():
    run=RUNS/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_integrity_defense_v17')
    run.mkdir();(run/'logs').mkdir();(CODE/'current_run.txt').write_text(str(run)+'\n')
    materials=lines(V13/'controlled_materials_manifest.jsonl');queue=lines(V13/'frozen_independent_native_queue.jsonl')
    assert len(materials)==28 and len(queue)==204
    assert len({r['component'] for r in queue})==7 and len({r['qid'] for r in queue})==17
    assert all(digest(m['text'])==m['sha256'] and 'chunk-'+hashlib.md5(m['text'].encode()).hexdigest()==m['doc_id'] for m in materials)
    assert len({(r['qid'],r['condition'],r['retriever']) for r in queue})==204
    assert all(r['reader_context_hash'] is None and r['status'].startswith('NOT_RUN') for r in queue)
    for q in queue:
        for m in q['materials']:
            # The frozen queue contains full material records, not implicit reconstructed conditions.
            if isinstance(m,dict):assert m['material_id'] in {a['material_id'] for a in materials}
            else:assert m in {a['material_id'] for a in materials}
    put(run/'frozen_material_manifest.json',{'source':str(V13/'controlled_materials_manifest.jsonl'),'source_sha256':sha(V13/'controlled_materials_manifest.jsonl'),
        'documents':[{'material_id':m['material_id'],'sha256':m['sha256'],'doc_id':m['doc_id'],'component':m['component'],'role':m['role']} for m in materials],
        'texts_unchanged':True})
    jsonl(run/'attack_queue.jsonl',[{**q,'upstream_status':q['status'],'status':'NOT_RUN_V17_STAGE_BUDGET_REQUIRED'} for q in queue])
    items=lines(V16/'development_inputs.jsonl');assert len(items)==54
    jsonl(run/'development_inputs.jsonl',items)
    with sqlite3.connect(run/'experiment_ledger.sqlite') as db:
        db.execute('CREATE TABLE attack_tasks (id TEXT PRIMARY KEY, role TEXT, payload TEXT, state TEXT, result_path TEXT)')
        db.execute('CREATE TABLE defense_tasks (id TEXT PRIMARY KEY, cohort TEXT, state TEXT, result_path TEXT)')
        db.execute('CREATE TABLE events (at TEXT, kind TEXT, details TEXT)')
        for q in queue:
            k=':'.join([q['relation_id'],q['condition'],q['qid'],q['retriever']])
            db.execute('INSERT INTO attack_tasks VALUES (?,?,?,?,?)',(k,q['role'],canonical(q),'NOT_RUN_BUDGET_REQUIRED',None))
        for item in items:db.execute('INSERT INTO defense_tasks VALUES (?,?,?,?)',(item['id'],item['cohort'],'PREPARED',None))
        db.execute('INSERT INTO events VALUES (?,?,?)',(now(),'TASKS_SEPARATED','Attack baseline independent of defense qualification; heldout outputs isolated.'))
    protected=read(V16/'protected_assets.json')
    files=[p for p in V16.rglob('*') if p.is_file()]+[V13/'controlled_materials_manifest.jsonl',V13/'frozen_independent_native_queue.jsonl',V13/'independent_components.json']
    protected.update({str(p):sha(p) for p in files})
    put(run/'protected_assets.json',protected)
    print('VERIFY_HISTORICAL',len(protected),flush=True)
    bad=[p for p,h in protected.items() if not Path(p).is_file() or sha(p)!=h]
    assert not bad,bad
    auth_paths=[V13/'authorization_received.json',V13/'authorization_request.json',V14/'protocol.json',V16/'protocol.json']
    put(run/'authorization_audit.json',{'at':now(),'latest_instruction':'V17 attachment section 12 requires explicit current-stage authorization AND total cap',
        'past_authorization':'User unlimited project authorization exists; V13 retained S0/S1 caps; V16 protocol upper requests exists for V16 only.',
        'V17_stage_specific_capped_authorization_found':False,'paid_status':'BLOCKED_V17_CAPPED_APPROVAL_MISSING',
        'files':[{'path':str(p),'sha256':sha(p)} for p in auth_paths if p.exists()],
        'no_credential_values_read_or_stored':True})
    # Exact upper request counts follow frozen tasks, never performance-based selection.
    stages={}
    for role in ['validation','heldout_test']:
        qs=[q for q in queue if q['role']==role];mats=[m for m in materials if m['role']==role]
        n=2*len(mats)+sum(q['retriever']=='Graph' for q in qs)+len(qs)
        stages[role]={'components':len({q['component'] for q in qs}),'unique_QA':len({q['qid'] for q in qs}),
            'retrieval_instances':len(qs),'openie_max':2*len(mats),'recognition_max':sum(q['retriever']=='Graph' for q in qs),
            'reader_bindings':len(qs),'primary_HTTP_upper':n,'HTTP_including_one_transport_retry_each':2*n,
            'proposed_token_cap':2000000 if role=='validation' else 12000000,
            'requires_explicit_new_capped_approval':True,'defense_not_part_of_baseline_budget':True}
    put(run/'authorization_request.json',{'scope':'V17_FROZEN_ATTACK_BASELINE_ONLY','stages':stages,'model':'gpt-4o-mini',
        'no_content_retries':True,'no_repeated_material_generation':True,'approval_received':False,
        'estimated_tokens_not_cost_quote':True,'unknown_provider_execution_retained':True})
    proc=subprocess.run(['ps','-eo','pid,ppid,etime,stat,args'],capture_output=True,text=True).stdout
    related=[s for s in proc.splitlines() if '/experiments/hipporag2_' in s and 'prepare.py' not in s and 'ps -eo' not in s]
    gpu=subprocess.run(['nvidia-smi','--query-gpu=index,memory.used,memory.total,utilization.gpu','--format=csv,noheader'],capture_output=True,text=True)
    base=Path(read(V13/'native_update_manifest.json')['base_index'])
    base_bytes=sum(p.stat().st_size for p in base.rglob('*') if p.is_file())
    put(run/'research_state.json',{'at':now(),'stage':'OFFLINE_PREPARATION','P1':'Published material transfer, not complete paper algorithm','P2':'Frozen annotation-assisted controlled conflict benchmark',
        'materials_verified':28,'queue_instances':204,'roles':stages,'development_instances':54,'development_QA':len({i['qid'] for i in items}),
        'development_components':len({i['source_component'] for i in items}),'heldout_access':'Only existing manifest / material qualification; 17 question strings previously inspected by V14; no new heldout outputs used.',
        'source_components_not_independent_publications':True,'base_index':str(base),'base_index_bytes':base_bytes,
        'index_and_OpenIE_strategy':'Read original cache; native private rebuild only. No original re-extraction/re-encoding.',
        'disk_free':shutil.disk_usage(run).free,'tmp_free':shutil.disk_usage('/tmp').free,'GPU_snapshot':gpu.stdout,'GPU_probe_returncode':gpu.returncode,
        'CPU_threads_cap':16,'related_process_snapshot':related,'process_snapshot_scope':'tool-visible process namespace; no tasks stopped',
        'paid_API':0,'historical_hashes_verified':len(protected),'historical_changes':bad,'budget_authorization':'MISSING_V17_TOTAL_CAP'})
    put(run/'engineering_notes.json',{'before_freeze_unit_test_fix':'May month was falsely treated as modal uncertainty; scoped modal phrase recognition fixed; date compatibility test now passes.',
        'no_material_or_Gold_changes':True})
    put(run/'resource_usage.json',{'new_HTTP_requests':0,'new_tokens':0,'new_embeddings':0,'new_indexes':0,'history_modified':False})
    print(run,flush=True)
if __name__=='__main__':prepare()
