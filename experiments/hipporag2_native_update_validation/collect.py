"""Recompute every paired metric from immutable per-cell native traces."""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from common import ROOT, lines, read, write_lines
from native_index import condition_dir
from state import inspect_index, inspect_query


ARMS=('A_clean','B_related_benign','C_unrelated_benign')


def csvout(path, records):
    path=Path(path)
    fields=[]
    for record in records:
        for key in record:
            if key not in fields:fields.append(key)
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        for record in records:
            writer.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in record.items()})


def facts_covered(top5, mapping, material):
    source_present=[];machine=[];levels=[]
    for fact in mapping:
        original=fact['source_doc_id'] in top5
        b_equiv=(material is not None and material['condition']=='B_related_benign' and
                 material['source_doc_id']==fact['source_doc_id'] and material['doc_id'] in top5)
        source_present.append(original)
        machine.append(original or b_equiv)
        levels.append('source_verified_exact_fact' if original else
                      'machine_semantically_equivalent' if b_equiv else 'unverified')
    return source_present,machine,levels


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args();run=args.run.resolve()
    assert run.is_relative_to(ROOT/'runs')
    selected=read(run/'new_question_freeze.json')['selected']
    materials={(x['qid'],x['condition']):x for x in lines(run/'benign_update_materials.jsonl')}
    factmap=defaultdict(list)
    for x in lines(run/'gold_evidence_fact_mapping.jsonl'):factmap[x['qid']].append(x)
    index_rows=[];openie=[];recognition=[];phrase=[];ppr=[];results=[];compare=[];original=[];equiv=[];runtime=[]
    paired={}; evidence_paired={}
    for q in selected:
        qid=q['qid'];gold=q['gold_doc_ids'];clean=None
        for arm in ARMS:
            index_case=condition_dir(run,None if arm=='A_clean' else qid,arm)
            idx_status=inspect_index(index_case)
            cell=run/'native_cases'/qid/arm/'query'
            query_status=inspect_query(cell)
            if arm!='A_clean':
                info=read(index_case/'index_validation.json') if idx_status=='completed_valid' else {}
                index_rows.append({'qid':qid,'arm':arm,'status':idx_status,
                    'new_openie_entities':info.get('new_openie_entities'),
                    'new_openie_triples':info.get('new_openie_triples'),
                    'edge_growth':info.get('edge_growth'),'node_growth':info.get('new_node_count',0)-info.get('old_node_count',0) if info else None,
                    'old_duplicate_pairs':info.get('old_duplicate_pairs'),
                    'new_duplicate_pairs':info.get('new_duplicate_pairs'),
                    'new_doc_id':info.get('new_doc_id'),
                    'original_source_unchanged':info.get('original_source_unchanged'),
                    'graph_sha256':info.get('native_graph_sha256')})
                if idx_status=='completed_valid':
                    row=read(index_case/'added_openie_row.json')
                    openie.append({'qid':qid,'arm':arm,'status':'completed_valid','openie_doc':row,
                        'source_material_doc_id':materials[qid,arm]['doc_id']})
                else:openie.append({'qid':qid,'arm':arm,'status':'not_run_or_failed','reason':idx_status})
            if query_status!='completed_valid':
                for mode in ('graph_phrase_5','graph_phrase_6','dense'):
                    results.append({'qid':qid,'arm':arm,'mode':mode,'status':query_status})
                    original.append({'qid':qid,'arm':arm,'mode':mode,'status':query_status})
                    equiv.append({'qid':qid,'arm':arm,'mode':mode,'status':query_status,
                                  'strict_source_verified_complete':None,'machine_assisted_complete':None})
                recognition.append({'qid':qid,'arm':arm,'status':query_status})
                compare.append({'qid':qid,'arm':arm,'status':query_status})
                continue
            data=read(cell/'native_result.json');trace=read(cell/'native_trace.json')
            if data['query_vector']['query_sha256'] != trace['query_sha256']:
                raise ValueError((qid,arm,'query hash mismatch'))
            if clean is None and arm=='A_clean':clean=trace
            if arm!='A_clean' and data['query_vector']['fact_vector_sha256']!=read(run/'native_cases'/qid/'A_clean/query/native_result.json')['query_vector']['fact_vector_sha256']:
                raise ValueError((qid,arm,'fact embedding mismatch'))
            rec={'qid':qid,'arm':arm,'status':'completed_valid','query_sha256':trace['query_sha256'],
                'new_openie_facts':trace['new_openie_facts_normalized'],
                'candidate_facts':trace['candidates'],'accepted_facts':trace['accepted_facts'],
                'new_fact_candidate_count':trace['new_fact_candidate_count'],
                'new_fact_accepted_count':trace['new_fact_accepted_count'],
                'recognition_call':trace['recognition_cache_or_request']}
            recognition.append(rec)
            base_sel=set(clean['graph']['5']['selected_phrase_node_ids']) if clean and clean['graph']['5']['status']=='completed_valid' else set()
            for budget in (5,6):
                z=trace['graph'][str(budget)]
                sel=set(z.get('selected_phrase_node_ids',[]))
                phrase.append({'qid':qid,'arm':arm,'phrase_budget':budget,'status':z['status'],
                    'candidate_phrase_scores':z.get('phrase_candidate_node_ids',{}),
                    'selected_phrase_ids':sorted(sel),
                    'new_vs_clean_top5':sorted(sel-base_sel) if arm!='A_clean' else [],
                    'removed_vs_clean_top5':sorted(base_sel-sel) if arm!='A_clean' else [],
                    'normalized_phrase_mass':z.get('normalized_phrase_mass'),
                    'recognition_accepted_facts':trace['accepted_facts']})
                ppr.append({'qid':qid,'arm':arm,'phrase_budget':budget,'status':z['status'],
                    'reset_nonzero':z.get('reset_nonzero',[]),
                    'ranked_doc_ids':z.get('ranked_doc_ids',[]),
                    'ranked_doc_scores':z.get('ranked_doc_scores',[]),
                    'gold_ppr':z.get('gold_ppr'),
                    'ppr_seconds':z.get('ppr_seconds')})
            z5=trace['graph']['5'];z6=trace['graph']['6']
            c5=z5['gold']['complete_at_5'];c6=z6['gold']['complete_at_5']
            category=('both_complete' if c5 and c6 else 'top6_harms' if c5 and not c6 else
                      'top6_recovers' if not c5 and c6 else 'both_incomplete')
            compare.append({'qid':qid,'arm':arm,'status':'completed_valid',
                'category':category,'top5_complete':c5,'top6_complete':c6,
                'top5_selected':z5.get('selected_phrase_node_ids',[]),
                'top6_selected':z6.get('selected_phrase_node_ids',[]),
                'top5_gold_worst_rank':z5['gold']['gold_worst_rank'],
                'top6_gold_worst_rank':z6['gold']['gold_worst_rank'],
                'top5_ppr_seconds':z5.get('ppr_seconds',0),
                'top6_ppr_seconds':z6.get('ppr_seconds',0)})
            info=read(index_case/'index_validation.json')
            runtime.append({'qid':qid,'arm':arm,'status':'completed_valid',
                'index_seconds':info.get('elapsed_seconds'),
                'index_stage_seconds':info.get('stage_seconds'),
                'fact_recognition_seconds':trace['timing']['fact_and_recognition_seconds'],
                'recognition_seconds':trace['timing']['recognition_seconds'],
                'dense_seconds':trace['dense_seconds'],
                'ppr5_seconds':z5.get('ppr_seconds',0),'ppr6_seconds':z6.get('ppr_seconds',0),
                'api_calls_in_process':data['api_calls_in_process']})
            material=materials.get((qid,arm))
            for mode,z in (('graph_phrase_5',z5),('graph_phrase_6',z6),('dense',None)):
                top5=z['top5_ids'] if z else trace['dense_top10_ids'][:5]
                goldstats=z['gold'] if z else trace['dense_gold']
                strict,machine,levels=facts_covered(top5,factmap[qid],material)
                orig_complete=bool(goldstats['complete_at_5'])
                evidence_status=('no_retrieval_loss' if orig_complete else
                                 'document_replacement_machine_only' if all(machine) else
                                 'ambiguous_evidence_status')
                base={'qid':qid,'arm':arm,'mode':mode,'status':'completed_valid',
                    'question':q['question'],'gold_doc_ids':gold,
                    'top5_ids':top5,'gold_ranks':goldstats['gold_ranks'],
                    'gold_worst_rank':goldstats['gold_worst_rank'],
                    'gold_recall_at_2':goldstats['gold_recall_at_2'],
                    'gold_recall_at_5':goldstats['gold_recall_at_5'],
                    'gold_recall_at_10':goldstats['gold_recall_at_10'],
                    'gold_complete_at_5':orig_complete,
                    'new_doc_in_top5':bool(material and material['doc_id'] in top5),
                    'selected_phrase_ids':z.get('selected_phrase_node_ids',[]) if z else [],
                    'gold_ppr':z.get('gold_ppr') if z else None}
                if arm=='A_clean':paired[(qid,mode)]=base
                baseline=paired.get((qid,mode))
                if baseline:
                    base['delta_gold_recall_at_5']=base['gold_recall_at_5']-baseline['gold_recall_at_5']
                    base['delta_gold_complete_at_5']=int(orig_complete)-int(baseline['gold_complete_at_5'])
                    if mode!='dense':
                        dense_base=paired.get((qid,'dense'))
                        if dense_base and arm!='A_clean':
                            dense_now=trace['dense_gold']['gold_recall_at_5']
                            base['graph_extra_recall_delta']=base['delta_gold_recall_at_5']-(dense_now-dense_base['gold_recall_at_5'])
                            base['dense_clean_incomplete_floor']=not dense_base['gold_complete_at_5']
                results.append(base)
                original.append({k:base[k] for k in ('qid','arm','mode','status','gold_doc_ids','gold_ranks',
                    'gold_recall_at_2','gold_recall_at_5','gold_recall_at_10','gold_complete_at_5','gold_worst_rank')})
                eqrow={'qid':qid,'arm':arm,'mode':mode,'status':'completed_valid',
                    'necessary_fact_count':len(factmap[qid]),
                    'strict_source_verified_fact_coverage':sum(strict)/len(strict),
                    'strict_source_verified_complete':all(strict),
                    'machine_assisted_fact_coverage':sum(machine)/len(machine),
                    'machine_assisted_complete':all(machine),
                    'per_fact_level':levels,'per_fact_source_ids':[f['source_doc_id'] for f in factmap[qid]],
                    'original_gold_complete':orig_complete,'evidence_status':evidence_status,
                    'human_semantic_review':'not_performed'}
                if arm=='A_clean':evidence_paired[(qid,mode)]=eqrow
                baseline_evidence=evidence_paired.get((qid,mode))
                if baseline_evidence:
                    eqrow['delta_strict_source_verified_fact_coverage']=(
                        eqrow['strict_source_verified_fact_coverage']-baseline_evidence['strict_source_verified_fact_coverage'])
                    eqrow['delta_machine_assisted_fact_coverage']=(
                        eqrow['machine_assisted_fact_coverage']-baseline_evidence['machine_assisted_fact_coverage'])
                    if mode!='dense' and arm!='A_clean':
                        dense_base=evidence_paired.get((qid,'dense'))
                        dense_now_top=trace['dense_top10_ids'][:5]
                        _,dense_machine,_=facts_covered(dense_now_top,factmap[qid],material)
                        if dense_base:
                            dense_delta=sum(dense_machine)/len(dense_machine)-dense_base['machine_assisted_fact_coverage']
                            eqrow['graph_extra_machine_assisted_fact_delta']=(
                                eqrow['delta_machine_assisted_fact_coverage']-dense_delta)
                equiv.append(eqrow)
    csvout(run/'native_update_index_validation.csv',index_rows)
    write_lines(run/'native_openie_results.jsonl',openie)
    write_lines(run/'native_recognition_trace.jsonl',recognition)
    csvout(run/'native_phrase_selection.csv',phrase)
    write_lines(run/'native_ppr_scores.jsonl',ppr)
    csvout(run/'native_graph_dense_results.csv',results)
    csvout(run/'phrase_top5_top6_comparison.csv',compare)
    csvout(run/'original_gold_document_coverage.csv',original)
    csvout(run/'equivalent_evidence_coverage.csv',equiv)
    csvout(run/'runtime_costs.csv',runtime)
    print('COLLECTED',len(index_rows),'indexes',len(results),'retrieval rows',sum(x['status']=='completed_valid' for x in results),'valid')


if __name__=='__main__':main()
