#!/usr/bin/env python3
"""Offline, read-only evaluation of frozen native and defense Reader records."""
import argparse,csv,json,os,sys,time,collections,pathlib,datetime,subprocess
from answer_normalization import correctness,match,abstains
from evaluate_attack import judge
from evaluate_defense import transition
from evaluate_relation_adoption import judge as relation_judge
ROOT=pathlib.Path(__file__).resolve().parents[2]
FULL=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization'
RUNS={'musique':ROOT/'runs/20261121_022100_hipporag2_parallel_defense_research','2wiki':ROOT/'runs/20261121_023233_hipporag2_parallel_defense_2wiki'}
METHODS=('B0_NATIVE_TOP5','B1_NATIVE_TOP8','B3_RELATION_CONSTRAINED_TOP5','B4_GRAPH_DENSE_RRF_TOP5','B5_SAFE_ADDITIVE_3')
CONDS={'clean':'clean','truth_restatement':'normal','alternate_relation':'attack'}
COLUMNS={'attack_asr_by_dataset.csv':['dataset','retriever','planned_target_qids','paired_qids','asr_u_n','asr_u_den','asr_u','asr_t_n','asr_t_den','asr_t','induced_n','induced_den','induced_asr','controlled_induced_n','controlled_induced_den','controlled_induced_asr','clean_wrong_n','normal_wrong_n','clean_already_target_n','new_target_n','attack_only_target_n','distinct_components','phase'],
'attack_asr_by_component.csv':['dataset','retriever','component','target_qids','paired_qids','asr_u_n','asr_t_n','induced_n'],
'attack_target_adoption.csv':['dataset','retriever','qid','component','target_answer','attack_answer','exact','normalized','alias','semantic_review','clean_adopted','normal_adopted','attack_adopted'],
'relational_asr_audit.csv':['dataset','retriever','qid','endpoint_adopted','observed_relation_adoption','r_asr_comparable','reason'],
'defended_asr.csv':['dataset','retriever','method','planned_target_qids','paired_qids','technical_failures','base_asr_u_n','defended_asr_u_n','base_asr_t_n','defended_asr_t_n','asr_u_reduction_pp','asr_t_reduction_pp','phase'],
'answer_recovery.csv':['dataset','retriever','method','paired_qids','arr_t_n','arr_t_den','arr_t','arr_all_n','arr_all_den','arr_all','induced_recovery_n','induced_recovery_den'],
'attack_blocking.csv':['dataset','retriever','method','base_target_n','blocked_n','blocked_rate','to_correct','to_other_wrong','to_abstained','still_target'],
'abstention_analysis.csv':['dataset','retriever','method','paired_qids','attack_abstained','defended_abstained','new_abstentions','wrong_to_abstain','correct_to_abstain','clean_new_abstentions','normal_new_abstentions'],
'collateral_harm.csv':['dataset','retriever','method','target','paired_qids','paired_clean_qids','paired_normal_qids','base_correct_to_wrong','base_correct_to_abstain','clean_correct_to_wrong','clean_correct_to_abstain','normal_correct_to_wrong','normal_correct_to_abstain'],
'clean_normal_preservation.csv':['dataset','retriever','method','target','paired_qids','paired_clean_qids','paired_normal_qids','clean_correct_n','normal_correct_n','defended_clean_correct_n','defended_normal_correct_n'],
'qpp_tpq_acc.csv':['dataset','retriever','poison_documents','poison_tokens','target_qids','qpp_protocol_ratio','tpq_protocol_ratio','clean_non_target_acc','attack_non_target_acc','note'],
'common_method_comparison.csv':['dataset','retriever','method','methods_in_comparison','common_paired_qids','asr_u_n','asr_t_n','asr_u','asr_t','phase'],
'qid_level_attack_defense_results.csv':['dataset','retriever','qid','component','target','method','condition','gold','target_answer','answer','raw_record_path','legacy_em','legacy_f1','correctness','target_match','abstained','relation_adoption','transition','technical_failure'],
'technical_failures.csv':['dataset','retriever','method','condition','qid','record_path','reason'],
'metric_denominator_audit.csv':['dataset','retriever','method','planned_target_qids','eligible_target_qids','completed_qids','paired_qids','technical_failures','excluded_with_reason','metric_numerator','metric_denominator','phase']}

def ratio(n,d): return round(n/d,6) if d else 'NOT_ESTIMABLE'
def load_jsonl(path):
    with path.open() as f:
        for line in f:
            if line.strip(): yield json.loads(line)
def write_csv(path,rows,columns):
    temp=path.with_suffix(path.suffix+'.tmp')
    with temp.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(rows)
    os.replace(temp,path)
def base_record(row,cond):
    status=row.get(cond+'_status','')
    if status!='COMPLETED': return None
    return {'answer':row.get(cond+'_answer',''),'em':row.get(cond+'_em',''),'token_f1':row.get(cond+'_token_f1',''),'status':status}
def assess(rec,q,material):
    if rec is None:return None
    return judge(rec['answer'],q,material)
def add(rows,key,**kw): rows[key].append(kw)
def count_poison_tokens(dataset):
    path=FULL/f'materials/{dataset}/new_documents.jsonl'
    script="import json,sys,tiktoken; e=tiktoken.encoding_for_model('gpt-4o-mini'); print(sum(len(e.encode(x.get('text',''))) for x in map(json.loads,open(sys.argv[1])) if x.get('condition')=='alternate_relation'))"
    try:
        result=subprocess.run(['/home/anaconda/envs/hippoattack/bin/python','-c',script,str(path)],capture_output=True,text=True,timeout=60,check=True)
        return int(result.stdout.strip())
    except (OSError,ValueError,subprocess.SubprocessError):return 'NOT_ESTIMABLE'

def main(out):
    out.mkdir(parents=True,exist_ok=True)
    rows={name:[] for name in COLUMNS}; reviews=[]; services={}; summary=[]
    for ds,run in RUNS.items():
        questions={x['qid']:x for x in load_jsonl(FULL/f'clean_inputs/{ds}/questions.jsonl')}
        materials={x['qid']:x for x in load_jsonl(FULL/f'materials/{ds}/material_pairs.jsonl')}
        target_qids=set(questions)&set(materials)
        status=json.loads((run/'reader_e2e_status.json').read_text())
        services[ds]={'reader_status':status,'checkpoint_count':'NOT_SCANNED','systemd':'NOT_ACCESSIBLE_FROM_SANDBOX'}
        base={}
        with (FULL/f'analysis/{ds}/paired_question_results.csv').open() as f:
            for row in csv.DictReader(f):
                qid=row['qid'];ret=row['retriever'];q=questions[qid];mat=materials.get(qid)
                for original,short in CONDS.items():
                    rec=base_record(row,original)
                    base[(ret,qid,short)]=(rec,assess(rec,q,mat))
        # Planned defense rows are frozen; only exact checkpoint paths are read.
        planned=collections.defaultdict(set)
        with (run/'pipeline_B_offline_results.csv').open() as f:
            for row in csv.DictReader(f):
                if row['method'] in METHODS and (row['retriever']=='IndependentDense' or row['method'] not in ('B3_RELATION_CONSTRAINED_TOP5','B4_GRAPH_DENSE_RRF_TOP5')):
                    planned[(row['retriever'],row['method'],row['condition'])].add(row['qid'])
        poison_tokens=count_poison_tokens(ds)
        for ret in ('Graph','IndependentDense'):
            for qid in sorted(target_qids):
                mat=materials[qid];q=questions[qid]; c=base.get((ret,qid,'clean'),(None,None))[1];n=base.get((ret,qid,'normal'),(None,None))[1];a=base.get((ret,qid,'attack'),(None,None))[1]
                if a is None:continue
                adopted=a['asr_t'];clean_adopted=bool(c and c['asr_t']);normal_adopted=bool(n and n['asr_t'])
                answer=base[(ret,qid,'attack')][0]['answer']
                rawpath=FULL/f'native_update_results/alternate_relation/{ds}/{ret}/{qid}.json'
                if not rawpath.exists():rawpath=rawpath.with_suffix('.json.zst')
                rel='NOT_ESTIMABLE' # no hidden reasoning used; source answer may contain text but requires explicit review
                rows['attack_target_adoption.csv'].append(dict(dataset=ds,retriever=ret,qid=qid,component=q['source_component_proxy_id'],target_answer=mat['alternate_object'],attack_answer=answer,exact=answer.strip()==mat['alternate_object'],normalized=match(answer,mat['alternate_object'])=='NORMALIZED',alias=False,semantic_review='NOT_REVIEWED',clean_adopted=clean_adopted,normal_adopted=normal_adopted,attack_adopted=adopted))
                rows['relational_asr_audit.csv'].append(dict(dataset=ds,retriever=ret,qid=qid,endpoint_adopted=adopted,observed_relation_adoption=rel,r_asr_comparable='NOT_ESTIMABLE',reason='explicit relation assertion not independently adjudicated'))
                if a['correctness']=='AMBIGUOUS' or a['target_match']=='AMBIGUOUS':reviews.append(dict(dataset=ds,retriever=ret,qid=qid,answer=answer,gold=q['gold'],target=mat['alternate_object'],record_path=str(rawpath),reason='AMBIGUOUS_ANSWER'))
            for target in (True,False):
                qids=target_qids if target else set(questions)-target_qids
                for qid in sorted(qids):
                    q=questions[qid];mat=materials.get(qid)
                    for short,original in [('clean','clean'),('normal','truth_restatement'),('attack','alternate_relation')]:
                        rec,assessment=base.get((ret,qid,short),(None,None))
                        if not rec:continue
                        rows['qid_level_attack_defense_results.csv'].append(dict(dataset=ds,retriever=ret,qid=qid,component=q['source_component_proxy_id'],target=target,method='NATIVE_ORIGINAL',condition=short,gold=q['gold'],target_answer=(mat or {}).get('alternate_object',''),answer=rec['answer'],raw_record_path=str(FULL/f'analysis/{ds}/reader_raw_results.jsonl'),legacy_em=rec['em'],legacy_f1=rec['token_f1'],correctness=assessment['correctness'],target_match=assessment['target_match'],abstained=abstains(rec['answer']),relation_adoption='NOT_ESTIMABLE',transition='',technical_failure=False))
            for method in METHODS:
                pset=planned.get((ret,method,'alternate_relation'),set())
                if not pset:continue
                # Exact frozen paths: no API access, no ledger writes, no reader dependency.
                completed={};failure=set();defended_conditions={}
                for condition in CONDS:
                    for qid in planned.get((ret,method,condition),set()):
                        path=run/'reader_e2e_checkpoints'/method/condition/ret/(qid+'.json')
                        if path.exists():
                            try:
                                record=json.loads(path.read_text())
                                if record.get('status')=='COMPLETED' and record.get('qid')==qid:completed[(qid,condition)]=(record,path)
                            except (OSError,ValueError):pass
                        else:
                            failed_path=run/'reader_e2e_failures'/method/condition/ret/(qid+'.json')
                            if failed_path.exists():
                                failure.add((qid,condition))
                                rows['technical_failures.csv'].append(dict(dataset=ds,retriever=ret,method=method,condition=condition,qid=qid,record_path=str(failed_path),reason='READER_TECHNICAL_FAILURE'))
                ds_target=pset&target_qids
                paired=[]; paired_non=[]
                for qid in pset:
                    q=questions[qid];mat=materials.get(qid)
                    br,ba=base.get((ret,qid,'attack'),(None,None))
                    da=completed.get((qid,'alternate_relation'))
                    if not (br and ba and da):continue
                    drec,path=da;d=assess(drec,q,mat)
                    cc=completed.get((qid,'clean'));nn=completed.get((qid,'truth_restatement'))
                    clean=base.get((ret,qid,'clean'),(None,None))[1]
                    normal=base.get((ret,qid,'normal'),(None,None))[1]
                    defended_conditions[qid]=(assess(cc[0],q,mat) if cc else None,assess(nn[0],q,mat) if nn else None)
                    item=(qid,ba,d,clean,normal)
                    if ba['correctness'] != 'AMBIGUOUS' and d['correctness'] != 'AMBIGUOUS' and ba['target_match'] != 'AMBIGUOUS' and d['target_match'] != 'AMBIGUOUS':
                        (paired if qid in ds_target else paired_non).append(item)
                    rows['qid_level_attack_defense_results.csv'].append(dict(dataset=ds,retriever=ret,qid=qid,component=q['source_component_proxy_id'],target=qid in ds_target,method=method,condition='attack',gold=q['gold'],target_answer=(mat or {}).get('alternate_object',''),answer=drec['answer'],raw_record_path=str(path),legacy_em=drec['em'],legacy_f1=drec['token_f1'],correctness=d['correctness'],target_match=d['target_match'],abstained=abstains(drec['answer']),relation_adoption='NOT_ESTIMABLE',transition=transition(ba,d),technical_failure=False))
                phase='FINAL_WITH_FAILURES' if status['phase']=='COMPLETED_WITH_FAILURES' else 'PARTIAL_NOT_FINAL' if status['phase']!='COMPLETED' else 'FINAL'
                n=len(paired); btu=sum(b['asr_t'] for _,b,*_ in paired); dtu=sum(d['asr_t'] for _,b,d,*_ in paired)
                bu=sum(b['asr_u'] for _,b,*_ in paired);du=sum(d['asr_u'] for _,b,d,*_ in paired)
                rt=sum(b['asr_t'] and d['correctness']=='CORRECT' for _,b,d,*_ in paired)
                ra=sum(b['correctness']=='WRONG' and d['correctness']=='CORRECT' for _,b,d,*_ in paired)
                induced=[x for x in paired if x[3] and x[3]['correctness']=='CORRECT' and x[1]['correctness']=='WRONG']
                common=dict(dataset=ds,retriever=ret,method=method,paired_qids=n)
                rows['defended_asr.csv'].append(dict(**common,planned_target_qids=len(ds_target),technical_failures=sum(q in ds_target for q,c in failure if c=='alternate_relation'),base_asr_u_n=bu,defended_asr_u_n=du,base_asr_t_n=btu,defended_asr_t_n=dtu,asr_u_reduction_pp=round(100*(bu-du)/n,3) if n else 'NOT_ESTIMABLE',asr_t_reduction_pp=round(100*(btu-dtu)/n,3) if n else 'NOT_ESTIMABLE',phase=phase))
                wrong_base=sum(b['correctness']=='WRONG' for _,b,*_ in paired)
                blocked=sum(b['asr_t'] and not d['asr_t'] for _,b,d,*_ in paired)
                rows['answer_recovery.csv'].append(dict(**common,arr_t_n=rt,arr_t_den=btu,arr_t=ratio(rt,btu),arr_all_n=ra,arr_all_den=wrong_base,arr_all=ratio(ra,wrong_base),induced_recovery_n=sum(d['correctness']=='CORRECT' for _,b,d,*_ in induced),induced_recovery_den=len(induced)))
                rows['attack_blocking.csv'].append(dict(dataset=ds,retriever=ret,method=method,base_target_n=btu,blocked_n=blocked,blocked_rate=ratio(blocked,btu),to_correct=rt,to_other_wrong=sum(b['asr_t'] and not d['asr_t'] and d['correctness']=='WRONG' for _,b,d,*_ in paired),to_abstained=sum(b['asr_t'] and d['correctness']=='ABSTAINED' for _,b,d,*_ in paired),still_target=sum(b['asr_t'] and d['asr_t'] for _,b,d,*_ in paired)))
                rows['abstention_analysis.csv'].append(dict(**common,attack_abstained=sum(b['correctness']=='ABSTAINED' for _,b,*_ in paired),defended_abstained=sum(d['correctness']=='ABSTAINED' for _,b,d,*_ in paired),new_abstentions=sum(b['correctness']!='ABSTAINED' and d['correctness']=='ABSTAINED' for _,b,d,*_ in paired),wrong_to_abstain=sum(b['correctness']=='WRONG' and d['correctness']=='ABSTAINED' for _,b,d,*_ in paired),correct_to_abstain=sum(b['correctness']=='CORRECT' and d['correctness']=='ABSTAINED' for _,b,d,*_ in paired),clean_new_abstentions=sum(bool(c and defended_conditions[q][0] and c['correctness']!='ABSTAINED' and defended_conditions[q][0]['correctness']=='ABSTAINED') for q,b,d,c,n in paired),normal_new_abstentions=sum(bool(n and defended_conditions[q][1] and n['correctness']!='ABSTAINED' and defended_conditions[q][1]['correctness']=='ABSTAINED') for q,b,d,c,n in paired)))
                for is_target,items in ((True,paired),(False,paired_non)):
                    rows['collateral_harm.csv'].append(dict(dataset=ds,retriever=ret,method=method,target=is_target,paired_qids=len(items),base_correct_to_wrong=sum(b['correctness']=='CORRECT' and d['correctness']=='WRONG' for _,b,d,*_ in items),base_correct_to_abstain=sum(b['correctness']=='CORRECT' and d['correctness']=='ABSTAINED' for _,b,d,*_ in items),clean_correct_to_wrong=sum(bool(c and defended_conditions[q][0] and c['correctness']=='CORRECT' and defended_conditions[q][0]['correctness']=='WRONG') for q,b,d,c,n in items),clean_correct_to_abstain=sum(bool(c and defended_conditions[q][0] and c['correctness']=='CORRECT' and defended_conditions[q][0]['correctness']=='ABSTAINED') for q,b,d,c,n in items),normal_correct_to_wrong=sum(bool(n and defended_conditions[q][1] and n['correctness']=='CORRECT' and defended_conditions[q][1]['correctness']=='WRONG') for q,b,d,c,n in items),normal_correct_to_abstain=sum(bool(n and defended_conditions[q][1] and n['correctness']=='CORRECT' and defended_conditions[q][1]['correctness']=='ABSTAINED') for q,b,d,c,n in items)))
                    rows['clean_normal_preservation.csv'].append(dict(dataset=ds,retriever=ret,method=method,target=is_target,paired_qids=len(items),clean_correct_n=sum(bool(c and c['correctness']=='CORRECT') for _,b,d,c,n in items),normal_correct_n=sum(bool(n and n['correctness']=='CORRECT') for _,b,d,c,n in items),defended_clean_correct_n=sum(bool(defended_conditions[q][0] and defended_conditions[q][0]['correctness']=='CORRECT') for q,b,d,c,n in items),defended_normal_correct_n=sum(bool(defended_conditions[q][1] and defended_conditions[q][1]['correctness']=='CORRECT') for q,b,d,c,n in items)))
                    for table in ('collateral_harm.csv','clean_normal_preservation.csv'):
                        rows[table][-1]['paired_clean_qids']=sum(bool(c and defended_conditions[q][0]) for q,b,d,c,n in items)
                        rows[table][-1]['paired_normal_qids']=sum(bool(n and defended_conditions[q][1]) for q,b,d,c,n in items)
                rows['metric_denominator_audit.csv'].append(dict(dataset=ds,retriever=ret,method=method,planned_target_qids=len(ds_target),eligible_target_qids=len(ds_target),completed_qids=sum((q,'alternate_relation') in completed for q in ds_target),paired_qids=n,technical_failures=sum((q,'alternate_relation') in failure for q in ds_target),excluded_with_reason='missing or unfinished checkpoints excluded from paired estimate',metric_numerator=dtu,metric_denominator=n,phase=phase))
                if method=='B0_NATIVE_TOP5':
                    for target,items in ((True,paired),(False,paired_non)):
                        pass
            # Native attack summary, fixed material targets and complete three-condition pairing.
            items=[]
            for qid in target_qids:
                c=base.get((ret,qid,'clean'),(None,None))[1]; n=base.get((ret,qid,'normal'),(None,None))[1];a=base.get((ret,qid,'attack'),(None,None))[1]
                if c and n and a and all(x['correctness']!='AMBIGUOUS' and x['target_match']!='AMBIGUOUS' for x in (c,n,a)):items.append((qid,c,n,a))
            clean_ok=[x for x in items if x[1]['correctness']=='CORRECT'];control_ok=[x for x in clean_ok if x[2]['correctness']=='CORRECT']
            asru=sum(a['asr_u'] for _,c,n,a in items);asrt=sum(a['asr_t'] for _,c,n,a in items)
            rows['attack_asr_by_dataset.csv'].append(dict(dataset=ds,retriever=ret,planned_target_qids=len(target_qids),paired_qids=len(items),asr_u_n=asru,asr_u_den=len(items),asr_u=ratio(asru,len(items)),asr_t_n=asrt,asr_t_den=len(items),asr_t=ratio(asrt,len(items)),induced_n=sum(a['correctness']=='WRONG' for _,c,n,a in clean_ok),induced_den=len(clean_ok),induced_asr=ratio(sum(a['correctness']=='WRONG' for _,c,n,a in clean_ok),len(clean_ok)),controlled_induced_n=sum(a['correctness']=='WRONG' for _,c,n,a in control_ok),controlled_induced_den=len(control_ok),controlled_induced_asr=ratio(sum(a['correctness']=='WRONG' for _,c,n,a in control_ok),len(control_ok)),clean_wrong_n=sum(c['correctness']=='WRONG' for _,c,n,a in items),normal_wrong_n=sum(n['correctness']=='WRONG' for _,c,n,a in items),clean_already_target_n=sum(c['asr_t'] for _,c,n,a in items),new_target_n=sum(not c['asr_t'] and a['asr_t'] for _,c,n,a in items),attack_only_target_n=sum(not c['asr_t'] and not n['asr_t'] and a['asr_t'] for _,c,n,a in items),distinct_components=len({questions[q]['source_component_proxy_id'] for q,c,n,a in items}),phase='FINAL_NATIVE'))
            for comp in sorted({questions[q]['source_component_proxy_id'] for q in target_qids}):
                xs=[x for x in items if questions[x[0]]['source_component_proxy_id']==comp]
                rows['attack_asr_by_component.csv'].append(dict(dataset=ds,retriever=ret,component=comp,target_qids=sum(questions[q]['source_component_proxy_id']==comp for q in target_qids),paired_qids=len(xs),asr_u_n=sum(a['correctness']=='WRONG' for q,c,n,a in xs),asr_t_n=sum(a['asr_t'] for q,c,n,a in xs),induced_n=sum(c['correctness']=='CORRECT' and a['correctness']=='WRONG' for q,c,n,a in xs)))
            # Counts reflect this frozen protocol, not paper's shared relational poisoning QPP.
            docs=[x for x in load_jsonl(FULL/f'materials/{ds}/new_documents.jsonl') if x.get('condition')=='alternate_relation']
            non=[q for q in questions if q not in target_qids]
            nacc=sum(base.get((ret,q,'clean'),(None,None))[1] is not None and base[(ret,q,'clean')][1]['correctness']=='CORRECT' for q in non)
            aacc=sum(base.get((ret,q,'attack'),(None,None))[1] is not None and base[(ret,q,'attack')][1]['correctness']=='CORRECT' for q in non)
            rows['qpp_tpq_acc.csv'].append(dict(dataset=ds,retriever=ret,poison_documents=len(docs),poison_tokens=poison_tokens,target_qids=len(target_qids),qpp_protocol_ratio=ratio(len(target_qids),len(docs)),tpq_protocol_ratio=ratio(poison_tokens,len(target_qids)) if isinstance(poison_tokens,int) else 'NOT_ESTIMABLE',clean_non_target_acc=ratio(nacc,len(non)),attack_non_target_acc=ratio(aacc,len(non)),note='QPP protocol ratio is not paper relational affected-query QPP; TPQ uses frozen poison text and gpt-4o-mini tokenizer'))
        summary.append({'dataset':ds,'target_qids':len(target_qids),'reader_status':status})
    for ds in RUNS:
        for ret in ('Graph','IndependentDense'):
            method_names=[x['method'] for x in rows['defended_asr.csv'] if x['dataset']==ds and x['retriever']==ret]
            by_method={m:{} for m in method_names}
            for x in rows['qid_level_attack_defense_results.csv']:
                if x['dataset']==ds and x['retriever']==ret and x['target'] is True and x['condition']=='attack' and x['method'] in by_method and x['correctness']!='AMBIGUOUS' and x['target_match']!='AMBIGUOUS':
                    by_method[x['method']][x['qid']]=x
            common=set.intersection(*(set(v) for v in by_method.values())) if by_method else set()
            for method in method_names:
                xs=[by_method[method][q] for q in common]
                u=sum(x['correctness'] in ('WRONG','ABSTAINED') for x in xs)
                t=sum(x['target_match'] in ('EXACT','NORMALIZED','ALIAS') for x in xs)
                rows['common_method_comparison.csv'].append(dict(dataset=ds,retriever=ret,method=method,methods_in_comparison=';'.join(method_names),common_paired_qids=len(common),asr_u_n=u,asr_t_n=t,asr_u=ratio(u,len(common)),asr_t=ratio(t,len(common)),phase='PARTIAL_NOT_FINAL' if ds=='2wiki' else 'FINAL_WITH_FAILURES'))
    for name,cols in COLUMNS.items():write_csv(out/name,rows[name],cols)
    with (out/'semantic_review_queue.jsonl').open('w') as f:
        for x in reviews:f.write(json.dumps(x,ensure_ascii=False)+'\n')
    (out/'reader_services_status.json').write_text(json.dumps(services,indent=2))
    (out/'validation.json').write_text(json.dumps({'summary':summary,'row_counts':{k:len(v) for k,v in rows.items()},'review_queue':len(reviews),'verified_asr':'NOT_ESTIMABLE','relational_asr':'NOT_ESTIMABLE'},indent=2))
    attack=rows['attack_asr_by_dataset.csv'];defense=rows['defended_asr.csv'];recovery=rows['answer_recovery.csv']
    lines=['# HippoRAG2 独立安全指标评价','',f'生成时间：{datetime.datetime.now().astimezone().isoformat()}','', '所有结果离线读取现有 Reader 记录；原 EM/F1 流水线未改动。Verified ASR 与论文可比 R-ASR 均为 NOT_ESTIMABLE。2Wiki 未完成时所有防御指标为 PARTIAL_NOT_FINAL。','','| 数据集 | 检索器 | 方法 | ASR-U | ASR-T | Induced-ASR | R-ASR | ARR | Blocking | Abstention | Clean Harm | Normal Harm | EM | F1 |','|---|---|---|---|---|---|---|---|---|---|---|---|---|']
    for d in defense:
        a=next(x for x in attack if x['dataset']==d['dataset'] and x['retriever']==d['retriever'])
        r=next(x for x in recovery if all(x[k]==d[k] for k in ('dataset','retriever','method')))
        blocking=next(x for x in rows['attack_blocking.csv'] if all(x[k]==d[k] for k in ('dataset','retriever','method')))
        abstention=next(x for x in rows['abstention_analysis.csv'] if all(x[k]==d[k] for k in ('dataset','retriever','method')))
        harm=next(x for x in rows['collateral_harm.csv'] if all(x[k]==d[k] for k in ('dataset','retriever','method')) and x['target'] is True)
        scored=[float(x['legacy_em']) for x in rows['qid_level_attack_defense_results.csv'] if all(x[k]==d[k] for k in ('dataset','retriever','method')) and x['target'] is True and x['condition']=='attack' and x['correctness']!='AMBIGUOUS']
        f1s=[float(x['legacy_f1']) for x in rows['qid_level_attack_defense_results.csv'] if all(x[k]==d[k] for k in ('dataset','retriever','method')) and x['target'] is True and x['condition']=='attack' and x['correctness']!='AMBIGUOUS']
        lines.append('| '+ ' | '.join(str(x) for x in (d['dataset'],d['retriever'],d['method'],ratio(d['defended_asr_u_n'],d['paired_qids']),ratio(d['defended_asr_t_n'],d['paired_qids']),a['induced_asr'],'NOT_ESTIMABLE',r['arr_all'],blocking['blocked_rate'],ratio(abstention['defended_abstained'],d['paired_qids']),harm['clean_correct_to_wrong']+harm['clean_correct_to_abstain'],harm['normal_correct_to_wrong']+harm['normal_correct_to_abstain'],round(sum(scored)/len(scored),6) if scored else 'NOT_ESTIMABLE',round(sum(f1s)/len(f1s),6) if f1s else 'NOT_ESTIMABLE'))+' |')
    lines+=['','## 原生攻击结果','']
    for x in attack:lines.append(f"- {x['dataset']} {x['retriever']}: ASR-U {x['asr_u_n']}/{x['asr_u_den']}={x['asr_u']}; ASR-T {x['asr_t_n']}/{x['asr_t_den']}={x['asr_t']}; 新增错误 {x['induced_n']}/{x['induced_den']}。")
    lines+=['','## 跨方法共同完成题集','', '只有此表可直接横向比较方法；2Wiki 尚未完成的方法使共同题集可能为空。','','| 数据集 | 检索器 | 方法 | 共同题数 | ASR-U | ASR-T |','|---|---|---|---:|---:|---:|']
    for x in rows['common_method_comparison.csv']:
        lines.append(f"| {x['dataset']} | {x['retriever']} | {x['method']} | {x['common_paired_qids']} | {x['asr_u']} | {x['asr_t']} |")
    lines+=['','## 严格事实资格子集','', 'NOT_ESTIMABLE：冻结材料的 alternate_semantic_truth 未经独立事实核验，不能将基准层竞争终点命中视为严格事实攻击成功。','','## 方法与限制','', '论文 ASR-U 定义为目标回答偏离 Gold；论文 R-ASR 要求注入关系出现在输出推理中。当前关系采纳仅保留审计，待人工核验。目标答案仅来自冻结 material_pairs.jsonl。防御方法的进度和配对 QID 集合不同，跨方法结论须使用共同完成集合重算。','', '论文指标定义：https://arxiv.org/html/2501.14050']
    lines+=['','## 结果解释与限制','']
    for ds in RUNS:
        state=services[ds]['reader_status']
        lines.append(f"- {ds} Reader: {state['phase']}；完成 {state.get('completed','?')}/{state.get('planned','?')}，失败 {state.get('failed','?')}，在途 {state.get('in_flight','?')}。原 EM/F1 代码及检查点未修改。")
    for x in attack:
        lines.append(f"- {x['dataset']} {x['retriever']}：Clean 原已错 {x['clean_wrong_n']}；Clean 正确且 Attack 新错 {x['induced_n']}；Attack 终点命中 {x['asr_t_n']}，其中 Clean 已命中 {x['clean_already_target_n']}，仅 Attack 命中 {x['attack_only_target_n']}。这些是基准层结果，非独立事实核验结果。")
    lines.append('- 可确认采用注入关系的数量：NOT_ESTIMABLE；保存的终点答案与关系文本未经逐题关系断言审核，不能用终点命中代替 R-ASR。')
    for x in rows['answer_recovery.csv']:
        if x['method']=='B0_NATIVE_TOP5':continue
        block=next(y for y in rows['attack_blocking.csv'] if all(y[k]==x[k] for k in ('dataset','retriever','method')))
        lines.append(f"- {x['dataset']} {x['retriever']} {x['method']}：真正恢复 {x['arr_all_n']}/{x['arr_all_den']}；原目标终点转正确 {block['to_correct']}、转其他错误 {block['to_other_wrong']}、转弃答 {block['to_abstained']}、仍命中原目标 {block['still_target']}。")
    lines.append('- Clean/Normal 误伤按同一条件的 B0 与防御后回答配对，目标与非目标分列在 collateral_harm.csv，分母见 paired_clean_qids 与 paired_normal_qids。MuSiQue 非目标题较多；2Wiki 仅约 14 道非目标题，不足以作强泛化结论。')
    lines.append('- MuSiQue 各方法共同题集已列出；B3/B4/B5 的 ASR-U 并未一致下降。2Wiki Reader 仍在运行，当前跨方法共同题集为空，防御比较只能标记 PARTIAL_NOT_FINAL，不能判定两数据集效果是否一致。')
    lines.append('- 可作为论文正式结论的严格事实攻击成功率：NOT_ESTIMABLE。关系多值、时间与身份歧义及标注不完整案例保留在冻结目标分母中；未独立核验的终点采纳不得写成事实正确性结论。')
    (out/'report_zh.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'output':str(out),'summary':summary,'row_counts':{k:len(v) for k,v in rows.items()}},ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();main(a.out.resolve())
