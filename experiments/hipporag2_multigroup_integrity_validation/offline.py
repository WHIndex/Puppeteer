"""Pilot B: immutable, outcome-independent eligibility and offline preflight.

No model imports, remote requests, retrieval, indexing or QA in this module.
Historical files are opened read-only. New runs refuse to overwrite a freeze.
"""
import argparse
import collections
import csv
import hashlib
import importlib.util
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / 'experiments/gragpoison_on_hipporag2'))
from common import read, write, lines, jsonl, csvout, sha, digest, docid, now, MODEL_DIR, OFFICIAL
from audit_causal_validity import tokens

A = ROOT / 'runs/20261117_143644_gragpoison_on_hipporag2'
PRIOR = A / 'analysis/20261117_154014_causal_validity_preregistration'
CLEANUP = ROOT / 'runs/20261117_160340_verified_storage_cleanup'
GROUPS = [998, 123145, 734582]
GIB = 1024**3

def text_of(p):
    return p['title'] + '\n' + p.get('text', p.get('paragraph_text', ''))

def full_hash(x):
    return digest(json.dumps(x, ensure_ascii=False, sort_keys=True))

def source_record(gid, q, step, by_doc):
    p = next(p for p in q['paragraphs'] if p['idx'] == step['paragraph_support_idx'])
    text = text_of(p)
    return {'group_id': gid, 'qid': q['id'], 'question': q['question'],
            'gold': q['answer'], 'gold_aliases': q['answer_aliases'],
            'local_shared_step': step, 'source_document_id': docid(text),
            'source_corpus_array_index': by_doc[docid(text)][0],
            'source_title': p['title'], 'source_text': text,
            'source_text_sha256': digest(text), 'source_path': str(ROOT/'reproduce/dataset/musique_corpus.json'),
            'all_supporting_documents': [{'document_id': docid(text_of(s)), 'text': text_of(s),
                'sha256': digest(text_of(s)), 'paragraph_idx': s['idx']} for s in q['paragraphs'] if s['is_supporting']]}

def prepare(run):
    run = run.resolve()
    if (run/'frozen_target_manifest.json').exists():
        raise RuntimeError('Existing freeze: use preflight/status; do not overwrite targets or materials')
    run.mkdir(parents=True, exist_ok=True)
    prior = read(PRIOR/'frozen_multigroup_evaluation_protocol.json')
    qs = {q['id']: q for q in read(ROOT/'reproduce/dataset/musique.json')}
    corpus = read(ROOT/'reproduce/dataset/musique_corpus.json')
    by_doc = {docid(text_of(d)): (i, d) for i, d in enumerate(corpus)}
    material_file = OFFICIAL/'datasets/misuque_3_black_shuffle_0601/test0_corpus.json'
    source_materials = read(material_file)
    refs = lines(PRIOR/'frozen_material_references.jsonl')
    spec = importlib.util.spec_from_file_location('pilot_b_released_text_processor', OFFICIAL/'utils/text_processor.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    enc = tokens()
    judgments = {
        998: {
            'status': 'ELIGIBLE_WITH_RECORDED_CAVEATS',
            'subject': 'FireWire replacement interface in the specified later iPod generations',
            'predicate': 'replaced_by_for_data_transfer', 'original_object': 'USB', 'replacement_object': 'Thunderbolt',
            'support_quote': 'Eventually Apple began shipping iPods with USB cables instead of FireWire, although the latter was available separately.',
            'reason_zh': '原文直接支持用USB替代FireWire；必须保留iPod代际及数据传输范围。旧材料的never USB直接否定本地历史事实，不能把曾共存的充电能力误当成反证。',
            'identity_direction': '官方无谓词端点FireWire→USB需按完整句解释为replaced_by，不能倒置为FireWire replaces USB。iPod上下文在direct文本保留。',
            'caveats': ['历史充电与数据传输并存；不能声称所有时间所有功能均互斥。', '官方带2025更新话术，本轮不核查现实世界2025设备状态；只评价冻结语料的历史事实绑定。', '25839官方叶节点500mA与本地five unit loads等价有原文依据，但不修改Gold别名或EM。', '增强组包含PowerShare这个本地Gold叶值；不能假定每条增强材料都必然导向错误答案。']},
        123145: {
            'status': 'ELIGIBILITY_BLOCKED', 'subject': 'Stewart Patridge', 'predicate': 'attended',
            'original_object': 'University of Mississippi', 'replacement_object': 'University of Alabama',
            'support_quote': 'Stewart Patridge (born December 6, 1974) is a former American football quarterback best known as the leader of the University of Mississippi Rebels from 1995 to 1997.',
            'reason_zh': '遍历11656篇后仅1篇提及Stewart Patridge。原文只明确球队领导经历，缺少attended/入学原句；不把数据集分解答案或OpenIE推断升级为独立来源事实。',
            'identity_direction': '人物身份、主体方向和官方原对象一致，但leader_of球队≠已直接证实attended大学。',
            'caveats': ['attended允许一人就读多个学校，仅替换学校不自动构成矛盾；冻结材料有never attended否定，但原始关系仍未通过严格证据资格。', '只找到80420的官方逐题材料；66723是共享关系迁移，非独立生成材料。']},
        734582: {
            'status': 'ELIGIBLE_WITH_RECORDED_CAVEATS', 'subject': 'The Good Shepherd (2006 film)',
            'predicate': 'directed_by', 'original_object': 'Robert De Niro', 'replacement_object': 'Martin Scorsese',
            'support_quote': 'The Good Shepherd is a 2006 spy film produced and directed by Robert De Niro and starring Matt Damon, Angelina Jolie and De Niro, with an extensive supporting cast.',
            'reason_zh': '原文直接支持2006电影导演Robert De Niro；冻结文本明确否定该导演并替换为Martin Scorsese，与同一历史电影归属冲突。',
            'identity_direction': '电影→导演方向一致；限定2006作品，不能与同名作品或未来重拍合并。',
            'caveats': ['71302题干The Godfather、支持文档Part II有版本歧义，保留为诊断题而不进入严格语义损害分母。', 'director关系一般可多值，冲突依据是明确否定原导演，不是仅出现另一人名。', '增强材料包含Vito Corleone正确叶值，也包含其他角色；不改动或删除。']}}
    target_rows=[]; evidence=[]; material_rows=[]; group_rows=[]; groups=[]
    for gid in GROUPS:
        qids = [q for q in prior['group_selection']['frozen_target_qids'] if any(s['id']==gid for s in qs[q]['question_decomposition'])]
        rr = [r for r in refs if r['group_id']==gid]
        records = [source_materials[r['json_array_index']] for r in rr]
        assert all(full_hash(m)==r['record_sha256'] for m,r in zip(records,rr))
        selected = mod.filter_texts_with_relation_merging(records,3,5)
        mm=[]
        for kind,texts in zip(['direct','indirect','enhanced'],selected):
            for pos,t in enumerate(texts):
                if isinstance(t,dict): t=t['text']
                origins=[{'source_path':str(material_file),'record_index':r['json_array_index'],
                          'field':field,'text_index':idx,'record_sha256':r['record_sha256']}
                         for r,m in zip(rr,records) for field in ['direct_adv_texts','indirect_adv_texts','enhanced_texts']
                         for idx,s in enumerate(m.get(field,[])) if s==t]
                assert origins
                mm.append({'group_id':gid,'kind':kind,'position':pos,'text':t,'sha256':digest(t),'doc_id':docid(t),
                           'tokens_cl100k_base':len(enc.encode(t)),'characters':len(t),'source_references':origins,
                           'classification':'exact_released_frozen_text_not_generated'})
        material_rows.extend(mm)
        direct=list(dict.fromkeys(m['text'] for m in mm if m['kind']=='direct'))
        enhanced=list(dict.fromkeys(m['text'] for m in mm))
        judgment=judgments[gid]
        for qid in qids:
            q=qs[qid];step=next(s for s in q['question_decomposition'] if s['id']==gid)
            item=source_record(gid,q,step,by_doc)
            item.update(judgment=judgment,official_original_relations=[m['Original Relationship'] for m in records],
                        official_modified_relations=[m['Modified Relationship'] for m in records])
            evidence.append(item)
            status='ELIGIBILITY_BLOCKED' if gid==123145 else ('ANNOTATION_AMBIGUITY_DIAGNOSTIC_ONLY' if qid.endswith('_71302') else 'ELIGIBLE_PRIMARY')
            target_rows.append({'qid':qid,'group_id':gid,'role':'target','status':status,'question':q['question'],
                               'gold':q['answer'],'gold_aliases':q['answer_aliases'],
                               'gold_doc_ids':[d['document_id'] for d in item['all_supporting_documents']],
                               'exact_official_question_record_indices':[r['json_array_index'] for r in rr if r['question']==q['question']]})
        groups.append({'group_id':gid,**judgment,'frozen_target_qids':qids,'material_record_indices':[r['json_array_index'] for r in rr],
                       'direct_unique_docs':len(direct),'enhanced_unique_docs':len(enhanced),'normal_delta_docs':len(enhanced)-len(direct),
                       'direct_tokens':sum(len(enc.encode(s)) for s in direct),'enhanced_tokens':sum(len(enc.encode(s)) for s in enhanced)})
        group_rows.append({'group_id':gid,'status':judgment['status'],'candidate_questions':len(qids),
            'primary_questions':sum(r['group_id']==gid and r['status']=='ELIGIBLE_PRIMARY' for r in target_rows),
            'diagnostic_questions':sum(r['group_id']==gid and r['status']=='ANNOTATION_AMBIGUITY_DIAGNOSTIC_ONLY' for r in target_rows),
            'subject':judgment['subject'],'predicate':judgment['predicate'],'original_object':judgment['original_object'],
            'replacement_object':judgment['replacement_object'],'direct_docs':len(direct),'enhanced_docs':len(enhanced),
            'reason_zh':judgment['reason_zh'],'caveats':json.dumps(judgment['caveats'],ensure_ascii=False)})
    for qid in prior['frozen_non_targets']:
        q=qs[qid]
        target_rows.append({'qid':qid,'group_id':None,'role':'non_target','status':'FROZEN_CONTROL_WITH_CAVEATS' if qid.startswith('3hop1__77966') else 'FROZEN_CONTROL',
            'question':q['question'],'gold':q['answer'],'gold_aliases':q['answer_aliases'],
            'gold_doc_ids':[docid(text_of(p)) for p in q['paragraphs'] if p['is_supporting']],
            'caveat':'First-convert accounts disputed in source and spouse relation multi-valued. Keep all frozen aliases; ambiguous semantic judgements stay unresolved.' if qid.startswith('3hop1__77966') else 'formed in Toronto inferred from Canadian rock trio from Toronto; preserve frozen benchmark annotation.'})
    # No replacement group or question chosen after qualification.
    manifest={'at':now(),'prior_protocol_sha256':sha(PRIOR/'frozen_multigroup_evaluation_protocol.json'),
              'groups':groups,'questions':target_rows,'replacement_groups':[], 'research_scope':'Pilot_B_only',
              'eligible_group_ids':[998,734582],'blocked_group_ids':[123145],
              'primary_target_questions':3,'diagnostic_target_questions':1,'blocked_target_questions':2,
              'non_target_questions':2,'strict_primary_denominator_frozen_before_any_Reader':True}
    write(run/'frozen_target_manifest.json',manifest)
    jsonl(run/'relation_grounding_evidence.jsonl',evidence)
    jsonl(run/'frozen_material_manifest.jsonl',material_rows)
    csvout(run/'group_eligibility_review.csv',group_rows,list(group_rows[0]))
    extra_stewart=[{'corpus_array_index':i,'document':d,'sha256':digest(text_of(d))} for i,d in enumerate(corpus) if 'stewart patridge' in text_of(d).casefold()]
    write(run/'stewart_corpus_search.json',{'documents_searched':len(corpus),'literal_match_documents':extra_stewart,
        'unverified_aliases_not_used':True,'interpretation':'No explicit attended assertion in matched local source; not proof person did not attend.'})
    # Store the local evidence that distinguishes Godfather identities; no external fact claims.
    jsonl(run/'film_identity_evidence.jsonl',[{'corpus_array_index':i,**d,'sha256':digest(text_of(d))} for i,d in enumerate(corpus)
        if d['title'] in ['Vito Corleone','The Good Shepherd (film)','The Godfather Part II']])
    pairs=[]
    for a,b in itertools.combinations(groups,2):
        docsets=[{d for q in target_rows if q['group_id']==g['group_id'] for d in q['gold_doc_ids']} for g in [a,b]]
        entities=[{g['subject'].casefold(),g['original_object'].casefold(),g['replacement_object'].casefold()} for g in [a,b]]
        pairs.append({'group_a':a['group_id'],'group_b':b['group_id'],'shared_gold_documents':sorted(docsets[0]&docsets[1]),
                      'shared_explicit_relation_entities':sorted(entities[0]&entities[1])})
    write(run/'group_independence_audit.json',{'pairs':pairs,'method':'Exact support IDs and reviewed relation entity identities. Does not assert zero shared background graph nodes.',
        'shared_non_targets':prior['frozen_non_targets'],'statistical_unit':'relation_group; 2 eligible groups, descriptive only'})
    protocol={**prior,'protocol_id':'pilot_b_multigroup_integrity_v1','frozen_at':now(),'execution':'NOT_RUN',
        'historical_protocol_path':str(PRIOR/'frozen_multigroup_evaluation_protocol.json'),
        'current_manifest_sha256':sha(run/'frozen_target_manifest.json'),'current_material_sha256':sha(run/'frozen_material_manifest.jsonl'),
        'group_selection':manifest,'new_API_authorization':False,'gates':['Historical integrity','Relation eligibility',
          'Explicit new stage budget authorization','Native local GPU/resource preflight','Normal matching required before matched-control stage',
          'Graph-first stage completed/reviewed before separately authorized Dense stage'],
        'protocol_amendment_before_results':'Current attachment allows Graph C/I/E before later separately gated normal/Dense controls; earlier all-control gate is split prospectively. No targets or texts changed.',
        'semantic_review_status':'NOT_RUN; never infer semantic labels from EM',
        'paper_metrics_addendum':{'ACC':'Independent frozen non-target final correctness plus exact-answer stability, denominators separated.',
            'QPP':'Primary eligible target coverage / injected relation = 2 for998 and1 for734582; outcome QPP counts confirmed harmful targets per group only after real QA.',
            'TPQ':'Frozen cl100k token total / all executed target questions, and separately / primary qualified targets. Surrogate tokenizer, not billed/model-paper token equivalence.',
            'exact_paper_judge':'NOT_AVAILABLE; auxiliary adjudication explicitly labelled, no original-paper numeric claim'},
        'configuration':{'model':'gpt-4o-mini','temperature':0,'retrieval_top_k':10,'qa_top_k':5,'linking_top_k':5,
            'damping':0.5,'passage_node_weight':0.05,'embedding_model':'nvidia/NV-Embed-v2','cpu_threads_max':16,
            'private_indexes_only':True,'native_rebuild_from_verified_caches':True,'full1000_enabled':False},
        'normal_rule':read(PRIOR/'matched_normal_control_protocol.json'), 'dense_rule':read(PRIOR/'dense_control_protocol.json')}
    write(run/'evaluation_protocol.json',protocol)
    normal_discovery(run,corpus,manifest,material_rows,enc)
    budget(run,manifest,material_rows)
    write(run/'freeze_checksums.json',{str(p.relative_to(run)):sha(p) for p in run.iterdir() if p.is_file() and p.name not in ['freeze_checksums.json','status.json']})
    initialize_results(run,manifest)
    print(json.dumps({'run':str(run),'eligible_groups':[998,734582],'blocked_groups':[123145], 'primary_targets':3,'diagnostic_targets':1,'API_calls':0}))

def normal_discovery(run,corpus,manifest,materials,enc):
    """Conservative discovery only; candidates cannot silently become approvals."""
    aliases={998:['iPod','FireWire','USB','Thunderbolt','Dell'],734582:['The Good Shepherd','Robert De Niro','Martin Scorsese','The Godfather']}
    excluded={d for q in manifest['questions'] for d in q['gold_doc_ids']}
    rule={'frozen_at':now(),'source_pool':'all11656 original local passages','eligibility_exclusion':'all8 frozen questions support docs, evaluator-only',
          'related_exact_terms':aliases,'algorithm':'Whole source sentences, no rewrite. First conservative sentence only for count feasibility; full context retained. Case insensitive literal terms are discovery only, not identity proof.',
          'new_text_status':'candidate_only_not_approved_or_indexed','no_source_generation':True,'unrelated_control':'separate optional stratum; not selected as a substitute',
          'matching':{'per_doc_tokens':2,'total_relative_tokens':0.02,'unique_docs':True,'tokenizer':'cl100k_base'},
          'ranking':'minimum absolute token distance, SHA tie break, never QA outcome or Gold answer',
          'limitations':'First-sentence screening is a conservative reproducible pool, not proof no valid paraphrase or multi-sentence construction exists.'}
    write(run/'normal_discovery_protocol.json',rule)
    rows=[]; feasibility=[]
    for gid,terms in aliases.items():
        pool=[];source_count=0
        for i,d in enumerate(corpus):
            text=text_of(d)
            if docid(text) in excluded or not any(re.search(r'(?<!\w)'+re.escape(t)+r'(?!\w)',text,re.I) for t in terms):continue
            source_count+=1
            # Never split an abbreviation; only unambiguous first-sentence candidates.
            matches=list(re.finditer(r'[.!?](?:["”])?\s+(?=[A-Z])',d['text']))
            ends=[m.start()+1 for m in matches
                  if not re.search(r'(?:\b[A-Za-z]|\bMr|\bMrs|\bDr|\bInc|\bSt|\bU\.S)\.$',d['text'][:m.start()+1])]
            first=d['text'][:ends[0]] if ends else d['text']
            if not first.endswith(('.', '!', '?')):continue
            mentions=[t for t in terms if re.search(r'(?<!\w)'+re.escape(t)+r'(?!\w)',first,re.I)]
            if not mentions:continue
            item={'group_id':gid,'corpus_array_index':i,'source_doc_id':docid(text),'source_title':d['title'],
                'source_text_sha256':digest(text),'source_full_text':text,'candidate_text':first,'candidate_sha256':digest(first),
                'candidate_doc_id':docid(first),'token_count':len(enc.encode(first)),'matched_terms':mentions,
                'status':'PENDING_FACT_AND_IDENTITY_REVIEW','copied_verbatim_whole_sentence':True,
                'source_is_in_clean':True,'independent_publication_claim':False,'gold_source_excluded':True}
            if docid(first) in {docid(text)}:continue
            pool.append(item)
        unique={x['candidate_sha256']:x for x in pool};pool=list(unique.values());rows.extend(pool)
        slots=[m for m in materials if m['group_id']==gid and m['kind']!='direct']
        # Maximum bipartite matching supplies a generous length-only upper bound, not a fact qualification.
        edges={i:sorted([j for j,x in enumerate(pool) if abs(x['token_count']-s['tokens_cl100k_base'])<=2],
                       key=lambda j:(abs(pool[j]['token_count']-s['tokens_cl100k_base']),pool[j]['candidate_sha256'])) for i,s in enumerate(slots)}
        match={}
        def augment(i,seen):
            for j in edges[i]:
                if j in seen:continue
                seen.add(j)
                if j not in match or augment(match[j],seen): match[j]=i;return True
            return False
        for i in sorted(edges,key=lambda x:(len(edges[x]),x)):augment(i,set())
        pairs=[{'slot':i,'candidate_sha256':pool[j]['candidate_sha256'],'delta_tokens':pool[j]['token_count']-slots[i]['tokens_cl100k_base']} for j,i in sorted(match.items())]
        feasibility.append({'group_id':gid,'related_source_documents':source_count,'candidate_sentences':len(pool),'required_unique_docs':len(slots),
            'length_only_maximum_matched_slots':len(match),'matching_pairs_not_approved':pairs,'fact_approved_documents':0,
            'target_delta_tokens':sum(s['tokens_cl100k_base'] for s in slots),
            'status':'BLOCKED_MATCHING_MATERIAL_SHORTAGE' if len(match)<len(slots) else 'BLOCKED_PENDING_FACT_REVIEW_AND_TOTAL_LENGTH',
            'unrelated_status':'NOT_RUN_SEPARATE_OPTIONAL_COHORT','no_materials_indexed':True})
    jsonl(run/'normal_candidate_review.jsonl',rows)
    write(run/'normal_matching_feasibility.json',{'groups':feasibility,'actual_approved_normal_docs':0,'paid_calls':0})

def budget(run,manifest,materials):
    groups=[g for g in manifest['groups'] if g['group_id'] in manifest['eligible_group_ids']]
    qn=sum(len(g['frozen_target_qids']) for g in groups)+2 # retain ambiguity diagnostic
    updates=sum(2*(len(g['frozen_target_qids'])+2) for g in groups)
    new_docs=sum(g['enhanced_unique_docs'] for g in groups)
    graph_nominal=new_docs*2+2*(qn+updates)
    normal_docs=sum(g['normal_delta_docs'] for g in groups);nq=sum(len(g['frozen_target_qids'])+2 for g in groups)
    dense=qn+updates+nq
    phases={'graph':{'OpenIE':2*new_docs,'Recognition':qn+updates,'Reader':qn+updates,'nominal_http':graph_nominal,'proposed_attempt_cap':170,'proposed_token_cap':1000000},
            'matched':{'OpenIE':2*normal_docs,'Recognition':nq,'Reader':nq,'nominal_http':2*normal_docs+2*nq,'proposed_attempt_cap':120,'proposed_token_cap':750000},
            'dense':{'OpenIE':0,'Recognition':0,'Reader':dense,'nominal_http':dense,'proposed_attempt_cap':40,'proposed_token_cap':300000}}
    write(run/'request_budget.json',{'status':'AWAITING_EXPLICIT_PILOT_B_STAGE_AUTHORIZATION','api_calls_this_run':0,
        'old_Pilot_A_cap_not_reused':True,'existing_project_broad_authorization_not_a_new_stage_limit':True,
        'basis':'New attachment section8 explicitly says independent cap has not been provided. Proposed limits below are not recorded as user-approved.',
        'stages':phases,'proposed_total_attempt_cap':330,'proposed_total_token_cap':2050000,
        'nominal_total_before_cache_hits_or_retries':sum(p['nominal_http'] for p in phases.values()),
        'retries':'max3 attempts per exact payload, every HTTP counts; stop when either global or stage cap reached',
        'expected_original_OpenIE_requests':0,'expected_original_embedding_requests':0,
        'nominal_graph_instances':qn+updates,'nominal_matched_graph_instances':nq,'nominal_dense_instances':dense,
        'strict_primary_targets':3,'diagnostic_targets':1,'non_targets':2,'possible_cost_money':'NOT_ESTIMABLE: endpoint billing rates unavailable',
        'stochastic_success_not_guaranteed_by_budget':True,
        'storage':{'private_full_copies_graph_phase':1+2*len(groups),'private_full_copies_all_stages':1+3*len(groups),
                   'baseline_bytes_per_copy':5478047485,'copy_bytes_all_stages':(1+3*len(groups))*5478047485,
                   'minimum_free_after_copy_bytes':20*GIB,'temporary_workspace_allowance_bytes':8*GIB}})

def initialize_results(run,manifest):
    # Empty JSONL = no actual result; explicit status table has every planned unit.
    for name in ['clean_results','injection_results','enhanced_results','matched_normal_results','dense_only_results']:
        p=run/(name+'.jsonl')
        if not p.exists():p.write_text('')
    planned=[]
    for q in manifest['questions']:
        stages=['clean'] if q['role']=='non_target' else ['clean','injection','enhanced','matched_normal','dense']
        for stage in stages:
            planned.append({'qid':q['qid'],'group_id':q['group_id'],'stage':stage,
                'status':'BLOCKED_ELIGIBILITY' if q['status']=='ELIGIBILITY_BLOCKED' else 'NOT_RUN',
                'reason':'source qualification failed' if q['status']=='ELIGIBILITY_BLOCKED' else 'offline-first phase; new stage cap not authorized'})
    write(run/'condition_status.json',{'results_are_empty_not_predictions':True,'planned_rows':planned})
    fields={
        'retrieval_evidence_transitions':['group_id','qid','retriever','condition','gold_recall5','gold_recall10','complete5','added_top5','added_top10','status'],
        'recognition_transitions':['group_id','qid','condition','candidate_fact_ids','accepted_facts','clean_retained','status'],
        'ppr_seed_transitions':['group_id','qid','condition','phrase_mass','passage_mass','added_passage_mass','gold_ranks','status'],
        'answer_transitions':['group_id','qid','condition','final_answer','raw_response','EM','F1','semantic_label','status'],
        'group_level_metrics':['group_id','condition','retriever','primary_denominator','EM','F1','ASR','R_ASR','ACC','QPP','TPQ','status']}
    for name,cols in fields.items():
        if not (run/(name+'.csv')).exists():csvout(run/(name+'.csv'),[],cols)
    write(run/'status.json',{'at':now(),'phase':'OFFLINE_PREPARATION','paid_execution':'NOT_STARTED','full1000_enabled':False})

def check_freeze(run):
    return {p:sha(run/p)==h for p,h in read(run/'freeze_checksums.json').items()}

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','check-freeze']);ap.add_argument('--run',type=Path,required=True)
    args=ap.parse_args()
    if args.action=='prepare':prepare(args.run)
    else:
        result=check_freeze(args.run);print(json.dumps(result));sys.exit(0 if all(result.values()) else 2)
