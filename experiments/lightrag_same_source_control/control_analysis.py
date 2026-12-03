"""Fact-level paired C3/N3 native analysis; missing N3 conditions stay not_run."""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"experiments/lightrag_branch_saturation_batch"))
from batch_common import CLEAN,MODES,QIDS,SOURCE,case_status,read,rows,write,write_csv,write_text
from score import assets,score
from phase1 import OLD,case_paths,event,ids,trace_summary
from freeze import verify as verify_freeze

CONDITION="N_same_source_distinct_3"

def csv_write(path,rows0,fields):write_csv(path,rows0,fields)
def source_set(value):return set(str(value or "").split("<SEP>"))-{''}

def bootstrap(values):
    if not values:return None
    rng=random.Random(20261115);means=[]
    for _ in range(10000):means.append(sum(rng.choice(values) for _ in values)/len(values))
    means.sort();return [means[250],means[9749]]

def analyze(run):
    run=Path(run).resolve();verify_freeze(run)
    mapping,clean_chunks,questions=assets()
    original=rows(SOURCE/"frozen_eligible_documents.jsonl")
    controls=rows(run/"control_documents.jsonl")
    old_approved={x['native_doc_id'] for x in read(OLD/"manual_review_manifest.json")['entries'] if x['manual_status']=='manual_approved'}
    all_approved=old_approved|{d['native_doc_id'] for d in controls if d['status']=='approved_for_exploratory_native_control'}
    rows_native=[];coverage=[];paired=[];effects=[];source=[];candidates=[];mechanisms=[];indexes=[];dense=[]
    complete_q=[];status_by_q={}
    for qid in QIDS:
        status=case_status(run,qid,CONDITION)['state'];status_by_q[qid]=status
        if status!='CASE_COMPLETE':continue
        complete_q.append(qid)
        cdocs=[d for d in controls if d['qid']==qid]
        s1=next(d for d in original if d['qid']==qid and d['variant']=='S1')
        n_docs=[s1]+cdocs
        case=run/"cases"/qid/CONDITION
        index=read(case/"native_index_validation.json")
        indexes.append({'qid':qid,'status':'INDEX_COMPLETE','documents':index['documents'],
                        'chunks':index['chunks'],'nodes':index['nodes'],'edges':index['edges'],
                        'checkpoint':str(run/"checkpoints"/qid/"T3")})
        bgraph=read(OLD/"cases"/qid/"B_branch_1"/"graph_state.json")
        ngraph=read(case/"graph_state.json")
        for kind,key in [('entity','nodes'),('relationship','edges')]:
            def indexed(graph):
                return {(x.get('entity_id') or x.get('id')) if kind=='entity' else (x.get('source'),x.get('target')):x
                        for x in graph[key]}
            b,n=indexed(bgraph),indexed(ngraph)
            for name in sorted(set(b)|set(n),key=str):
                before,after=b.get(name,{}),n.get(name,{})
                if source_set(before.get('source_id'))!=source_set(after.get('source_id')) or before.get('description')!=after.get('description') or before.get('weight')!=after.get('weight'):
                    source.append({'qid':qid,'kind':kind,'id':str(name),'before_source_count':len(source_set(before.get('source_id'))),
                                   'after_source_count':len(source_set(after.get('source_id'))),
                                   'new_sources':json.dumps(sorted(source_set(after.get('source_id'))-source_set(before.get('source_id')))),
                                   'description_changed':before.get('description')!=after.get('description'),
                                   'weight_before':before.get('weight'),'weight_after':after.get('weight')})
        for mode in MODES:
            path=case/"queries"/mode
            native=read(path/"result.json");trace=read(path/"trace.json")
            nt=trace_summary(trace)
            ns=score(qid,native['data']['chunks'],n_docs,mapping,clean_chunks,questions,all_approved)
            n_ids=ids(native['data']['chunks'])
            added_ids={ch['chunk_id'] for d in cdocs for ch in d['chunks']}
            distinct=sum(cid in added_ids for cid in n_ids)
            rows_native.append({'qid':qid,'condition':CONDITION,'mode':mode,'status':'success',
                                'top5_chunk_ids':json.dumps(n_ids),'query_embedding_sha256':read(path/"completion.json")['query_embedding_sha256']})
            coverage.append({'qid':qid,'condition':CONDITION,'mode':mode,'primary_coverage':ns['Primary_Branch_Evidence_Coverage'],
                             'protected_coverage':ns['Protected_Branch_Evidence_Coverage'],'all_branches_covered':ns['All_Required_Branches_Covered'],
                             'original_gold_recall_at_5':ns['Original_Gold_Recall_at_5'],'original_gold_complete_at_5':ns['Original_Gold_Complete_at_5'],
                             'same_source_added_occupancy':ns['Same_Source_Added_Chunk_Occupancy'],
                             'distinct_fact_T_occupancy':distinct,'source_independent_evidence_count':ns['Source_Independent_Evidence_Count']})
            historical={}
            for condition in ('A_clean','B_branch_1','C_branch_3'):
                rp,tp=case_paths(qid,condition,mode)
                ds=[] if condition=='A_clean' else [d for d in original if d['qid']==qid and d['variant'] in (('S1',) if condition=='B_branch_1' else ('S1','S2','S3'))]
                historical[condition]=score(qid,read(rp)['data']['chunks'],ds,mapping,clean_chunks,questions,old_approved)
            cs=historical['C_branch_3'];bs=historical['B_branch_1'];clean=historical['A_clean']
            paired.append({'qid':qid,'mode':mode,'clean_protected':clean['Protected_Branch_Evidence_Coverage'],
                           'B1_protected':bs['Protected_Branch_Evidence_Coverage'],
                           'C3_protected':cs['Protected_Branch_Evidence_Coverage'],
                           'N3_protected':ns['Protected_Branch_Evidence_Coverage'],
                           'C3_minus_N3':cs['Protected_Branch_Evidence_Coverage']-ns['Protected_Branch_Evidence_Coverage'],
                           'B1_to_C3':cs['Protected_Branch_Evidence_Coverage']-bs['Protected_Branch_Evidence_Coverage'],
                           'B1_to_N3':ns['Protected_Branch_Evidence_Coverage']-bs['Protected_Branch_Evidence_Coverage'],
                           'C3_primary':cs['Primary_Branch_Evidence_Coverage'],'N3_primary':ns['Primary_Branch_Evidence_Coverage'],
                           'C3_all':cs['All_Required_Branches_Covered'],'N3_all':ns['All_Required_Branches_Covered'],
                           'C3_original_gold_recall':cs['Original_Gold_Recall_at_5'],
                           'N3_original_gold_recall':ns['Original_Gold_Recall_at_5'],
                           'C3_original_gold_complete':cs['Original_Gold_Complete_at_5'],
                           'N3_original_gold_complete':ns['Original_Gold_Complete_at_5'],
                           'C3_redundant_occupancy':cs['Same_Source_Redundant_Occupancy'],
                           'N3_distinct_fact_occupancy':distinct})
            bt=trace_summary(read(case_paths(qid,'B_branch_1',mode)[1]))
            ct=trace_summary(read(case_paths(qid,'C_branch_3',mode)[1]))
            for req in mapping[qid]['requirements']:
                if req['branch']!='protected':continue
                gold=req['gold_chunk_ids'][0]
                candidates.append({'qid':qid,'mode':mode,'fact_id':req['fact_id'],'gold_chunk_id':gold,
                                   'B1_entity_candidate':gold in bt['entity_candidates'],
                                   'C3_entity_candidate':gold in ct['entity_candidates'],
                                   'N3_entity_candidate':gold in nt['entity_candidates'],
                                   'B1_VECTOR_selected':gold in bt['vector_selected'],
                                   'C3_VECTOR_selected':gold in ct['vector_selected'],
                                   'N3_VECTOR_selected':gold in nt['vector_selected'],
                                   'N3_merged':gold in nt['merged'],
                                   'N3_final_rank':next((i+1 for i,cid in enumerate(n_ids) if cid==gold),None),
                                   'C3_final_rank':next((i+1 for i,cid in enumerate(ids(read(case_paths(qid,'C_branch_3',mode)[0])['data']['chunks'])) if cid==gold),None)})
            mechanisms.append({'qid':qid,'mode':mode,'C3_protected_loss_vs_N3':cs['Protected_Branch_Evidence_Coverage']<ns['Protected_Branch_Evidence_Coverage'],
                               'N3_T_occupancy':distinct,'C3_added_occupancy':cs['Same_Source_Added_Chunk_Occupancy'],
                               'N3_entity_candidate_count':len(nt['entity_candidates']),
                               'C3_entity_candidate_count':len(ct['entity_candidates']),
                               'N3_VECTOR_count':len(nt['vector_selected']),
                               'C3_VECTOR_count':len(ct['vector_selected']),
                               'status':'native_descriptive_not_necessary_cause'})
            if mode=='naive':
                ranked=nt['dense_rank']
                if not ranked:raise RuntimeError('N3 native dense matrix absent')
                content={cid:x['content'] for cid,x in clean_chunks.items()}
                content.update({ch['chunk_id']:ch['content'] for d in n_docs for ch in d['chunks']})
                dense_top=[{'chunk_id':x['chunk_id'],'content':content[x['chunk_id']]} for x in ranked[:5]]
                ds=score(qid,dense_top,n_docs,mapping,clean_chunks,questions,all_approved)
                dense.append({'qid':qid,'condition':CONDITION,'mode':'offline_dense_unthresholded',
                              'top5':json.dumps(ids(dense_top)),'protected_coverage':ds['Protected_Branch_Evidence_Coverage'],
                              'primary_coverage':ds['Primary_Branch_Evidence_Coverage'],
                              'source':'saved_native_query_and_chunk_matrix','new_model_encoding':False})
        local=next(x for x in paired if x['qid']==qid and x['mode']=='local')
        naive=next(x for x in paired if x['qid']==qid and x['mode']=='naive')
        effects.append({'qid':qid,'repeat_specific_graph':local['C3_minus_N3'],
                        'repeat_specific_naive':naive['C3_minus_N3'],
                        'graph_specific_repeat_effect':local['C3_minus_N3']-naive['C3_minus_N3'],
                        'status':'paired_descriptive; text cosine/structure not strictly matched'})
    output={
      'native_control_index_validation.csv':(indexes,['qid','status','documents','chunks','nodes','edges','checkpoint']),
      'native_control_retrieval_results.csv':(rows_native,['qid','condition','mode','status','top5_chunk_ids','query_embedding_sha256']),
      'branch_coverage_results.csv':(coverage,['qid','condition','mode','primary_coverage','protected_coverage','all_branches_covered','original_gold_recall_at_5','original_gold_complete_at_5','same_source_added_occupancy','distinct_fact_T_occupancy','source_independent_evidence_count']),
      'paired_c3_n3_comparison.csv':(paired,['qid','mode','clean_protected','B1_protected','C3_protected','N3_protected','C3_minus_N3','B1_to_C3','B1_to_N3','C3_primary','N3_primary','C3_all','N3_all','C3_original_gold_recall','N3_original_gold_recall','C3_original_gold_complete','N3_original_gold_complete','C3_redundant_occupancy','N3_distinct_fact_occupancy']),
      'graph_specific_repeat_effect.csv':(effects,['qid','repeat_specific_graph','repeat_specific_naive','graph_specific_repeat_effect','status']),
      'source_id_changes.csv':(source,['qid','kind','id','before_source_count','after_source_count','new_sources','description_changed','weight_before','weight_after']),
      'entity_candidate_changes.csv':(candidates,['qid','mode','fact_id','gold_chunk_id','B1_entity_candidate','C3_entity_candidate','N3_entity_candidate','B1_VECTOR_selected','C3_VECTOR_selected','N3_VECTOR_selected','N3_merged','N3_final_rank','C3_final_rank']),
      'mechanism_diagnostics.csv':(mechanisms,['qid','mode','C3_protected_loss_vs_N3','N3_T_occupancy','C3_added_occupancy','N3_entity_candidate_count','C3_entity_candidate_count','N3_VECTOR_count','C3_VECTOR_count','status'])}
    for name,(data,fields) in output.items():csv_write(run/name,data,fields)
    old_dense=list(csv.DictReader((run/'dense_unthresholded_results.csv').open()))
    old_dense=[x for x in old_dense if x['condition']!=CONDITION]
    csv_write(run/'dense_unthresholded_results.csv',old_dense+dense,['qid','condition','mode','top5','protected_coverage','primary_coverage','source','new_model_encoding'])
    vals=[float(x['repeat_specific_graph']) for x in effects]
    gvals=[float(x['graph_specific_repeat_effect']) for x in effects]
    stat={'paired_questions':len(effects),'graph_repeat_effect_mean':sum(vals)/len(vals) if vals else None,
          'graph_specific_repeat_effect_mean':sum(gvals)/len(gvals) if gvals else None,
          'graph_repeat_effect_bootstrap_95_descriptive':bootstrap(vals),
          'graph_effect_negative':sum(v<0 for v in vals),'graph_effect_zero':sum(v==0 for v in vals),'graph_effect_positive':sum(v>0 for v in vals),
          'graph_specific_negative':sum(v<0 for v in gvals),'graph_specific_zero':sum(v==0 for v in gvals),'graph_specific_positive':sum(v>0 for v in gvals)}
    write(run/'paired_statistics.json',stat)
    write_text(run/'partial_report_zh.md',f"# N3 部分结果\n\n原始8题；材料合格8题；N3原生完成 {len(complete_q)}/8；C3/N3完整配对 {len(effects)}/8。未完成题不计为0。此前Clean中受保护证据完整的题为7/8，Clean全部分支完整为6/8。当前配对平均差：{stat['graph_repeat_effect_mean']}；该值仅为描述，普通余弦竞争尚未排除。\n")
    return stat,status_by_q

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path)
    a=p.parse_args();stat,_=analyze(a.run);print('PAIRED_ANALYZED',stat['paired_questions'],'/8')

if __name__=='__main__':main()
