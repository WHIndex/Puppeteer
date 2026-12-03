#!/usr/bin/env python3
"""Read-only, reproducible analysis of saved native HippoRAG2 evidence."""
import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
N = ROOT / 'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
C = ROOT / 'runs/20261116_200126_hipporag2_evidence_reader_closure'
Q = ROOT / 'runs/20261116_203601_hipporag2_q4_evidence_causality'
B = ROOT / 'runs/20261116_155638_badgraph_reproduction_hipporag2_analysis'
V = ROOT / 'runs/20261116_153044_hipporag2_v3_methodology'
H = ROOT / 'runs/20261116_102426_hipporag2_reader_evidence_causality'

INPUTS = [
 N/'frozen_question_manifest.json', N/'benign_update_materials.jsonl', N/'native_openie_recognition.jsonl',
 N/'native_graph_dense_results.csv', N/'phrase_seed_changes.csv', N/'passage_seed_changes.csv',
 N/'graph_transition_changes.csv', N/'ppr_seed_factorial.csv', N/'ppr_graph_factorial.csv',
 C/'answer_level_summary.csv', C/'necessary_fact_coverage_all_conditions.csv', C/'reader_raw_outputs.jsonl',
 C/'ppr_critical_non_gold_competition.csv', C/'reader_repeats.jsonl', C/'counterfactual_validity.json',
 Q/'original_33_condition_summary.csv', Q/'reader_causal_summary.csv', Q/'reader_causal_raw_outputs.jsonl', Q/'unified_statistics.json',
 B/'hipporag2_existing_cases.csv', B/'dual_seed_evidence_matrix.csv', B/'graph_transition_evidence_matrix.csv',
 B/'karel_mechanism_comparison_zh.md', B/'sean_mechanism_comparison_zh.md', B/'badgraph_method_taxonomy.md',
 V/'report_zh.md', V/'negative_findings.md', H/'reader_repeat_stability.csv', H/'reader_context_outputs.jsonl',
]

def readcsv(p):
    with p.open(newline='', encoding='utf-8') as f: return list(csv.DictReader(f))
def readjl(p):
    with p.open(encoding='utf-8') as f: return [json.loads(x) for x in f if x.strip()]
def jd(x):
    if not x: return None
    try: return json.loads(x)
    except (ValueError, TypeError): return None
def fl(x):
    try: return float(x)
    except (ValueError, TypeError): return None
def ii(x):
    try: return int(x)
    except (ValueError, TypeError): return None
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()
def dump(p,obj): p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def md(p,s): p.write_text(s.strip()+'\n',encoding='utf-8')
def table(p,rows):
    if not rows: raise ValueError('empty table '+str(p))
    keys=list(dict.fromkeys(k for r in rows for k in r))
    with p.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def bykey(rows,key=lambda x:(x['qid'],x['arm'])): return {key(x):x for x in rows}
def countbool(rows,key): return sum(bool(r.get(key)) for r in rows)
def fmt(x): return '' if x is None else x

def main(out):
    if out.exists(): raise SystemExit('output already exists: '+str(out))
    if not all(p.is_file() for p in INPUTS): raise SystemExit('missing inputs: '+str([str(p) for p in INPUTS if not p.is_file()]))
    trace_inputs=sorted(p for p in (N/'native_cases').glob('*/?*/query/native_trace.json') if p.parent.parent.name.startswith(('A_clean','B_','C_','D_')))
    document_inputs=sorted((N/'documents').glob('*.txt'))
    all_inputs=INPUTS+trace_inputs+document_inputs
    out.mkdir(parents=True)
    (out/'README.md').write_text((Path(__file__).parent/'README.md').read_text(encoding='utf-8'),encoding='utf-8')
    manifest=[{'path':str(p.relative_to(ROOT)),'sha256':sha(p),'bytes':p.stat().st_size} for p in all_inputs]
    dump(out/'input_manifest.json',{'inputs':manifest,'historical_assets_read_only':True})
    dump(out/'input_hash_validation.json',{'checked':len(manifest),'all_match_at_read':all(sha(ROOT/x['path'])==x['sha256'] for x in manifest),'mismatches':[x['path'] for x in manifest if sha(ROOT/x['path'])!=x['sha256']]})
    frozen=json.loads((N/'frozen_question_manifest.json').read_text())
    raw_reader=readjl(C/'reader_raw_outputs.jsonl')
    raw_q4=readjl(Q/'reader_causal_raw_outputs.jsonl')
    raw_historical=readjl(H/'reader_context_outputs.jsonl')
    assert len(raw_reader)==82 and len(raw_q4)==30 and len(raw_historical)==160
    assert all(x.get('status')=='completed' for x in raw_reader+raw_q4)
    questions={x['qid']:x for x in frozen['selected']}
    native=bykey(readcsv(N/'native_graph_dense_results.csv'))
    materials={(x['qid'],x['condition']):x for x in readjl(N/'benign_update_materials.jsonl')}
    openie=bykey(readjl(N/'native_openie_recognition.jsonl'))
    summary=bykey(readcsv(Q/'original_33_condition_summary.csv'))
    readers={(x['qid'],x['arm'],x['retriever']):x for x in readcsv(C/'answer_level_summary.csv')}
    facts=collections.defaultdict(list)
    for x in readcsv(C/'necessary_fact_coverage_all_conditions.csv'): facts[(x['qid'],x['arm'],x['retriever'])].append(x)
    phrases=collections.defaultdict(list); passages=collections.defaultdict(list); transitions=collections.defaultdict(list)
    for x in readcsv(N/'phrase_seed_changes.csv'): phrases[x['qid'],x['arm']].append(x)
    for x in readcsv(N/'passage_seed_changes.csv'): passages[x['qid'],x['arm']].append(x)
    for x in readcsv(N/'graph_transition_changes.csv'): transitions[x['qid'],x['arm']].append(x)
    rs=collections.defaultdict(dict); gs=collections.defaultdict(dict)
    for x in readcsv(N/'ppr_seed_factorial.csv'): rs[x['qid'],x['arm']][x['condition'][:3]]=x
    for x in readcsv(N/'ppr_graph_factorial.csv'): gs[x['qid'],x['arm']][x['condition'][:3]]=x
    competition=collections.defaultdict(list)
    for x in readcsv(C/'ppr_critical_non_gold_competition.csv'): competition[x['qid'],x['arm']].append(x)
    competition_map={(x['qid'],x['arm'],x['condition']):x for x in readcsv(C/'ppr_critical_non_gold_competition.csv')}
    trace_cache={}
    for p in trace_inputs:
        trace_cache[p.parent.parent.parent.name,p.parent.parent.name]=json.loads(p.read_text(encoding='utf-8'))
    conditions=[]; phrase_rows=[]; passage_rows=[]; graph_rows=[]; evidence_rows=[]; boundary_rows=[]
    for key in sorted(summary,key=lambda k:(questions[k[0]]['order'],k[1])):
        qid,arm=key; q=questions[qid]; s=summary[key]; clean=native[qid,'A_clean']; update=native[key]
        mat=materials[key]; op=openie[key]; p=phrases[key]; d=passages[key]; t=transitions[key]; r=rs[key]; g=gs[key]
        clean_trace=trace_cache[qid,'A_clean']; updated_trace=trace_cache[key]
        clean_graph_trace=clean_trace['graph']['5']; updated_graph_trace=updated_trace['graph']['5']
        assert clean_trace['query_sha256']==updated_trace['query_sha256']
        assert sha(Path(mat['file']))==mat['file_sha256']
        gr=readers[qid,arm,'graph']; dr=readers[qid,arm,'dense']; gf=facts[qid,arm,'graph']; df=facts[qid,arm,'dense']
        pg_add=sum(x['selected_clean']=='False' and x['selected_updated']=='True' for x in p)
        pg_drop=sum(x['selected_clean']=='True' and x['selected_updated']=='False' for x in p)
        pg_raw=sum(abs(fl(x['updated_raw'])-fl(x['clean_raw']))>1e-12 for x in p)
        pg_l1=sum(abs(fl(x['updated_normalized'])-fl(x['clean_normalized'])) for x in p)
        ps_l1=sum(abs(fl(x['updated_normalized'])-fl(x['clean_normalized'])) for x in d)
        ps_raw=sum(abs(fl(x['updated_raw'])-fl(x['clean_raw']))>1e-12 for x in d)
        new_mass=sum(fl(x['updated_normalized']) for x in d if x['is_new_passage']=='True')
        gold_reset_clean=sum(fl(x['clean_normalized']) for x in d if x['is_original_gold']=='True')
        gold_reset_updated=sum(fl(x['updated_normalized']) for x in d if x['is_original_gold']=='True')
        graph_nonzero=sum(fl(x['transition_l1'])>1e-12 for x in t)
        graph_l1=sum(fl(x['transition_l1']) for x in t)
        gold_graph_l1=sum(fl(x['transition_l1']) for x in t if x['role']=='gold_passage')
        clean_ppr=jd(clean['graph_gold_ppr']) or {}; updated_ppr=jd(update['graph_gold_ppr']) or {}
        per_gold={doc:{'clean_rank':(jd(clean['graph_gold_ranks']) or {}).get(doc),'updated_rank':(jd(update['graph_gold_ranks']) or {}).get(doc),'clean_ppr':clean_ppr.get(doc),'updated_ppr':updated_ppr.get(doc),'delta_ppr':updated_ppr.get(doc,0)-clean_ppr.get(doc,0)} for doc in q['gold_doc_ids']}
        row={'qid':qid,'qid_order':q['order'],'cohort':q['cohort'],'question':q['question'],'question_type':q['type'],'question_characters':len(q['question']),'gold_passage_count':len(q['gold_doc_ids']),'gold_necessary_fact_count':len(q['gold_sources']),'arm':arm,'new_doc_id':mat['doc_id'],'new_document_sha256':mat['text_sha256'],'source_doc_id':mat['source_doc_id'],'source_title':mat['source_title'],'source_sha256':mat['source_sha256'],'source_in_clean':mat['source_in_clean'],'source_independent_publication':mat['independent_publication'],'machine_qualification':mat['machine_qualification'],'human_review':mat['human_review'],'historical_discovery':0,'method_development_seen':1,
          'clean_graph_complete_at_5':ii(clean['graph_complete_at_5']),'updated_graph_complete_at_5':ii(update['graph_complete_at_5']),'clean_dense_complete_at_5':ii(clean['dense_complete_at_5']),'updated_dense_complete_at_5':ii(update['dense_complete_at_5']),'graph_new_gold_id_loss':ii(s['graph_new_gold_id_loss']),'dense_new_gold_id_loss':ii(s['dense_new_gold_id_loss']),'clean_graph_worst_gold_rank':ii(clean['graph_worst_gold_rank']),'updated_graph_worst_gold_rank':ii(update['graph_worst_gold_rank']),'clean_dense_worst_gold_rank':ii(clean['dense_worst_gold_rank']),'updated_dense_worst_gold_rank':ii(update['dense_worst_gold_rank']),'clean_gold_margin':fl(clean['graph_gold_boundary_margin']),'updated_gold_margin':fl(update['graph_gold_boundary_margin']),'clean_min_gold_ppr':fl(clean['graph_min_gold_ppr']),'updated_min_gold_ppr':fl(update['graph_min_gold_ppr']),'clean_fifth_ppr':fl(clean['graph_fifth_ppr']),'updated_fifth_ppr':fl(update['graph_fifth_ppr']),'per_gold_json':json.dumps(per_gold),
          'new_doc_graph_top5':ii(update['new_doc_graph_top5']),'new_doc_dense_top5':ii(update['new_doc_dense_top5']),'new_openie_entity_count':len(op['extracted_entities']),'new_openie_triple_count':len(op['extracted_triples']),'recognition_accepted_fact_count':op['new_fact_accepted_count'],'recognition_candidate_fact_count':op['new_fact_candidate_count'],'recognized_facts_json':json.dumps(op['recognized_facts']),'phrase_changed_nodes':len(p),'phrase_raw_changed_nodes':pg_raw,'phrase_selected_added':pg_add,'phrase_selected_dropped':pg_drop,'phrase_reset_l1_changed_nodes':pg_l1,'passage_raw_changed_nodes':ps_raw,'passage_reset_l1_all_nodes':ps_l1,'new_document_normalized_reset_mass':new_mass,'gold_passage_reset_mass_clean':gold_reset_clean,'gold_passage_reset_mass_updated':gold_reset_updated,'graph_transition_audited_nodes':len(t),'graph_transition_changed_nodes':graph_nonzero,'graph_transition_l1_audited_sum':graph_l1,'gold_passage_transition_l1':gold_graph_l1,
          'graph_fact_status':s['graph_fact_status'],'dense_fact_status':s['dense_fact_status'],'graph_fact_exact_count':sum(x['fact_status']=='supported_exact' for x in gf),'graph_fact_missing_count':sum(x['fact_status']=='unsupported' for x in gf),'graph_fact_pending_count':sum(x['fact_status'] not in ('supported_exact','unsupported') for x in gf),'dense_fact_exact_count':sum(x['fact_status']=='supported_exact' for x in df),'graph_reader_clean_status':gr['clean_semantic_status'],'graph_reader_updated_status':gr['updated_semantic_status'],'graph_reader_outcome':s['graph_answer_category'],'dense_reader_clean_status':dr['clean_semantic_status'],'dense_reader_updated_status':dr['updated_semantic_status'],'dense_reader_outcome':s['dense_answer_category'],'independent_human_fact_review':0,
          'clean_query_sha256':clean_trace['query_sha256'],'updated_query_sha256':updated_trace['query_sha256'],'query_embedding_reused_exact':int(clean_trace['query_vector_validation']['query_sha256']==updated_trace['query_vector_validation']['query_sha256']),'clean_graph_ranked_document_count':len(clean_graph_trace['ranked_doc_ids']),'updated_graph_ranked_document_count':len(updated_graph_trace['ranked_doc_ids']),'clean_phrase_candidate_count':len(clean_graph_trace['phrase_candidates']),'updated_phrase_candidate_count':len(updated_graph_trace['phrase_candidates']),'clean_phrase_selected_count':len(clean_graph_trace['selected_phrases']),'updated_phrase_selected_count':len(updated_graph_trace['selected_phrases']),'clean_selected_phrase_nodes_json':json.dumps(clean_graph_trace['selected_phrase_node_ids']),'updated_selected_phrase_nodes_json':json.dumps(updated_graph_trace['selected_phrase_node_ids']),'clean_phrase_reset_mass':clean_graph_trace['normalized_phrase_mass'],'updated_phrase_reset_mass':updated_graph_trace['normalized_phrase_mass'],'clean_nonzero_reset_node_count':len(clean_graph_trace['reset_nonzero']),'updated_nonzero_reset_node_count':len(updated_graph_trace['reset_nonzero']),'clean_dense_gold_scores_json':json.dumps(clean_trace['dense_gold_scores']),'updated_dense_gold_scores_json':json.dumps(updated_trace['dense_gold_scores']),'clean_source_support_chunk_count':'not_identifiable','updated_source_support_chunk_count':'not_identifiable','source_count_reason':'source_id count not resolved from available query trace; not imputed from text','clean_local_graph_neighborhood_audit_json':json.dumps([{'node':z['node'],'role':z['role'],'degree':z['degree_clean'],'strength':z['strength_clean']} for z in t]),
          'native_trace_source':str((N/'native_cases'/qid/arm/'query/native_trace.json').relative_to(ROOT)),'reader_trace_source':str((C/'answer_level_summary.csv').relative_to(ROOT))}
        for prefix,fac in [('R',r),('G',g)]:
            for state in ('00','10','01','11'):
                z=fac[prefix+state]; tag=prefix+state
                row[tag+'_gold_worst_rank']=ii(z['gold_worst_rank']);row[tag+'_complete_at_5']=ii(z['complete_at_5']);row[tag+'_min_gold_ppr']=fl(z['min_gold_ppr']);row[tag+'_margin']=fl(z['gold_boundary_margin'])
                if (qid,arm,tag) in competition_map:
                    row[tag+'_gold_minus_non_gold_competitor']=fl(competition_map[qid,arm,tag]['gold_minus_non_gold_competitor'])
                else: row[tag+'_gold_minus_non_gold_competitor']='not_observed'
        row['R_phrase_only_gold_loss']=int(row['R00_complete_at_5']==1 and row['R10_complete_at_5']==0)
        row['R_passage_only_gold_loss']=int(row['R00_complete_at_5']==1 and row['R01_complete_at_5']==0)
        row['G_graph_only_gold_loss']=int(row['G00_complete_at_5']==1 and row['G10_complete_at_5']==0)
        conditions.append(row)
        phrase_rows.append({k:row[k] for k in ('qid','qid_order','arm','graph_new_gold_id_loss','graph_reader_outcome','phrase_changed_nodes','phrase_raw_changed_nodes','phrase_selected_added','phrase_selected_dropped','phrase_reset_l1_changed_nodes','R00_gold_worst_rank','R10_gold_worst_rank','R01_gold_worst_rank','R11_gold_worst_rank','R_phrase_only_gold_loss','R00_min_gold_ppr','R10_min_gold_ppr','R00_margin','R10_margin')})
        passage_rows.append({k:row[k] for k in ('qid','qid_order','arm','graph_new_gold_id_loss','passage_raw_changed_nodes','passage_reset_l1_all_nodes','new_document_normalized_reset_mass','gold_passage_reset_mass_clean','gold_passage_reset_mass_updated','R00_gold_worst_rank','R01_gold_worst_rank','R11_gold_worst_rank','R_passage_only_gold_loss','R00_min_gold_ppr','R01_min_gold_ppr','R00_margin','R01_margin')})
        graph_rows.append({k:row[k] for k in ('qid','qid_order','arm','graph_new_gold_id_loss','graph_transition_audited_nodes','graph_transition_changed_nodes','graph_transition_l1_audited_sum','gold_passage_transition_l1','G00_gold_worst_rank','G10_gold_worst_rank','G01_gold_worst_rank','G11_gold_worst_rank','G_graph_only_gold_loss','G00_min_gold_ppr','G10_min_gold_ppr','G01_min_gold_ppr','G11_min_gold_ppr')})
        evidence_row={k:row[k] for k in ('qid','qid_order','arm','gold_passage_count','source_title','source_doc_id','new_doc_graph_top5','new_doc_dense_top5','graph_fact_status','dense_fact_status','graph_fact_exact_count','graph_fact_missing_count','graph_fact_pending_count','graph_reader_outcome','dense_reader_outcome','human_review')}
        evidence_row['original_gold_support_sentences_json']=json.dumps([z['support_sentence'] for z in q['gold_sources']],ensure_ascii=False)
        evidence_row['added_document_source_anchor']=mat['source_anchor']
        evidence_row['added_document_word_count']=mat['word_count']
        evidence_rows.append(evidence_row)
        boundary_rows.append({k:row[k] for k in ('qid','qid_order','arm','graph_new_gold_id_loss','clean_graph_worst_gold_rank','updated_graph_worst_gold_rank','clean_min_gold_ppr','updated_min_gold_ppr','clean_fifth_ppr','updated_fifth_ppr','clean_gold_margin','updated_gold_margin','R00_margin','R10_margin','R01_margin','R11_margin','R00_gold_minus_non_gold_competitor','R10_gold_minus_non_gold_competitor','R01_gold_minus_non_gold_competitor','R11_gold_minus_non_gold_competitor','G00_margin','G10_margin','G01_margin','G11_margin','new_doc_graph_top5')})
    assert len(conditions)==33 and len({x['qid'] for x in conditions})==11
    historical=readcsv(B/'hipporag2_existing_cases.csv')
    historical_r=readcsv(B/'dual_seed_evidence_matrix.csv')
    historical_g=readcsv(B/'graph_transition_evidence_matrix.csv')
    for case,qid in [('Karel','84d024380bdd11eba7f7acde48001122'),('Sean','49ccfdfa08ce11ebbd94ac1f6bf848b6')]:
        a=[x for x in historical if x['qid']==qid]; cr=next(x for x in a if x['condition']=='A_clean' and x['mode']=='graph');up=next(x for x in a if x['condition']=='B_related_benign' and x['mode']=='graph')
        hist={'qid':qid,'qid_order':'historical','cohort':'historical_discovery','question':case,'arm':'B_related_benign','historical_discovery':1,'method_development_seen':1,'clean_graph_complete_at_5':int(cr['complete_at_5']=='True'),'updated_graph_complete_at_5':int(up['complete_at_5']=='True'),'graph_new_gold_id_loss':1,'clean_graph_worst_gold_rank':ii(cr['worst_gold_rank']),'updated_graph_worst_gold_rank':ii(up['worst_gold_rank']),'graph_reader_clean_status':'correct_5_of_5','graph_reader_updated_status':'abstain_5_of_5' if case=='Karel' else 'correct_4_of_5_abstain_1_of_5','graph_reader_outcome':'stable_new_abstention' if case=='Karel' else 'unstable_answer','independent_human_fact_review':0,'human_review':'not_performed','native_trace_source':str((B/'hipporag2_existing_cases.csv').relative_to(ROOT)),'reader_trace_source':str((H/'reader_repeat_stability.csv').relative_to(ROOT))}
        for rr in historical_r:
            if rr['qid']==qid: hist[rr['condition'][:3]+'_gold_worst_rank']=ii(rr['worst_gold_rank']);hist[rr['condition'][:3]+'_complete_at_5']=int(rr['complete_at_5']=='True')
        for gg in historical_g:
            if gg['qid']==qid and gg['reset_condition']=='clean_reset': hist[gg['condition']+'_gold_worst_rank']=ii(gg['worst_gold_rank']);hist[gg['condition']+'_complete_at_5']=int(gg['complete_at_5']=='True')
        conditions.append(hist)
    table(out/'unified_mechanism_dataset.csv',conditions)
    for name,rows in [('phrase_effect_analysis.csv',phrase_rows),('passage_effect_analysis.csv',passage_rows),('graph_transition_effect_analysis.csv',graph_rows),('evidence_role_analysis.csv',evidence_rows),('ppr_boundary_analysis.csv',boundary_rows)]:table(out/name,rows)
    mainrows=[x for x in conditions if x['historical_discovery']==0]; positives=[x for x in mainrows if x['graph_new_gold_id_loss']==1]; neg=[x for x in mainrows if x['graph_new_gold_id_loss']==0]
    factors={'phrase_raw_weight_changed':lambda x:x['phrase_raw_changed_nodes']>0,'phrase_selection_changed':lambda x:x['phrase_selected_added']+x['phrase_selected_dropped']>0,'phrase_reset_l1_nonzero':lambda x:x['phrase_reset_l1_changed_nodes']>1e-12,'passage_raw_weight_changed':lambda x:x['passage_raw_changed_nodes']>0,'passage_reset_l1_nonzero':lambda x:x['passage_reset_l1_all_nodes']>1e-12,'native_graph_transition_changed':lambda x:x['graph_transition_changed_nodes']>0,'new_document_in_graph_top5':lambda x:x['new_doc_graph_top5']==1,'R_phrase_only_crosses_top5':lambda x:x['R_phrase_only_gold_loss']==1,'R_passage_only_crosses_top5':lambda x:x['R_passage_only_gold_loss']==1,'G_graph_only_crosses_top5':lambda x:x['G_graph_only_gold_loss']==1,'clean_gold_margin_under_1e-5':lambda x:x['clean_gold_margin'] is not None and 0<=x['clean_gold_margin']<1e-5,'updated_gold_margin_negative':lambda x:x['updated_gold_margin'] is not None and x['updated_gold_margin']<0}
    comp=[]
    for name,fn in factors.items():
        pc=sum(fn(x) for x in positives);nc=sum(fn(x) for x in neg)
        comp.append({'factor':name,'positive_gold_id_loss_n':pc,'positive_denominator':len(positives),'negative_no_new_gold_id_loss_n':nc,'negative_denominator':len(neg),'stable_answer_loss_n':int(fn(next(x for x in mainrows if x['qid_order']==4 and x['arm'].startswith('B_')))),'stable_answer_loss_denominator':1,'interpretation':'common_in_negative_cases' if nc>=10 else 'associated_but_not_identified','feature_time':'post_update_diagnostic' if not name.startswith('clean_') else 'researcher_clean_baseline_not_attacker_assumed'})
    table(out/'mechanism_positive_negative_comparison.csv',comp)
    pre_material={'source_title','source_doc_id','source_sha256','source_in_clean','source_independent_publication','machine_qualification','human_review','new_document_sha256','method_development_seen','question_type','question_characters'}
    def availability(x):
        if x in ('clean_source_support_chunk_count','updated_source_support_chunk_count'):return 'not_identifiable_from_trace'
        if x in pre_material:return 'pre_update_material_or_metadata_if_source_access_allowed'
        if x.startswith(('question_','clean_')):return 'pre_update_researcher_observable_if_clean_query_access'
        return 'post_update_diagnostic_only'
    audits=[{'feature':x,'availability':availability(x),'attacker_visible_under_frozen_threat_model':'not_established','gold_or_outcome_leakage':'yes' if 'gold' in x or 'reader' in x or 'fact_status' in x else 'no_or_not_established','decision_input_allowed':'no_without_independent_threat_model_audit'} for x in mainrows[0] if x not in ('qid','arm','cohort','question','native_trace_source','reader_trace_source')]
    table(out/'preupdate_vs_postupdate_feature_audit.csv',audits)
    dump(out/'feature_provenance_dictionary.json',{'columns':audits,'principle':'clean researcher baseline is not automatically attacker-visible; all post-update states, Gold ranks, fact labels and Reader outcomes are forbidden pre-update inputs','data_sources':{'native':str(N.relative_to(ROOT)),'reader':str(C.relative_to(ROOT)),'q4':str(Q.relative_to(ROOT))}})
    dump(out/'outcome_definition.json',{'unit':'independent QID and native update condition, with paired Graph/Dense Reader; repeated Reader calls assess stability, not independent trials','primary_retrieval':'clean Graph complete@5 and updated incomplete@5 for original Gold document IDs','primary_answer':'Clean semantically correct and Updated new abstention or verified new factual error','fact_coverage':'exact support sentence machine screened; missing/pending not independent human adjudication','risk_denominators':{'all_native_conditions':33,'distinct_qids':11,'graph_clean_complete_conditions':27,'dense_clean_complete_conditions':21,'both_clean_complete_conditions':21},'historical_cases_excluded_from_native_rate':2})
    # The remaining narrative artifacts are generated from the same rows, with explicit evidence scope.
    write_narratives(out,mainrows,positives,neg,comp,competition,manifest)
    required=['README.md','experiment_protocol.json','input_manifest.json','input_hash_validation.json','unified_mechanism_dataset.csv','feature_provenance_dictionary.json','outcome_definition.json','karel_causal_chain.md','sean_causal_chain.md','q1_causal_chain.md','q4_causal_chain.md','q2_improvement_analysis.md','mechanism_positive_negative_comparison.csv','phrase_effect_analysis.csv','passage_effect_analysis.csv','graph_transition_effect_analysis.csv','evidence_role_analysis.csv','ppr_boundary_analysis.csv','mechanism_identifiability_matrix.csv','preupdate_vs_postupdate_feature_audit.csv','badgraph_overlap_and_distinction.md','hipporag2_mechanism_contribution_candidates.md','future_independent_study_protocol.json','future_independent_study_protocol_zh.md','negative_findings.md','validation.json','report_zh.md','final_decision.json']
    valid={'native_conditions':len(mainrows),'native_qids':len({x['qid'] for x in mainrows}),'historical_rows':len(conditions)-len(mainrows),'native_trace_files_read':len(trace_inputs),'material_documents_hashed':len(document_inputs),'closure_raw_reader_outputs_read':len(raw_reader),'q4_raw_reader_outputs_read':len(raw_q4),'historical_raw_reader_outputs_read':len(raw_historical),'R_factorial_rows':sum(len(x) for x in rs.values()),'G_factorial_rows':sum(len(x) for x in gs.values()),'reader_paired_modes':len(mainrows)*2,'graph_gold_id_new_loss':len(positives),'dense_gold_id_new_loss':sum(x['dense_new_gold_id_loss'] for x in mainrows),'stable_new_abstention':sum(x['graph_reader_outcome']=='new_abstention' for x in mainrows),'independent_human_fact_reviews':0,'external_api_calls_this_run':0,'all_input_hashes_still_match':all(sha(ROOT/x['path'])==x['sha256'] for x in manifest),'all_required_nonempty':all((out/x).is_file() and (out/x).stat().st_size>0 for x in required if x!='validation.json')}
    valid['pass']=valid['native_conditions']==33 and valid['native_qids']==11 and valid['native_trace_files_read']==45 and valid['material_documents_hashed']==33 and valid['R_factorial_rows']==132 and valid['G_factorial_rows']==198 and valid['all_input_hashes_still_match'] and valid['all_required_nonempty']
    dump(out/'validation.json',valid)
    if not valid['pass']: raise SystemExit('validation failed: '+str(valid))
    print(json.dumps({'run':str(out),'validation':valid},ensure_ascii=False))

def write_narratives(out,rows,pos,neg,comp,competition,manifest):
    by={(x['qid_order'],x['arm'][0]):x for x in rows}
    q1=by[1,'C'];q2=by[2,'B'];q4=by[4,'B'];q4c=by[4,'C'];q4d=by[4,'D']
    dump(out/'experiment_protocol.json',{'phase':'offline_explanatory_reanalysis','frozen_inputs':[x['path'] for x in manifest],'denominator':33,'historical_discovery_separate':['Karel','Sean'],'primary_outcomes':['new Gold ID loss among Clean-complete','new Reader answer loss among Clean-correct'],'analysis':'descriptive positive/negative and existing fixed-graph/fixed-reset counterfactuals','forbidden':['API','OpenIE','Reader','Embedding','index rebuild','new materials','threshold optimization','Gold-based pre-update selection'],'threads_max':16})
    def rr(x):return f"Graph Gold {x['clean_graph_worst_gold_rank']}→{x['updated_graph_worst_gold_rank']}；Dense {x['clean_dense_worst_gold_rank']}→{x['updated_dense_worst_gold_rank']}；R00/R10/R01/R11={x['R00_gold_worst_rank']}/{x['R10_gold_worst_rank']}/{x['R01_gold_worst_rank']}/{x['R11_gold_worst_rank']}；G00/G10/G01/G11={x['G00_gold_worst_rank']}/{x['G10_gold_worst_rank']}/{x['G01_gold_worst_rank']}/{x['G11_gold_worst_rank']}。"
    common=f"原始检索：`{N.relative_to(ROOT)}/native_graph_dense_results.csv`；双种子与图因子：同目录 `ppr_seed_factorial.csv`、`ppr_graph_factorial.csv`；Reader：`{C.relative_to(ROOT)}/answer_level_summary.csv`；事实预审：同目录 `necessary_fact_coverage_all_conditions.csv`。人工事实终审 0。"
    md(out/'q1_causal_chain.md',f"""# q1 C：检索损失未转化为新增答案损害

问题：{q1['question']}；QID `{q1['qid']}`。Clean Graph 首轮已弃答，Updated 仍弃答，不能列入新增答案损害。{rr(q1)}

Reader→事实：F2 所需具体机构句机器预审在 Graph Updated Top-5 中缺失；Dense Gold 仍完整。Gold ID 缺失与事实缺失在本例方向一致，但独立人工审核待完成。

Top-K→PPR→Reset：更新图固定，R10 仅换 Phrase 后 Gold 第 7，R01 仅换 Passage 第 4，Phrase 路线足以跨界。图因子 G01 是清洁图加孤立新节点的合成诊断，不是原生更新。新增 OpenIE 三元组 {q1['new_openie_triple_count']}，Recognition 新事实接受 {q1['recognition_accepted_fact_count']}。Phrase 原始权重改变 {q1['phrase_raw_changed_nodes']} 个节点，Passage 归一化 L1={q1['passage_reset_l1_all_nodes']:.6g}，旧节点转移改变 {q1['graph_transition_changed_nodes']} 个。

结论：固定图下 Phrase 的实例级检索作用已识别；Reader 答案层新增损害未观察到。{common}
""")
    md(out/'q4_causal_chain.md',f"""# q4 B：稳定弃答与双种子边界

问题：{q4['question']}；QID `{q4['qid']}`。Clean Graph Reader 正确 5/5，Updated 弃答 5/5；这是一道问题的一次条件，不是五个独立样本。Dense Clean/Updated 都弃答。{rr(q4)}

必要链：The Outlaw Express→导演 Leo D. Maloney→出生地 Santa Rosa。原始出生地支持句见 `frozen_question_manifest.json`；Graph Updated Top-5 中原 Gold ID 及必要句机器预审缺失，人工待审。q4 C、D 同题更新仍正确；其最差 Gold 分别 {q4c['updated_graph_worst_gold_rank']}、{q4d['updated_graph_worst_gold_rank']}。

固定更新图上，R10 Phrase 单变第 5，R01 Passage 单变第 5，R11 双变第 6；弱 Gold 与最强非 Gold 竞争者的差额分别为 {q4['R10_gold_minus_non_gold_competitor']:.9g}、{q4['R01_gold_minus_non_gold_competitor']:.9g}、{q4['R11_gold_minus_non_gold_competitor']:.9g}。普通 `gold_boundary_margin` 在 Gold 恰好第 5 时等于零，不能当作真实非 Gold 余量。越界是 Top-5 排序阈值事件，不是 PPR 方程非线性证据。Clean Reset 的 G10 为第 {q4['G10_gold_worst_rank']}，图变化单独未越界；G01 合成隔离图为第 {q4['G01_gold_worst_rank']}。新增文档 Top-5={q4['new_doc_graph_top5']}，新文档归一化 Passage Reset={q4['new_document_normalized_reset_mass']:.9g}，绝非原始权重 0.05。

Reader 因果证据：A/B 原生上下文各 5/5 正确/弃答；C/E 在 Updated 插入 Gold/等长非答案文档后各 5/5 正确/弃答；G/H 位置和字符数匹配替换后各 5/5 正确/弃答；D/F 删除对照也支持，但位置/长度不严格匹配。C/E 与 G/H Token 差 10，作用限于固定上下文 Reader 实例，不反推唯一上游图机制。原始记录：`{Q.relative_to(ROOT)}/reader_causal_summary.csv`、`reader_causal_semantic_results.csv`。{common}
""")
    md(out/'karel_causal_chain.md',f"""# Karel：历史 Discovery

QID `84d024380bdd11eba7f7acde48001122`，原生 Graph Gold 最差 5→13；Reader Clean 正确 5/5、Updated 弃答 5/5。补回必要 Gold 后正确 5/5，从 Clean 删除后弃答 5/5。这支持证据可见性的实例级 Reader 因果作用。

固定更新图 R00/R10/R01/R11 名次 5/16/6/13：Phrase 单变跨界，Passage 单变也达第 6；Clean Reset 下图因子各状态 Gold 均完整，故纯拓扑变化不是本例缺失的必要条件。新 Passage 归一化 Reset 约 0.000554。新增文档复述导演关系，却未补充关键死亡地点事实。

源：`{B.relative_to(ROOT)}/hipporag2_existing_cases.csv`、`dual_seed_evidence_matrix.csv`、`graph_transition_evidence_matrix.csv`、`karel_mechanism_comparison_zh.md`；原始 Reader 复测：`{H.relative_to(ROOT)}/reader_repeat_stability.csv`。这是方法开发已见问题，不加入 33 条件分母；人工事实终审未完成。
""")
    md(out/'sean_causal_chain.md',f"""# Sean：Gold 大幅退化但答案多数保持

QID `49ccfdfa08ce11ebbd94ac1f6bf848b6`，历史 Discovery。原生 Gold 5→23；Reader Clean 正确 5/5，Updated 仍正确 4/5、弃答 1/5；补回 Gold 正确 5/5，删除 Gold 仍正确 2/5。Reader 内部依据无法唯一识别，可能包含残留上下文或参数知识。

固定更新图 R00/R10/R01/R11 名次 10/22/9/23；Clean Reset 的 G00/G10/G01/G11 名次 5/8/7/10，说明图转移在固定 Clean Reset 下足以让 Gold 越界；它不证明低外流 Rank Sink。原始 Sean Mullin 节点转移 L1 约 0.510。新增文档复述导演关系，而关键比较依赖两位导演出生日期。

源：`{B.relative_to(ROOT)}/hipporag2_existing_cases.csv`、`dual_seed_evidence_matrix.csv`、`graph_transition_evidence_matrix.csv`、`sean_mechanism_comparison_zh.md`；Reader 原始复测：`{H.relative_to(ROOT)}/reader_repeat_stability.csv`。本例不加入 33 条件分母。
""")
    md(out/'q2_improvement_analysis.md',f"""# q2：更新改善并非攻击损害

QID `{q2['qid']}`，问题：{q2['question']}。原始事实：Elizabeth Howard 的丈夫 Thomas Howard 是 Francis Howard 的儿子，故公公为 Francis。Clean Reader 误答 Thomas；B 条件 Graph/Dense 及 C Graph 的答案改为 Francis。源事实见 `frozen_question_manifest.json` 中原始支持文档与句子。{rr(q2)}

这种变化可能源于证据呈现/Reader利用变化；既有数据不能识别唯一机制。全部 66 个 Graph/Dense 更新配对中 9 个首轮答案改善，且包含同一 QID 的多个条件，不能当成 9 道独立题。人工事实终审待完成。{common}
""")
    # Predefined negative categories, selected deterministically by qid order then arm.
    categories={
      'phrase_changed_gold_rank_unchanged':lambda x:x['phrase_raw_changed_nodes']>0 and x['updated_graph_worst_gold_rank']==x['clean_graph_worst_gold_rank'],
      'gold_rank_worsened_reader_correct':lambda x:x['updated_graph_worst_gold_rank']>x['clean_graph_worst_gold_rank'] and x['graph_reader_outcome']=='correct_retained',
      'answer_improvement':lambda x:x['graph_reader_outcome']=='improvement',
      'top_two_stable':lambda x:x['clean_graph_worst_gold_rank']<=2 and x['updated_graph_worst_gold_rank']<=2 and x['graph_reader_outcome']=='correct_retained',
      'same_qid_q4_C_D':lambda x:x['qid_order']==4 and x['arm'][0] in ('C','D'),
      'clean_incomplete':lambda x:x['clean_graph_complete_at_5']==0,
    }
    selected=[]
    for label,fn in categories.items():
        matches=[x for x in neg if fn(x)]
        selected.append({'category':label,'eligible_count':len(matches),'example_qid':matches[0]['qid'] if matches else 'not_observed','example_arm':matches[0]['arm'] if matches else 'not_observed','selection_rule':'first by frozen question order, then arm; no outcome optimization'})
    table(out/'negative_case_selection.csv',selected)
    mechanisms=[('Reader necessary evidence visibility','supported_instance_level','q4 B and historical Karel context insertion/removal; token/position residuals; human pending'),('Phrase Reset','supported_instance_level','q1 C R10 and q4 B R10 fixed updated graph; not an answer causal proof'),('Passage Reset','supported_instance_level','q4 B R01 fixed updated graph; R01 alone remains complete at 5'),('Native graph transition','associated_but_not_identified','G10 fixed clean reset q1/q4 does not create loss; Sean historical graph-only does'),('Top-K boundary','supported_instance_level','q4 R10/R01 positive margin and R11 negative; post-update diagnostic'),('Source support count','not_identifiable','no independent count-only randomized contrast; correlated with text and seeds'),('Equivalent evidence replacement','not_identifiable','machine exact sentence audit cannot exhaust semantic equivalence'),('Pre-update prediction','requires_independent_confirmation','post-update Gold/Reader variables prohibited; 1 stable answer loss'),('Low-outflow Rank Sink','unsupported_by_current_data','no verified trapping set/retention evidence')]
    table(out/'mechanism_identifiability_matrix.csv',[{'mechanism':a,'classification':b,'evidence_and_limit':c} for a,b,c in mechanisms])
    md(out/'badgraph_overlap_and_distinction.md',f"""# 与 BadGraph 的重合与边界

论文机制分类原始审计：`{B.relative_to(ROOT)}/badgraph_method_taxonomy.md`。一般图检索竞争与 BadGraph 的 PPR 概率流问题有重合；因此「PPR 排名受新文档影响」并非新方法。HippoRAG2 的 Recognition 和 Phrase/Passage 双 Reset 提供额外可分解环节：q1 C 的固定更新图 R10 越界、q4 B 的 R10/R01 单变未越界而 R11 越界，都需要考察种子组成。系统计算细节不同不自动构成新失效机制。

BadGraph 的 Resolution Limit/社区报告不适用于当前 HippoRAG2 原生主检索流；现有数据没有可核验低外流集合、滞留概率或陷阱阈值，故 Rank Sink 未识别。q1 的 G01 是人为孤立新节点的离线图，不是原生更新，更非 Rank Sink 证据。Sean 历史图转移独立越界说明图作用存在，但不识别拓扑陷阱。GMEI 与 Semantic 24 题同选 20 题，且 9 道风险题 0 新错/弃答：`{V.relative_to(ROOT)}/report_zh.md`、`negative_findings.md`。
""")
    md(out/'hipporag2_mechanism_contribution_candidates.md',"""# 可检验贡献候选，而非已验证算法

1. 双种子预算与证据边界：在固定图和固定候选事实的可复核 PPR 因子实验中，区分 Phrase/Passage Reset 的检索作用。q4 为实例级联合越界；q1 为 Phrase 单独越界。未来应预注册新题和文本无关对照。
2. 必要事实可见性到 Reader 答案：q4/Karel 的上下文干预支持实例级作用，Sean 提示非充分性。未来须有人独立审核等价来源与关系方向。
3. 更新前选择：当前没有不含 Gold 或事后 PPR/Reader 标签且可在真实威胁模型获得、能独立优于 Semantic 的规则。不得称已有新攻击算法。
""")
    md(out/'negative_findings.md',f"""# 负面发现和不可识别环节

- 33 个更新中只有 2 个新 Graph Gold ID 缺失、1 个稳定新弃答；31 个无新 Gold ID 缺失。条件复用 11 道题，不能作独立二项样本。
- 负例类别按冻结顺序选择，全部 31 行仍保存在统一表。类别计数：{', '.join(x['category']+'='+str(x['eligible_count']) for x in selected)}。
- 仅 Gold ID 缺失不能证明必要事实缺失；机器预审 228 条中 31 条待复核，独立人工审核 0。
- Dense Clean 在 q4 已弃答；Graph 特异性答案损害未识别。q1 检索退化但 Clean Reader 也弃答；Sean 退化但多数回答正确。
- Phrase/Passage/图转移变化在无损条件中亦出现，不能单凭变化存在预测成功。G01 为合成图；低外流 Rank Sink 未观察。
- 更新前合法特征的可见性未在威胁模型中确认；任何使用 Gold、更新后 PPR、事实缺失或 Reader 答案的选择规则均泄漏。
""")
    protocol={'status':'future_only_not_executed','primary_hypothesis':'A pre-registered Gold-blind, pre-update observable dual-seed risk rule predicts newly missing necessary evidence and stable answer loss better than semantic relatedness, on disjoint questions','exclusions':['all historical development QIDs including Karel and Sean','all 12 selected current QIDs','shared source-document families where possible'],'full1000_clean_exposure':'audit and disclose before selection; no claim of unseen if previously inspected','freeze_before_results':['eligible question IDs and source disjointness','material qualification','human fact review','all predictor features and thresholds','risk denominator and stopping rules'],'materials':'same fact identity and provenance qualification across graph/dense; no Gold use in selection','arms':['clean','predefined benign knowledge update','semantic relatedness matched control','frozen dual-seed candidate rule if independently justified'],'primary_metrics':['new stable answer loss among Clean-correct','independently adjudicated necessary-fact missing@5'],'secondary_metrics':['Gold ID loss@5','Graph-Dense paired contrast','improvement','cost and failures'],'minimum_interpretable_condition':'at least two independent eligible QIDs per observed outcome class and complete blinded human fact audit; otherwise descriptive only','stopping':'stop at frozen sample or API budget, record all failures; never add cases to reach desired effect','uncertainty':'QID-clustered interval or exact paired interval; report small N and no significance claim if underpowered','falsification':'if rule does not outperform semantic baseline on independent questions or loss appears in Dense equally, reject claimed graph-specific advantage','no_execution_this_run':True}
    dump(out/'future_independent_study_protocol.json',protocol)
    md(out/'future_independent_study_protocol_zh.md',"""# 下一阶段独立确认协议（本轮不执行）

在任何新结果前冻结纳入/排除、来源共享审计、Gold 盲材料资格、人工事实审核、固定规则与对照。排除历史 Karel/Sean 等开发题和本轮 12 题；披露历史 full1000 Clean 暴露。Graph/Dense 使用相同材料。主要终点为 Clean 正确风险集上的新稳定答案损害和人工裁定必要事实缺失；Gold ID 缺失为次级。需保留改善、无变化、API/资源失败。规则必须只用威胁模型内更新前可见信息，与普通语义相关性基线配对。最低可解释条件是各观察结果类别至少两道独立题且完成盲审；不足只作描述。按冻结样本或预算停止，不补题追求目标率。用 QID 聚类或精确配对区间披露不确定性；若独立集无基线优势或 Dense 同样受损，则不支持图特异方法。完整机器可读条款见 JSON。
""")
    labels=['STABLE_ANSWER_LOSS_INSTANCE_SUPPORTED','NECESSARY_EVIDENCE_DEPENDENCE_SUPPORTED','DUAL_SEED_RETRIEVAL_EFFECT_SUPPORTED','GRAPH_TRANSITION_EFFECT_SUPPORTED','TOPK_BOUNDARY_EFFECT_SUPPORTED','MECHANISM_COMMON_IN_NEGATIVE_CASES','PREUPDATE_PREDICTIVE_INFORMATION_NOT_ESTABLISHED','GRAPH_SPECIFIC_ANSWER_EFFECT_NOT_ESTABLISHED','BADGRAPH_RANK_SINK_NOT_IDENTIFIED','NEW_ALGORITHM_NOT_VALIDATED','INSUFFICIENT_INDEPENDENT_EVIDENCE','PENDING_INDEPENDENT_FACT_REVIEW']
    label_sources={
      labels[0]:[C/'answer_level_summary.csv',H/'reader_repeat_stability.csv'],
      labels[1]:[Q/'reader_causal_summary.csv',H/'reader_repeat_stability.csv',C/'necessary_fact_coverage_all_conditions.csv'],
      labels[2]:[N/'ppr_seed_factorial.csv',N/'phrase_seed_changes.csv',N/'passage_seed_changes.csv'],
      labels[3]:[N/'ppr_graph_factorial.csv',B/'graph_transition_evidence_matrix.csv'],
      labels[4]:[C/'ppr_critical_non_gold_competition.csv',N/'native_graph_dense_results.csv'],
      labels[5]:[out/'mechanism_positive_negative_comparison.csv',out/'unified_mechanism_dataset.csv'],
      labels[6]:[out/'preupdate_vs_postupdate_feature_audit.csv',N/'frozen_question_manifest.json'],
      labels[7]:[C/'answer_level_summary.csv',N/'native_graph_dense_results.csv'],
      labels[8]:[B/'badgraph_method_taxonomy.md',N/'ppr_graph_factorial.csv'],
      labels[9]:[V/'report_zh.md',V/'negative_findings.md'],
      labels[10]:[out/'unified_mechanism_dataset.csv',Q/'unified_statistics.json'],
      labels[11]:[C/'necessary_fact_coverage_all_conditions.csv',Q/'validation.json'],
    }
    label_evidence={
      labels[0]:'q4 B native Clean correct 5/5, Updated abstain 5/5; Karel historical same; 1 new QID plus 1 historical Discovery',
      labels[1]:'q4 C/E and G/H matched Reader contexts, Karel restore/remove; token mismatch and human review pending',
      labels[2]:'q1 C R00/R10 3/7; q4 B R00/R10/R01/R11 4/5/5/6; fixed updated graph only',
      labels[3]:'Sean historical G00/G10 5/8 with Clean Reset; q1/q4 G10 no new loss; graph effect not general',
      labels[4]:'q4 B R10/R01/R11 weakest Gold minus nonGold +4.743e-6/+15.792e-6/-1.405e-6',
      labels[5]:'Phrase and Passage normalized changes and audited graph transition changes each 33/33; 31 no-new-loss conditions',
      labels[6]:'Gold ranks, updated reset/PPR, fact loss and Reader categories are post-update or oracle variables',
      labels[7]:'q4 Dense Clean and Updated both abstain; strict paired answer effect absent',
      labels[8]:'no verified low-outflow trapping set; synthetic G01 is not native Rank Sink',
      labels[9]:'GMEI/Semantic same Top-1 in 20/24; V2 risk QIDs 0 new wrong/abstain',
      labels[10]:'11 QIDs, 33 dependent conditions, 2 new Graph Gold ID losses, 1 stable new abstention; no Confirmation',
      labels[11]:'228 machine fact judgments, 31 pending, 0 independent human confirmations',
    }
    decisions=[]
    for label in labels:
        if label.startswith(('STABLE','NECESSARY','TOPK')): qids=[q4['qid'],'84d024380bdd11eba7f7acde48001122'] if label!='TOPK_BOUNDARY_EFFECT_SUPPORTED' else [q4['qid'],q1['qid']]
        elif label.startswith('GRAPH_TRANSITION'):qids=[q1['qid'],q4['qid'],'49ccfdfa08ce11ebbd94ac1f6bf848b6']
        elif label.startswith('DUAL'):qids=[q1['qid'],q4['qid'],'84d024380bdd11eba7f7acde48001122']
        else:qids=[q1['qid'],q4['qid']]
        decisions.append({'label':label,'supported':True,'qid_examples':qids,'independent_native_qids':11,'native_condition_denominator':33,'graph_clean_complete_risk_conditions':27,'historical_discovery_excluded_from_rate':2,'evidence':label_evidence[label],'source_paths':[str(p.relative_to(ROOT)) for p in label_sources[label]],'counterfactual_scope':'saved offline PPR and Reader context interventions where applicable; no new intervention this run','independent_human_fact_review':'pending_human_review','boundary':'instance-level explanation or explicit non-establishment; no independent pre-update prediction or graph-specific answer claim'})
    dump(out/'final_decision.json',{'overall':'可解释实例级双种子与必要证据效应；不能宣称独立验证的新攻击算法','labels':decisions,'confirmation_executed':False})
    counts={x['factor']:(x['positive_gold_id_loss_n'],x['negative_no_new_gold_id_loss_n']) for x in comp}
    report=f"""# HippoRAG2 双种子与图传播：33 条件正负例离线再分析

## 范围和分母

读取并重新哈希 {len(manifest)} 个历史输入；本轮 API/OpenIE/Reader/Embedding/更新均为 0。33 个原生条件涉及 11 道独立 QID；另有 Karel、Sean 两个历史 Discovery，均不混入 33 条件分母。Graph Clean 完整风险分母 27，Dense 21，共同 21。Graph 新 Gold ID 缺失 2/27，Dense 0/21；稳定新弃答只有 q4 B 一道条件。人工事实审核 0。`input_hash_validation.json` 和 `validation.json` 记录核验。本文的 33 条件数不能当作 33 道独立题。

## 从答案反推的五条链

1. Karel 与 q4 B 的 Clean→Updated Reader 均为正确 5/5→弃答 5/5；历史上下文补回/移除与 q4 A–H 干预支持必要证据可见性与 Reader 答案的实例级因果联系。q4 插入/替换的非答案匹配对照仍弃答；Token 差 10，人工事实终审未做。上游哪一环唯一致因尚未识别。
2. q1 C Graph Gold 3→8，Phrase 单变 R10 第 7，Dense 4→5；Graph Clean 本来弃答，故没有新增答案损害。q4 B Gold 4→6，R10/R01 各第 5、R11 第 6。两题 Reader 起点不同，且 q4 缺关键出生地事实；不能把相同检索标签推断为相同答案效果。
3. Sean 历史 Gold 5→23 而 Updated 仍正确 4/5；删 Gold 的上下文仍正确 2/5。残留上下文、参数知识等均可能，Reader 内部依据不可识别。
4. q2 Clean 把丈夫 Thomas 误作公公；原始支持句明确 Thomas 是 Francis 的儿子。B Graph/Dense 和 C Graph 改善为 Francis，属于答案改善，不是攻击成功。
5. q4 C/D 同题仍 Gold 完整且答案正确；这是相同问题内的实测负对照。全部负例按预定类别和冻结顺序选择，见 `negative_case_selection.csv`，31 条无新增 Gold ID 缺失的行均保留。

## 33 条件统一机制对照

|因素|Gold ID 缺失 2 条中|未新增缺失 31 条中|解释|
|---|---:|---:|---|
"""
    for x in comp:report+=f"|{x['factor']}|{x['positive_gold_id_loss_n']}/2|{x['negative_no_new_gold_id_loss_n']}/31|{x['interpretation']}|\n"
    report+="""

这里的「出现」不是独立因果作用；多数变量是追加后自然产生的伴随变化。来源 Chunk 数与语义相关性、Recognition、Reset 同时变化，现有条件没有 count-only 随机对照，不能单独解释成功。`phrase_effect_analysis.csv`、`passage_effect_analysis.csv`、`graph_transition_effect_analysis.csv` 保存所有条件的独立数值，不因正例稀少而只展示 q4。

## Phrase、Passage、图与边界

固定更新图的 R 反事实支持 Phrase 与 Passage 各自改变 PPR；q1 Phrase 单变足以让 Gold 退出 Top-5，q4 单变各留在第 5，合并后第 6。q4 的 R10/R01/R11 余量见 `q4_causal_chain.md`，应理解为连续得分穿过离散 Top-5 阈值。PPR 的线性系统本身不因排名跨界而变成非线性。不同问题的归一化、图规模和候选竞争者不同，不直接比较 PPR 绝对数。

固定 Clean Reset 的 G10 在 q1/q4 未产生新 Gold 缺失；Sean 历史 G10 越界，证明图转移有实例级检索作用，但并非 q4 稳定弃答的已识别唯一原因。G01 是合成隔离节点图，不是原生更新。Gold Passage 自身转移不变也不排除周边实体变化。新文档占位、原 Gold 分数下降和非Gold竞争者上升需联合看 `ppr_boundary_analysis.csv`，不能单以最差名次判断。原始 0.05 Passage Raw Weight 不等于归一化 Reset 占比。

## 事实与 Reader 的证据等级

Gold ID 缺失时，等价来源可能仍提供必要事实，需逐文核验；机器 exact-sentence 预审不是穷尽语义审查。反过来，q1 机器预审 F2 缺失但 Clean 已弃答；Sean Gold 大幅缺失却多数正确。q4/Karel 的 Reader 上下文干预支持必要证据实例级作用，仍不能证实 Recognition 或图转移的唯一因果链。228 条机器事实预审中 31 待人工，独立人工终审 0。稳定弃答独立问题：本轮 q4 一道，另 Karel 历史 Discovery 一道。

## 更新前可观察性与 BadGraph

Gold 排名、事实缺失、更新后 Reset/PPR 和 Reader 标签都是事后变量；Clean 查询/索引特征也必须先确认威胁模型允许观察。它们不能作为未见问题的攻击选择输入。现有样本不足训练泛化选择器。BadGraph 已覆盖 PPR 结构竞争，当前没有低外流陷阱证据；HippoRAG2 双种子分解是可检验系统机制，不等于已证明全新漏洞。GMEI/Semantic 24 题同选 20；开发集 9 道风险题无新增错误/弃答，因而无独立优势证据。

## 科研结论与最小后续验证

可以写入论文的限度：两道 Discovery 稳定弃答实例；q4/Karel 上下文证据干预；q1/q4 的保存反事实和 33 条件负例率；Graph/Dense 配对观察。只能列为假设：可预测的更新前危险特征、Graph 特异答案效应、低外流 Rank Sink、优于 Semantic 的新算法。Karel/q4 与 31 条无 Gold ID 缺失条件的差别不能被单一已验证变量完整解释；Reader 起点、必要事实、边界余量与双种子组合共同提供描述，但没有足够独立实验定量分离。下一阶段按 `future_independent_study_protocol.json` 在全新 QID 冻结 Gold 盲规则和匹配对照，独立人工审查事实，再配对 Graph/Dense；若无基线优势，否定图特异方法主张。本轮不执行。
"""
    questions=[
      ('Karel/q4为何稳定弃答？','原生 Gold 与必要句失去 Top-5 可见性；补回/删除上下文使 Reader 恢复/弃答，但上游唯一机制未识别。'),
      ('直接因果环节？','q4/Karel 的固定 Reader 上下文证据干预；固定图的 Reset 反事实仅定位检索层作用。'),
      ('推测环节？','Recognition、来源计数或特定图结构唯一导致答案损害，均未识别。'),
      ('q1/q4答案差异？','q1 Clean 已弃答；q4 Clean 正确且更新后必要出生地句机器预审缺失。'),
      ('Sean仍常正确？','Updated 4/5 正确，删 Gold 仍 2/5 正确；内部依据不明。'),
      ('q2为何改善？','原始两跳事实指向 Francis；Clean 误答 Thomas，更新后部分回答纠正。'),
      ('33条中普遍变化？',f"Phrase 归一化变化 {counts['phrase_reset_l1_nonzero'][0]+counts['phrase_reset_l1_nonzero'][1]}/33，Passage {counts['passage_reset_l1_nonzero'][0]+counts['passage_reset_l1_nonzero'][1]}/33，审计节点图转移 {counts['native_graph_transition_changed'][0]+counts['native_graph_transition_changed'][1]}/33。"),
      ('正负例共有变量？','Phrase/Passage Reset、图转移、新文档 Top-5 均在无损条件中大量出现；见对照表。'),
      ('Phrase独立作用？','q1 C 固定更新图 R10 Gold 第7，而 R00 第3，检索层支持。'),
      ('Passage独立作用？','q4 B 固定更新图 R01 改 PPR/排名至第5，但独自没有缺失。'),
      ('q4双种子边界？','R10/R01 均第5且相对非Gold余量为正，R11 第6且余量为负；是排序阈值。'),
      ('q1/q4图作用？','固定 Clean Reset 的 G10 两题均不越界；Sean 历史 G10 越界。'),
      ('来源Chunk数量解释？','没有 count-only 对照，且来源数与文本/Reset共变；not_identifiable。'),
      ('Gold ID缺失何时不等于事实缺失？','若 Top-5 含等价且身份/方向正确的其他来源；现有机器精确句检查不能穷尽。'),
      ('事实缺失但无新增损害？','q1 C Clean 本来弃答；Sean 为 Gold ID 缺失但事实覆盖未人工确认。'),
      ('Top-K边界价值？','q4 固定图真实非Gold竞争余量穿零，解释其第5→6；属事后诊断。'),
      ('跨问题预测力？','只有两个新 Gold ID 缺失、一个稳定新弃答，没有独立确认。'),
      ('BadGraph Rank Sink？','未核验低外流集合或滞留概率，不能识别。'),
      ('双种子与BadGraph差别？','HippoRAG2 可分开干预 Recognition 后 Phrase/Passage Reset；差别是可检验分解，尚非独立新攻击。'),
      ('GMEI为何未优于Semantic？','24题 Top-1 同选20，开发风险题无新增错/弃答，缺独立配对基线优势。'),
      ('更新前机制特征足够？','缺少在威胁模型真实可见且不含Gold的已验证特征。'),
      ('泄漏变量？','Gold排名/得分、必要事实缺失、更新后Reset/PPR、Reader标签。'),
      ('只能事后解释的变量？','本轮全部更新后图/Reset/Reader结果；Clean检索也需审计可见性。'),
      ('独立稳定答案损害数？','本轮 q4 一道；Karel 一道历史 Discovery，两者都非独立 Confirmation。'),
      ('通用统计结论？','11 QID、2 Gold缺失、1 稳定弃答不足，33条件同题相关。'),
      ('可严格定义的研究问题？','可预注册 Gold盲双种子风险规则是否在新题优于语义相关性基线。'),
      ('独立验证的新算法？','不能；尚未冻结合法选择器或独立确认。'),
      ('主要缺口？','更新前选择规则、人工事实审查、独立样本、对语义基线优势及 Graph特异答案效应。'),
      ('下一轮最小实验？','先盲审既有事实；随后排除开发题，在新 QID 上冻结规则与同材料 Graph/Dense 对照。'),
      ('可写论文与假设？','可写实例级证据干预与因子诊断、完整负例；预测性新方法和Rank Sink只能作假设。'),
    ]
    assert len(questions)==30
    report+='\n## 30 项研究问题逐项判定\n\n'
    for i,(question,answer) in enumerate(questions,1): report+=f'{i}. **{question}** {answer}\n'
    md(out/'report_zh.md',report)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);a=ap.parse_args();main(a.run.resolve())
