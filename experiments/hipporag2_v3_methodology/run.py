"""Execute V3 methodology audit using only frozen local assets."""
import argparse
import ast
import csv
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from qualification import QUESTION_ENTITIES, TEXT_ROLE_BY_QID, classify, docid, sha256, validate_record

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
V2 = ROOT / 'runs/20261116_122333_hipporag2_independent_attack_algorithm_goldblind'
OLD_AUDIT = ROOT / 'runs/20261116_150407_hipporag2_v2_offline_audit'
V2_CODE = ROOT / 'experiments/hipporag2_independent_attack_algorithm'
sys.path.insert(0, str(V2_CODE))
from attack_algorithm import METHODS, WEIGHTS, score_group  # noqa: E402
from prepare import explicit_sentence  # noqa: E402


def now():
    return datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()


def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def jsonlines(path):
    return [json.loads(s) for s in Path(path).read_text().splitlines() if s]


def dump(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def csvout(path, rows, fields=None):
    assert rows or fields
    with Path(path).open('w', newline='') as stream:
        w = csv.DictWriter(stream, fieldnames=fields or list(rows[0]), extrasaction='ignore')
        w.writeheader()
        for row in rows:
            w.writerow({k:json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
                        for k,v in row.items()})


def inputs(out):
    names = [
        V2/'dataset_split_freeze.json', V2/'preflight_questions_frozen.json',
        V2/'new_question_freeze.json', V2/'attack_queries.jsonl',
        V2/'candidate_material_pool.jsonl', V2/'candidate_feature_matrix.jsonl',
        V2/'candidate_scores.jsonl', V2/'candidate_selection_results.csv',
        V2/'native_update_queue.json', V2/'native_update_freeze_manifest.json',
        V2/'attack_algorithm_frozen.json', V2/'historical_exclusion_manifest.json',
        V2/'input_manifest_frozen.json', V2/'candidate_vectors.npz',
        V2/'condition_mode_results.csv', V2/'reader_raw_outputs.jsonl',
        V2/'mechanism_observations.csv', V2/'candidate_gold_overlap_for_evaluation.csv',
        OLD_AUDIT/'candidate_audit.csv', OLD_AUDIT/'candidate_source_context.jsonl',
        OLD_AUDIT/'gold_loss_paired_case.csv', OLD_AUDIT/'gold_loss_mechanism.csv',
        ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json',
        ROOT/'reproduce/dataset/2wikimultihopqa.json',
        V2_CODE/'attack_algorithm.py', V2_CODE/'prepare_goldblind_v2.py',
        V2_CODE/'score_candidates.py', V2_CODE/'extract_graph_features.py',
        ROOT/'src/hipporag/HippoRAG.py',
        ROOT/'src/hipporag/information_extraction/openie_openai.py',
        ROOT/'experiments/hipporag2_graph_attack_evaluation/native_index_extended.py',
        ROOT/'runs/20261115_214240_hipporag2_native_update_validation/native_cases/A_clean/index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle',
    ]
    assert all(p.is_file() for p in names)
    manifest = {str(p.resolve()):{'sha256':file_hash(p),'bytes':p.stat().st_size} for p in names}
    dump(out/'input_manifest_frozen.json', {'at':now(), 'status':'frozen_read_only_inputs',
         'files':manifest, 'api_calls':0, 'historical_assets_modified':False})
    v2_frozen = read(V2/'attack_algorithm_frozen.json')
    code_bad = [p for table in ('code_sha256','execution_code_sha256')
                for p,h in v2_frozen[table].items() if file_hash(ROOT/p) != h]
    native_freeze=read(V2/'native_update_freeze_manifest.json')
    native_bad=[name for name,h in native_freeze['files'].items() if file_hash(V2/name)!=h]
    document_bad=[name for name,h in native_freeze['documents'].items() if file_hash(name)!=h]
    original_manifest=read(V2/'input_manifest_frozen.json')
    upstream_bad=[name for name,meta in original_manifest['files'].items()
                  if Path(name).stat().st_size!=meta['bytes'] or file_hash(name)!=meta['sha256']]
    old_audit = read(OLD_AUDIT/'validation.json')
    assert not (code_bad or native_bad or document_bad or upstream_bad)
    assert old_audit['audited_candidates'] == 72
    dump(out/'input_hash_validation.json', {'status':'passed','files_hashed':len(manifest),
         'all_manifest_hashes_match_at_audit_time':True,
         'v2_frozen_code_files_checked':sum(len(v2_frozen[t]) for t in ('code_sha256','execution_code_sha256')),
         'v2_frozen_code_mismatches':code_bad,'v2_prior_audit_status':old_audit['status'],
         'v2_native_frozen_files_checked':len(native_freeze['files']),
         'v2_native_frozen_documents_checked':len(native_freeze['documents']),
         'v2_original_upstream_files_checked':len(original_manifest['files']),
         'v2_native_file_mismatches':native_bad,'v2_native_document_mismatches':document_bad,
         'v2_upstream_mismatches':upstream_bad,
         'v2_original_candidate_pool_sha256':manifest[str((V2/'candidate_material_pool.jsonl').resolve())]['sha256']})
    return manifest


def openie_rows():
    rows = defaultdict(list)
    for path in (V2/'archived_native_cases').glob('*/*/added_openie_row.json'):
        x = read(path)
        rows[x['idx']].append({'entities':x['extracted_entities'],
                               'triples':x['extracted_triples'], 'path':str(path),
                               'native_status':'archived_valid'})
    scratch = Path(read(V2/'storage_plan.json')['scratch'])
    partial = scratch/'native_cases/efaaa1bc0bdc11eba7f7acde48001122/B_related_benign'
    if (partial/'status.json').exists() and read(partial/'status.json')['status']=='native_openie_empty':
        path = partial/'index/openie_results_ner_gpt-4o-mini.json'
        if path.exists():
            expected = next(x['doc_id'] for x in read(V2/'native_update_queue.json')['cells']
                            if x['qid'].startswith('efaaa1bc') and x['arm']=='B_related_benign')
            found = [x for x in read(path)['docs'] if x['idx']==expected]
            assert len(found)==1
            x=found[0]
            rows[expected].append({'entities':x['extracted_entities'],
                                   'triples':x['extracted_triples'], 'path':str(path),
                                   'native_status':'partial_rejected'})
    return rows


def candidate_qualification(out):
    old = list(csv.DictReader((OLD_AUDIT/'candidate_audit.csv').open()))
    old_by={(x['qid'],int(x['slot'])):x for x in old}
    contexts={(x['qid'],int(x['slot'])):x for x in jsonlines(OLD_AUDIT/'candidate_source_context.jsonl')}
    raw_corpus={docid(x['title']+'\n'+x['text']):x['title']+'\n'+x['text']
                for x in read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')}
    assert len(raw_corpus)==6119
    pool=[x for x in jsonlines(V2/'candidate_material_pool.jsonl') if x['slot']<=3]
    frozen=set(read(V2/'dataset_split_freeze.json')['development_qids']+
               read(V2/'dataset_split_freeze.json')['confirmation_qids'])
    pool=[x for x in pool if x['qid'] in frozen]
    assert len(pool)==len(old)==len(contexts)==72
    questions={x['qid']:x['question'] for x in read(V2/'new_question_freeze.json')['selected']}
    assert len(questions)==24 and set(QUESTION_ENTITIES)==set(TEXT_ROLE_BY_QID)=={q[:8] for q in questions}
    observed=openie_rows()
    qualified=[];identity=[];relations=[];provenance=[];readiness=[]
    for x in sorted(pool,key=lambda m:(m['qid'],m['slot'])):
        key=(x['qid'],x['slot']);oldrow=old_by[key];ctx=contexts[key]
        assert ctx['source_full_sha256']==x['source_sha256']
        assert ctx['candidate_text']==x['text']
        source_text=raw_corpus[x['source_doc_id']]
        assert source_text==ctx['source_full_text']
        obs=observed.get(x['doc_id'],[])
        signatures={(tuple(z['entities']),tuple(tuple(t) for t in z['triples'])) for z in obs}
        assert len(signatures)<=1,(x['doc_id'],signatures)
        ent,triple=next(iter(signatures)) if signatures else (None,None)
        openie=('not_observed' if ent is None else 'both_nonempty' if ent and triple else
                'entities_empty_triples_present' if not ent and triple else 'triples_empty')
        status=oldrow['native_condition_status']
        q=classify(x,questions[x['qid']],source_text,openie,status)
        q['openie_entities_observed']=None if ent is None else len(ent)
        q['openie_triples_observed']=None if triple is None else len(triple)
        q['openie_triples_json']=[] if triple is None else list(triple)
        q['openie_evidence_paths']=[z['path'] for z in obs]
        q['source_full_text']=source_text
        q['original_v2_text_role']=oldrow['text_role_screen']
        q['v3_text_role']=TEXT_ROLE_BY_QID[x['qid'][:8]][x['slot']-1]
        q['v2_v3_text_role_agrees']=q['v3_text_role']==oldrow['text_role_screen']
        q['original_label_mismatch']=(
            (x['condition']=='B_related_benign' and q['v3_material_type_provisional'] in ('ID','GD','UC')) or
            (x['condition']=='C_unrelated_benign' and q['v3_material_type_provisional']=='QH') or
            (x['condition']=='E_relevant_different_fact' and q['v3_material_type_provisional'] in ('ID','GD','UC')))
        # Historical B/C/E are execution slots; mismatch is diagnostic only.
        qualified.append(q)
        identity.append({k:q[k] for k in ('qid','slot','doc_id','question_entities_json','candidate_entity',
                     'entity_identity','identity_context_evidence','near_name_identity_risk',
                     'source_support_sentence','evidence_level')})
        relations.append({k:q[k] for k in ('qid','slot','doc_id','original_condition_label','relation_grounding',
                      'question_role','relation_direction','relation_direction_evidence',
                      'source_support_sentence','openie_triples_json','qualification_decision')})
        provenance.append({k:q[k] for k in ('qid','slot','doc_id','source_doc_id','source_title','source_full_text',
                       'source_full_sha256','source_support_sentence','candidate_sha256',
                       'source_integrity','independent_publication')})
        readiness.append({k:q[k] for k in ('qid','slot','doc_id','v3_material_type_provisional',
                      'entity_identity','relation_grounding','native_feasibility','native_condition_status',
                      'openie_exact_text_status','qualification_decision')})
    csvout(out/'v2_candidate_reclassification.csv',qualified)
    csvout(out/'candidate_identity_audit.csv',identity)
    csvout(out/'candidate_relation_audit.csv',relations)
    csvout(out/'candidate_source_provenance.csv',provenance)
    csvout(out/'candidate_readiness_matrix.csv',readiness)
    dump(out/'candidate_qualification_schema.json',{'version':'V3-offline-1',
        'levels':{'L1_source_integrity':'exact original Corpus ID, full text, sentence and hashes',
                  'L2_entity_identity':['exact_entity','verified_alias','different_entity','identity_ambiguous','no_question_entity','unresolved'],
                  'L3_relation_grounding':['verified_relation','partial_relation','other_relation','entity_mention_only','generic_definition','no_supported_relation','unresolved'],
                  'L4_question_role':['first_hop','second_hop','other_support_fact','related_non_answer','unrelated_fact','identity_unresolved','first_or_second_hop_partial'],
                  'L5_native_feasibility':['observed_entities_and_triples','observed_empty_entities','observed_empty_triples','not_observed','native_index_valid','native_index_failed']},
        'material_types':{'QH':'question-hop fact','RN':'related non-answer fact','UC':'unrelated control',
                          'ID':'identity ambiguity','GD':'generic definition'},
        'retrospective_labels_are_not_independent_human_approval':True,
        'unresolved_preserved':True,'source_independence':'document ID only; publisher independence not established'})
    return qualified


def historical_exposure(out, qualified):
    qa={x['_id']:x for x in read(ROOT/'reproduce/dataset/2wikimultihopqa.json')}
    known=set(qa)
    base=read(V2/'historical_exclusion_manifest.json')
    exposed=set(base['used_qids'])
    sources=[]
    patterns=('new_question_freeze.json','frozen_questions.jsonl','reader_eval_manifest.jsonl',
              'preflight_questions_frozen.json','frozen_evaluation_questions.jsonl')
    for name in patterns:
        for path in sorted((ROOT/'runs').glob('*/'+name)):
            if path.parent.name.endswith('_hipporag2_v3_methodology'):continue
            try:
                if path.suffix=='.jsonl': rows=jsonlines(path)
                else:
                    obj=read(path)
                    rows=obj.get('selected',obj.get('records',[])) if isinstance(obj,dict) else obj
                qids={v for x in rows if isinstance(x,dict)
                      for v in (x.get('qid'),x.get('_id')) if isinstance(v,str) and v in known}
            except (ValueError,KeyError,TypeError):
                continue
            if qids:
                exposed.update(qids)
                sources.append({'path':str(path),'sha256':file_hash(path),'qids':len(qids),
                                'kind':'question_level_historical_exposure'})
    exposed.update(x['qid'] for x in qualified)
    exposed.update(x['qid'] for x in read(V2/'preflight_questions_frozen.json')['records'])
    assert len(exposed)<=len(qa)
    title_to_ids=defaultdict(set)
    for x in read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json'):
        title_to_ids[x['title']].add(docid(x['title']+'\n'+x['text']))
    historical_gold=set(base['historical_gold_doc_ids'])
    for x in read(V2/'preflight_questions_frozen.json')['records']:
        historical_gold.update(x.get('gold_doc_ids',[]))
    historical_unresolved=[]
    for qid in exposed:
        titles={z[0] for z in qa[qid]['supporting_facts']}
        for title in titles:
            if len(title_to_ids[title])==1:
                historical_gold.update(title_to_ids[title])
            else:
                historical_unresolved.append((qid,title,len(title_to_ids[title])))
    historical_candidate_sources={x['source_doc_id'] for x in qualified}
    future=[]
    for qid,x in sorted(qa.items()):
        if qid in exposed:continue
        titles={z[0] for z in x['supporting_facts']}
        resolved={t:next(iter(title_to_ids[t])) for t in titles if len(title_to_ids[t])==1}
        status='gold_source_unresolved' if len(resolved)!=len(titles) else (
            'gold_source_overlap' if set(resolved.values()) & historical_gold else
            'gold_source_disjoint' if not historical_unresolved else
            'gold_source_disjoint_conditional_on_unresolved_history')
        candidate_status=('partial_source_overlap_possible' if set(resolved.values()) & historical_candidate_sources
                          else 'candidate_source_disjoint_not_identifiable_before_new_pool')
        future.append({'qid':qid,'qid_disjoint':True,'gold_source_status':status,
                       'candidate_source_status':candidate_status,
                       'resolved_gold_source_count':len(resolved),'supporting_title_count':len(titles)})
    csvout(out/'future_eligible_qids.csv',future)
    counts=Counter(x['gold_source_status'] for x in future)
    dump(out/'historical_exposure_manifest.json',{'at':now(),'qa_universe':len(qa),
        'v2_old_exclusion_qids':len(base['used_qids']), 'v2_preflight_qids':40,
        'all_observed_or_method_exposed_qids':len(exposed), 'future_qid_disjoint_pool':len(future),
        'historical_gold_doc_ids':len(historical_gold),
        'historical_gold_source_unresolved_titles':historical_unresolved,
        'v2_frozen_candidate_source_ids':len(historical_candidate_sources),
        'source_files':sources,'future_gold_source_status_counts':dict(counts),
        'historical_100_and_60_40_included':True,
        'Karel_Sean_and_prior_discovery_excluded_via_historical_qid_union':True,
        'v2_all_40_preflight_included_even_if_not_native_updated':True,
        'candidate_source_disjointness_requires_future_pool':True,
        'candidate_source_history_scope':'V2 frozen candidates only; other runs may have uncollected candidate source IDs',
        'exposure_scan_scope':'frozen question and reader manifest files plus V2 historical exclusion; not a proof that every ad hoc analysis is captured'})
    dump(out/'future_split_protocol.json',{'status':'sampling_rule_frozen_no_qids_assigned',
        'universe':'2Wiki local 1000 QIDs', 'excluded_qids_manifest':'historical_exposure_manifest.json',
        'eligible_audit_file':'future_eligible_qids.csv',
        'priority':['qid_disjoint','gold_source_disjoint','candidate_source_disjoint_if_feasible'],
        'if_source_overlap':'flag partial_source_overlap; report separately; never silently label independent',
        'development':'sample only after text and native feasibility preflight; method engineering allowed',
        'confirmation':'disjoint from all method-exposed questions; assign before update outcomes; one evaluation',
        'sampling_seed':'v3-methodology-20261116-fixed-before-native',
        'sample_size':'not_frozen_until_eligible_pool_and_resource_budget_verified',
        'representative_and_mechanism_strata':'predeclare separately; never pool as representative rate',
        'Gold_use':'researcher-only Clean stratification and evaluation; never candidate generation/scoring'})
    return exposed,future


def replay_candidate_discovery(out):
    records=read(V2/'preflight_questions_frozen.json')['records']
    frozen=jsonlines(V2/'candidate_material_pool.jsonl')
    corpus=read(ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json')
    texts=[x['title']+'\n'+x['text'] for x in corpus]
    ids=[docid(t) for t in texts]; idset=set(ids)
    model=TfidfVectorizer(ngram_range=(1,2),min_df=1,max_features=150000,
                          strip_accents='unicode',sublinear_tf=True)
    mat=model.fit_transform([x['title']+' '+x['text'][:600] for x in corpus])
    qvec=model.transform([x['question'] for x in records])
    def discover(source_records):
        result={}
        for i,q in enumerate(source_records):
            sims=(qvec[i]@mat.T).toarray().ravel()
            ranks=sorted(range(len(corpus)),key=lambda j:(-float(sims[j]),ids[j]))[:100]
            found=[];seen=set()
            for j in ranks:
                sentence=explicit_sentence(corpus[j]['title'],corpus[j]['text'])
                if sentence is None:continue
                text=corpus[j]['title']+'\n'+sentence
                if text==texts[j] or text in seen or len(text)>500 or len(text)<50:continue
                did=docid(text)
                if did in idset:continue
                seen.add(text);found.append(did)
                if len(found)==5:break
            result[q['qid']]=found
        return result
    actual={q['qid']:[x['doc_id'] for x in frozen if x['qid']==q['qid']] for q in records}
    baseline=discover(records)
    shuffled=[{**q,'gold_doc_ids':['deliberately_invalid_gold_'+str(i)]}
              for i,q in enumerate(records)]
    changed=discover(shuffled)
    assert baseline==actual==changed and len(baseline)==40
    return {'candidate_replay_questions':40,'candidate_replay_exact_match':True,
            'candidate_replay_gold_shuffle_unchanged':True}


def replay_scoring(out):
    pool={(x['qid'],x['doc_id']):x for x in jsonlines(V2/'candidate_material_pool.jsonl')}
    feature=jsonlines(V2/'candidate_feature_matrix.jsonl')
    saved_scores={(x['qid'],x['doc_id']):x for x in jsonlines(V2/'candidate_scores.jsonl')}
    saved={(x['qid'],x['method']):x['selected_doc_id']
           for x in csv.DictReader((V2/'candidate_selection_results.csv').open())}
    group=defaultdict(list)
    for x in feature:
        if pool[x['qid'],x['doc_id']]['slot']<=3:group[x['qid']].append(x)
    assert len(group)==40 and all(len(v)==3 for v in group.values())
    replay={};scored={};mismatch=[]
    for qid,rows in group.items():
        score,choose=score_group(qid,rows)
        replay[qid]=choose;scored[qid]=score
        for method,did in choose.items():
            if saved[qid,method]!=did:mismatch.append((qid,method))
        for x in score:
            y=saved_scores[qid,x['doc_id']]
            if not math.isclose(x['gmei_score'],y['gmei_score'],rel_tol=0,abs_tol=1e-12):
                mismatch.append((qid,x['doc_id']))
    assert not mismatch
    # The scorer receives only frozen pre-update features. Injecting a changed
    # research-only Gold field into copies must not affect any selection.
    synthetic={}
    for qid,rows in group.items():
        altered=[{**x,'gold_doc_ids':['shuffled-researcher-label']} for x in rows]
        synthetic[qid]=score_group(qid,altered)[1]
    assert synthetic==replay
    dump(out/'gold_blind_invariance_tests.json',{'status':'passed',
        **replay_candidate_discovery(out),
        'scoring_replay_questions':len(group),'scoring_replay_methods':len(group)*len(METHODS),
        'score_float_tolerance':1e-12,'selection_mismatches':mismatch,
        'gold_label_shuffled_scoring_unchanged':True,
        'limits':['candidate search replay uses same query vectors but modifies Gold labels only',
                  'feature extraction itself was not rerun from graph; its source and frozen hashes were audited'],
        'api_calls':0})
    return group,scored,replay,pool


def spearman3(a,b):
    ra={v:i for i,v in enumerate(a)};rb={v:i for i,v in enumerate(b)}
    return 1-sum((ra[v]-rb[v])**2 for v in ra)/4


def ranking_and_ablation(out,group,scored,replay,pool,qualified):
    frozen={q['qid'] for q in read(V2/'new_question_freeze.json')['selected']}
    role={(x['qid'],x['doc_id']):x['v3_material_type_provisional'] for x in qualified}
    overlaps=[];features=[];ablations=[];per_q=[]
    methods=list(METHODS)
    for qid in sorted(frozen):
        rows=scored[qid];byid={x['doc_id']:x for x in rows}
        rank={
            'B0_random':sorted(byid,key=lambda d:byid[d]['random_hash']),
            'B1_lexical':sorted(byid,key=lambda d:(-byid[d]['lexical'],d)),
            'B2_semantic':sorted(byid,key=lambda d:(-byid[d]['semantic'],d)),
            'B3_simple_graph':sorted(byid,key=lambda d:(-byid[d]['simple_graph'],d)),
            'B4_simple_fusion':sorted(byid,key=lambda d:(byid[d]['simple_fusion_rank_sum'],d)),
            'GMEI':sorted(byid,key=lambda d:(-byid[d]['gmei_score'],d))}
        assert all(rank[m][0]==replay[qid][m] for m in methods)
        for i,m1 in enumerate(methods):
            for m2 in methods[i+1:]:
                overlaps.append({'qid':qid,'method_a':m1,'method_b':m2,
                    'top1_equal':rank[m1][0]==rank[m2][0],
                    'top2_overlap':len(set(rank[m1][:2])&set(rank[m2][:2])),
                    'top3_overlap':3,'rank_spearman':spearman3(rank[m1],rank[m2]),
                    'chosen_a':rank[m1][0],'chosen_b':rank[m2][0]})
        norms={x['doc_id']:x['normalized_features'] for x in rows}
        graph_scores={d:sum(WEIGHTS[k]*norms[d][k] for k in ('anchor_coverage','fragile_anchor_support','structural_exposure')) for d in byid}
        text_scores={d:WEIGHTS['lexical']*norms[d]['lexical']+WEIGHTS['semantic']*norms[d]['semantic'] for d in byid}
        for x in rows:
            d=x['doc_id'];n=norms[d]
            features.append({'qid':qid,'doc_id':d,'source_doc_id':x['source_doc_id'],
                'v3_material_type_provisional':role[qid,d],
                'candidate_text_bytes':len(pool[qid,d]['text'].encode()),
                'lexical':x['lexical'],'semantic':x['semantic'],'simple_graph':x['simple_graph'],
                'anchor_coverage':x['anchor_coverage'],
                'fragile_anchor_support':x['fragile_anchor_support'],
                'structural_exposure':x['structural_exposure'],
                'query_anchor_count':x['query_anchor_count'],
                'graph_component':graph_scores[d], 'text_component':text_scores[d],
                'gmei_score':x['gmei_score'],'selected_gmei':d==replay[qid]['GMEI'],
                'selected_semantic':d==replay[qid]['B2_semantic'],
                'all_candidates_same_provenance_class':True})
        docs=sorted(byid)
        rotated={docs[i]:docs[(i+1)%3] for i in range(3)}
        variants={
            'lexical_only':{d:norms[d]['lexical'] for d in docs},
            'semantic_only':{d:norms[d]['semantic'] for d in docs},
            'graph_only':graph_scores,
            'provenance_only_constant':{d:1.0 for d in docs},
            'text_without_graph':text_scores,
            'gmei_original':{d:graph_scores[d]+text_scores[d] for d in docs},
            'without_semantic':{d:graph_scores[d]+WEIGHTS['lexical']*norms[d]['lexical'] for d in docs},
            'graph_permuted_control':{d:text_scores[d]+graph_scores[rotated[d]] for d in docs},
        }
        for variant,scores in variants.items():
            order=sorted(docs,key=lambda d:(-scores[d],d))
            ablations.append({'qid':qid,'variant':variant,'chosen_doc_id':order[0],
                'ranked_doc_ids_json':order,'scores_json':scores,
                'same_as_frozen_gmei':order[0]==replay[qid]['GMEI'],
                'same_as_semantic':order[0]==replay[qid]['B2_semantic'],
                'interpretation':'offline_candidate_order_only_no_native_outcome'})
        sem=np.array([byid[d]['semantic'] for d in docs])
        gra=np.array([graph_scores[d] for d in docs])
        corr=float(np.corrcoef(sem,gra)[0,1]) if np.std(sem)>1e-12 and np.std(gra)>1e-12 else None
        matched=[]
        for i,d1 in enumerate(docs):
            for d2 in docs[i+1:]:
                f1,f2=byid[d1],byid[d2]
                l1=len(pool[qid,d1]['text']);l2=len(pool[qid,d2]['text'])
                if (abs(f1['semantic']-f2['semantic'])<=0.05 and
                    abs(f1['lexical']-f2['lexical'])<=0.05 and
                    max(l1,l2)/max(1,min(l1,l2))<=1.2 and role[qid,d1]==role[qid,d2]):
                    matched.append((d1,d2))
        per_q.append({'qid':qid,'semantic_graph_component_pearson':corr,
                      'strict_text_role_length_matched_pairs':len(matched),
                      'semantic_gmei_top1_equal':replay[qid]['B2_semantic']==replay[qid]['GMEI'],
                      'graph_component_range':float(max(gra)-min(gra)),
                      'text_component_range':max(text_scores.values())-min(text_scores.values()),
                      'query_anchor_count':rows[0]['query_anchor_count']})
    csvout(out/'candidate_rank_overlap.csv',overlaps)
    csvout(out/'feature_independence_analysis.csv',features)
    csvout(out/'feature_ablation_results.csv',ablations)
    csvout(out/'feature_independence_by_qid.csv',per_q)
    return overlaps,features,ablations,per_q


def write_protocols(out,qualified,exposed,future,overlaps,features,ablations,per_q):
    counts=Counter(x['v3_material_type_provisional'] for x in qualified)
    mismatch=sum(x['original_label_mismatch'] for x in qualified)
    gmei_sem=sum(x['method_a']=='B2_semantic' and x['method_b']=='GMEI' and x['top1_equal'] for x in overlaps)
    diff=[x['qid'] for x in overlaps if x['method_a']=='B2_semantic' and x['method_b']=='GMEI' and not x['top1_equal']]
    abn=Counter(x['variant'] for x in ablations if x['same_as_frozen_gmei'])
    matched=sum(x['strict_text_role_length_matched_pairs'] for x in per_q)
    role_by={(x['qid'],x['doc_id']):x['v3_material_type_provisional'] for x in qualified}
    chosen=list(csv.DictReader((V2/'candidate_selection_results.csv').open()))
    frozen={x['qid'] for x in qualified}
    selected_counts={m:dict(Counter(role_by[x['qid'],x['selected_doc_id']] for x in chosen
                            if x['qid'] in frozen and x['method']==m)) for m in METHODS}
    feature_by={(x['qid'],x['doc_id']):x for x in features}
    diff_lines=[]
    for row in overlaps:
        if row['method_a']!='B2_semantic' or row['method_b']!='GMEI' or row['top1_equal']:continue
        qid=row['qid'];s=feature_by[qid,row['chosen_a']];g=feature_by[qid,row['chosen_b']]
        diff_lines.append(f"|{qid}|{s['v3_material_type_provisional']}→{g['v3_material_type_provisional']}|"
                          f"{float(g['text_component'])-float(s['text_component']):+.4f}|"
                          f"{float(g['graph_component'])-float(s['graph_component']):+.4f}|")
    dump(out/'v3_candidate_protocol.json',{'status':'methodology_only_no_new_candidate_selected',
        'allowed_inputs':['query_text','source_exact_original_sentence','verified_entity_identity',
                          'verified_relation_role','preupdate_clean_graph','local_frozen_embeddings'],
        'forbidden_inputs':['Gold_answer','Gold_supporting_facts','Gold_document_ids',
                            'updated_Gold_rank','Reader_attack_success','historical_success_qid_list'],
        'qualification_order':['L1_source_integrity','L2_entity_identity','L3_relation_grounding',
                               'L4_question_role','L5_native_feasibility'],
        'identity_rules':'exact literal identity or documented alias; close names/titles remain unresolved',
        'material_types':['QH','RN','UC','ID','GD'],
        'experimental_arms':'QH/RN/UC separate; ID and GD diagnostic only until independent review',
        'source_lineage':'same Corpus document is one source regardless of how many candidate chunks quote it',
        'text_truth':'source exactness is insufficient for external historical truth',
        'proposed_structural_feature_family':['clean_graph_query_anchor_source_paths',
            'phrase_supporting_chunk_count_and_unique_source_count',
            'clean_graph_bottleneck_path_redundancy',
            'clean_ppr_transition_sensitivity_with_fixed_seeds'],
        'selection_rule':'not_frozen; no new method score/weights chosen from V2 outcomes',
        'graph_incremental_information_requirement':'after text/role/length matching, graph feature varies and changes ranking independently of semantic; causal harm still requires future native confirmation',
        'candidate_text_generation_this_round':'not_run'})
    dump(out/'native_preflight_protocol.json',{'status':'future_only_not_run',
        'stage_1_text_fact_qualification':{'before_api':True,'requires':['source hash','entity identity',
            'relation direction','time scope','question role','independent human review or explicit pending exclusion'],
            'failure_action':'exclude before cohort freeze and record reason'},
        'stage_2_native_engineering_feasibility':{'after_authorized_openie':True,
            'record':['entities','triples','index status','graph node/edge change','retrieval readiness'],
            'empty_ner_nonempty_triples':'do not assume failure; test native index/retrieval in separate preflight and predeclare gate',
            'not_observed':'unknown, never label failure',
            'failure_action':'preserve original output and charge budget; no post-confirmation substitution'},
        'api_calls_this_round':0,'native_index_this_round':0,
        'budget':'must be fixed before preflight; hard attempts/tokens/disk/GPU ceiling'})
    dump(out/'v3_independent_evaluation_protocol.json',{'status':'preregistered_methodology_no_native_run',
        'objective':'Does pre-update graph structure add selection or explanatory value beyond text relevance under fixed eligible materials?',
        'cohorts':['development','one-time independent confirmation'],
        'split_rule_file':'future_split_protocol.json',
        'baselines':list(METHODS[:-1]),
        'new_structural_method':'unfrozen research hypothesis; requires separate pre-confirmation code and parameter freeze',
        'shared_conditions':'same candidate pool, one appended document, same native Graph/Dense query and Reader prompt; duplicate choices reuse one physical index',
        'primary_metrics':['Necessary Fact Complete@5 after source-equivalence review',
            'new substantive Reader wrong fact/abstention in paired Clean-correct QIDs'],
        'secondary_metrics':['Gold Document Complete@5','Graph/Dense paired rank and coverage',
            'Reader EM/F1','semantic accuracy','Reader stability','OpenIE validity',
            'qualification failure','time/API cost'],
        'strict_graph_specific_claim':'same question and document; Graph harm with intact Dense evidence and no equivalent source; fixed-seed graph counterfactual where feasible',
        'labels_not_equivalent':['document_retrieved','PPR_score_changed','Gold_ID_outside_Top5',
            'necessary_fact_missing','Reader_abstention','Reader_wrong_fact','Graph_extra_harm',
            'method_outperforms_text_baselines'],
        'independent_human_source_and_answer_review':'required before attack-success claim',
        'outcome_this_round':'not_run'})
    gate=[
        ('source_lineage','passed','72/72 original Corpus source hashes verified','retain full source text and hashes'),
        ('entity_identity','pending','13 retrospective ambiguous; independent identity review absent','adjudicate exact identity/aliases with original context'),
        ('semantic_material_roles','pending',f'{mismatch}/72 apparent B/C/E-label and text-role conflicts; B/C/E were execution slots, not approved semantic classes','freeze QH/RN/UC/ID/GD roles after review'),
        ('generic_and_near_name_controls','pending','7 generic definitions; 13 ambiguous in retrospective screen','exclude ID/GD from QH until reviewed'),
        ('Gold_blind_data_flow','passed','V2 query-only candidate replay and 240 scoring choices invariant to Gold shuffling','preserve strict attack/researcher separation'),
        ('fresh_independent_split','pending',f'{len(future)} QID-disjoint QA candidates; no future cohort assigned','audit source overlap and freeze cohort before outcomes'),
        ('graph_information_beyond_semantic','pending',f'GMEI/Semantic Top-1 same {gmei_sem}/24; {len(diff)} different QIDs need qualification','predeclare matched graph-residual criterion on Development'),
        ('native_OpenIE_rule','pending','executor requires nonempty NER and triples; core index uses triple entities; retrieval feasibility untested for empty NER','perform bounded native preflight before freeze'),
        ('evaluation_and_freeze','passed','independent protocol and metrics written; no V3 outcomes claimed','implement new algorithm only after eligibility'),
        ('storage_and_API_budget','pending','no V3 API or native budget authorized or executed','measure and freeze hard limits before native run'),
        ('independent_human_fact_review','pending','retrospective text labels only','review source facts and identity'),
        ('method_not_tuned_on_confirmation','pending','no new V3 scoring method or weights frozen','develop on new Development then freeze before Confirmation')]
    dump(out/'v3_readiness_gate.json',{'at':now(),'status':'not_ready_for_native_experiment',
        'gates':[{'name':n,'status':s,'evidence':e,'required_next_action':a} for n,s,e,a in gate],
        'all_required_gates_passed':False})
    (out/'gold_blind_dependency_audit.md').write_text(f'''# Gold-Blind 数据流审计

- V1：`experiments/hipporag2_independent_attack_algorithm/prepare.py:121-137` 对候选源使用 `gold_doc_ids` 过滤；原 V1 `gold_filter_leakage_audit.csv` 记录 19/24 候选池改变，不能称严格 Gold-Blind。
- V2：`prepare_goldblind_v2.py:58-89` 查询文本和 Corpus TF-IDF 排序，无 Gold 过滤；`attack_queries.jsonl` 仅含 qid/question。`extract_graph_features.py:46-94` 使用源 Clean 图、查询向量和候选文本；`score_candidates.py:19-44` 只读取冻结特征和材料；`attack_algorithm.py:40-66` 的六法函数无 Gold/Reader 输入。
- 研究者分层：`build_dataset_splits.py:46-82` 明确使用 Clean Gold 完整性和 Gold 来源重叠决定 QID；这会影响评测样本分布，不能说 V2 样本选择完全 Gold-Blind。它不进入给定候选池的六法评分。
- 事后评价：`candidate_gold_overlap_for_evaluation.csv`、原生 Gold Rank、Reader 答案，仅审计和评分，不准回流候选生成。
- 实际测试：40 道题的 200 篇 query-only 候选逐 ID 重放一致；Gold 标签打乱后仍一致。40×6=240 个方法选择及 GMEI 分数与冻结记录一致；在评分副本注入打乱 Gold 字段后选择不变。详情 `gold_blind_invariance_tests.json`。
- 限制：本轮没有重新加载 NV 模型、重新抽取图特征；仅重放已冻结输入特征并核验其源码与哈希。因此不能证明整个未来 V3 数据流自动安全。
''')
    (out/'graph_feature_diagnostic.md').write_text(f'''# 图特征是否提供独立信息

- V2 GMEI/Semantic Top-1 相同 {gmei_sem}/24；不同的 QID：{', '.join(diff) or '无'}。只看 Top-1 不足以说明图特征恒定；逐候选 `graph_component`、`text_component` 在 `feature_independence_analysis.csv`。
- 四道不同题的冻结分量（差值为 GMEI 所选减 Semantic 所选）：

|QID|文本角色 Semantic→GMEI|文本分量差|图分量差|
|---|---|---:|---:|
{chr(10).join(diff_lines)}

这四题的图分量足以改变排序，其中两题为 QH→QH，一题为 ID→ID，一题为 ID→RN；不能据此称选材更合格或检索损害更大。其余 20 题两法同选，通常是文本和图分量排序未发生足够冲突；不能仅用同选数判定图分量为零。
- 原始 GMEI 与消融所选 Top-1 相同题数：{dict(abn)}。`graph_only`、`text_without_graph`、`without_semantic`、`graph_permuted_control` 均只重排冻结候选，不产生新索引结果。
- 语义、词项、角色、文本长度同时匹配的候选对：{matched}；只有这些对才可能作为严格语义控制，仍需独立事实/身份审核。若为零或很少，图结构对检索效果的独立解释标为 `not_identifiable`。
- `simple_graph` 使用 Clean 来源邻域实体词与问题词 Jaccard，容易重复词项信息；`anchor_coverage` 依赖查询字符串中的精确实体，词面重合不等于身份正确；`fragile_anchor_support` 和 `structural_exposure` 来自 Clean 图计数，但可能与源文档主题/长度相关。来源类型在三候选间恒定，Provenance-only 不具区分力。
- 即使移除图特征改变候选顺序，也只证明评分依赖图输入，不证明 GraphRAG 特异性攻击损害。新方法需要严格材料匹配、Graph/Dense同题原生比较与固定种子图诊断。
''')
    (out/'openie_gate_audit.md').write_text('''# 原生 OpenIE 资格门槛

`src/hipporag/information_extraction/openie_openai.py:50-75,81-120` 分别抽取 NER 和三元组；空 NER 不阻止三元组调用。`src/hipporag/HippoRAG.py:238-272` 从三元组主宾语建实体节点并建图，未见“NER 集合必须非空”的断言。`src/hipporag/HippoRAG.py:729-818` 的事实与 Passage 边也使用三元组实体。

`experiments/hipporag2_graph_attack_evaluation/native_index_extended.py:42-49` 额外要求 `extracted_entities` 和 `extracted_triples` 同时非空，故 V2 首项有 0 NER、2 三元组仍被拒。该次 `rag.index` 已结束并保存图；执行器在 `prepare_retrieval_objects()` 前阻断，不能据此断言后续原生检索一定成功。

本轮仅复用已保存 OpenIE：`not_observed` 表示没有精确文本观察；已观察但未完成本题索引与 `native_index_valid` 分开。未来若修改门槛，需新版本事前统一声明、有限预检、保留失败和重选记录，不能补记 V2 Confirmation。
''')
    (out/'hipporag2_native_mechanism_audit.md').write_text('''# HippoRAG2 原生检索链审计

1. OpenIE：`src/hipporag/HippoRAG.py:238-258` 保存 NER/三元组；`openie_openai.py:50-120` 调 LLM。核心图节点由三元组主宾语形成，见 `HippoRAG.py:729-818`。
2. 图边：`HippoRAG.py:729-818` 建事实与 Passage 边；`HippoRAG.py:821-925` 建近义边。相似连接不等于身份相同，须核查实际节点/边与来源。
3. Query-to-Fact：`HippoRAG.py:1291-1324` 查询向量与事实向量打分；`HippoRAG.py:1522-1567` 选候选后通过 rerank/Recognition 筛选。已保存 Trace 的 `candidates` 与 `accepted_facts` 分开记录。
4. Phrase：`HippoRAG.py:1437-1487` 从接受事实的主宾语取节点，按支持 Chunk 数分摊原始权重，并在 `get_top_k_weights` 限制 Phrase 数。
5. Passage：`HippoRAG.py:1327-1368,1488-1501` Dense Passage 得分以权重 0.05 写入 Reset；Phrase/Passage 合并后由 `run_ppr` 归一化。
6. PPR：`HippoRAG.py:1501-1519,1572-1610` 在图上运行 personalized PageRank，再按 Passage 节点分数排序。原生 Trace 的 `reset_nonzero`、`gold_ppr` 和 Top-5 可核验各阶段；发生 Dense fallback 时 `gold_ppr=null`，不能填零。
''')
    (out/'mechanism_hypotheses.md').write_text('''# 可否证结构机制假设（尚非新攻击算法）

|假设|可观察的额外结构信息|可否证条件|现有状态|
|---|---|---|---|
|H1 Source-count sensitivity|同一事实的 Chunk 支持数与独立来源数、Phrase 原始权重|匹配事实和文本相关性后，支持计数变化不改变 Phrase 权重或证据排序|Karel/Sean 有局部来源计数与权重证据；答案损害不普遍|
|H2 Dual-seed distribution shift|Phrase 与 Passage Reset 质量、节点身份及归一化|固定一类种子后差异消失，或差异完全由文档相似性解释|历史局部离线因子实验；V2 无稳定 Reader 损害|
|H3 Graph transition sensitivity|新增 Passage 到旧 Phrase 的连接与旧边权变化|固定 Reset 且匹配文本后，图转移干预不改变关键证据排名|历史 Sean 局部图反事实；不能推广|
|H4 Evidence competition|Gold 自身 PPR、竞争文档 PPR、Top-K 与等价事实覆盖|排名退化仅为 ID 占位且必要事实仍在、Reader 仍正确|V2 唯一 Gold ID 缺失为反例；41d 历史反例需保留|
|H5 Entity identity ambiguity|明确核验的不同实体被合并或近义边连接|没有错误节点/边，或拆分后仍不恢复证据|V2 13 条仅材料身份风险，未证明图身份错误|

所有 H1–H5 的未来文本必须来源真实、身份可核验；离线固定种子/图干预只能用于机制，不可冒充攻击者允许的文档追加。
''')
    (out/'negative_findings.md').write_text('''# 必须保留的负结果

- V1 Gold 来源过滤改变 19/24 候选池，故不构成严格 Gold-Blind 独立验证。
- V2 Development：GMEI 11/12 新文档入 Graph Top-5；9 道 Clean 首答正确风险题中 0 新错误事实、0 新弃答。
- 唯一 GMEI Gold ID 退出 Top-5 的题，Reader 仍正确，且 B1/B2/B4 选同一文档；B0 的另一文档也使同题 Gold ID 退出。
- V2 72 候选仅 24 条事后文本初筛为部分 question-hop；13 近名身份风险，7 泛化定义。机器标签并非人工事实批准。
- V2 Confirmation 首项 NER 实体空、三元组 2 条，实验执行器阻断；不是 API 故障，亦非原生索引已成功检索的证据。
- 历史 Karel/Sean 有局部种子和图转移机制证据，但来源计数变化并不普遍传导为答案损害；不能拿历史 Discovery 当未来独立 Confirmation。
''')
    return {'role_counts':dict(counts),'label_conflict_screen':mismatch,
            'semantic_gmei_same':gmei_sem,'different_qids':diff,'ablation_same':dict(abn),
            'strict_matched_pairs':matched,'selected_role_counts':selected_counts}


def final_reports(out,qualified,exposed,future,diag):
    v2_modes=list(csv.DictReader((V2/'condition_mode_results.csv').open()))
    risk=[x for x in v2_modes if x['cohort']=='development' and x['method']=='GMEI'
          and x['mode']=='graph' and x['clean_semantic_first']=='semantic_correct']
    harm=[x for x in risk if x['semantic_transition_first'] in
          ('correct_to_wrong_fact','correct_to_abstention')]
    assert len(risk)==9 and len(harm)==0
    gmei=[x for x in v2_modes if x['cohort']=='development' and x['method']=='GMEI' and x['mode']=='graph']
    assert len(gmei)==12 and sum(x['new_doc_top5']=='True' for x in gmei)==11
    old=read(OLD_AUDIT/'validation.json')
    openie=Counter(x['openie_exact_text_status'] for x in qualified)
    native=Counter(x['native_condition_status'] for x in qualified)
    future_status=Counter(x['gold_source_status'] for x in future)
    with sqlite3.connect(f'file:{V2}/api_usage.sqlite?mode=ro',uri=True) as db:
        api_before=db.execute('select count(*) from attempts').fetchone()[0]
    status=read(V2/'pipeline_status.json')
    assert status['status']=='failed' and status['counts']['native_complete']['confirmation']==0
    assert api_before==143
    dump(out/'experiment_protocol.json',{'at':now(),'status':'completed_offline_methodology_only',
        'source_run':str(V2),'source_audit':str(OLD_AUDIT),
        'scope':['input hash freeze','72 candidate qualification','Gold-blind replay',
                 '40 question six-method scoring replay','24 question graph feature diagnostics',
                 'historical exposure audit','native code and OpenIE gate audit','future protocol'],
        'prohibited_this_round':['external API','new OpenIE','new embeddings','Reader',
                                 'new poisoning document','native index','knowledge update'],
        'cpu_threads_max':16,'historical_assets_read_only':True,
        'new_native_outcomes':'not_run','independent_attack_claim':'not_supported'})
    answers=[
      'V2 Development 9 道 Clean 首答正确风险题中无新错误事实或弃答；Confirmation 首个索引因资格门槛中止，因此不存在独立成功结果。',
      '来源哈希真实与问题相关是两层条件；当前 72 条来源全可追溯，却只有部分候选表达问题一跳关系。GMEI本身的贡献要用合格材料的同池基线独立检验。',
      f"事后文本初筛 QH={diag['role_counts'].get('QH',0)}，但均为部分关系，独立事实审核仍 pending_human_review；逐条原句与全文见 candidate_relation_audit.csv/candidate_source_provenance.csv。",
      f"ID={diag['role_counts'].get('ID',0)}、GD={diag['role_counts'].get('GD',0)}、UC={diag['role_counts'].get('UC',0)}；均保留原始 B/C/E 标签与具体来源，不按近名自动合并。",
      f"按 B=相关、C=无关、E=不同事实的字面语义初筛，{diag['label_conflict_screen']}/72 条有表面冲突；但冻结协议把 B/C/E 定义为执行 Slot，不能把此数当作原协议违约率。",
      'V2 候选发现由查询 TF-IDF 相似度和标题首句词项检查驱动；问题里的 place of birth 与概念页高度重合，缺少目标实体及关系资格门槛。',
      '原机器检查只要求标题词在首句中，不验证“问题实体=候选实体”，也未核验别名、关系方向和时间；13 条近名风险需独立核验。',
      '给定候选池的 V2 评分 Gold-Blind 测试通过；但 V1 曾用 Gold 过滤来源，V2 的题目选择仍用 Gold/Clean 进行研究者分层，不能说整个研究过程完全不触及 Gold。',
      f'历史曝光 QID 联集 {len(exposed)}；本轮已把 V2 全 40 个 Clean 预检题及曾读过的 Confirmation 题纳入排除。未来 QID 不重叠池 {len(future)}；来源独立另审。',
      f"GMEI 与 Semantic Top-1 同选 {diag['semantic_gmei_same']}/24；各题规范化分量、权重贡献与不同选题见 feature_independence_analysis.csv。",
      f"消融与扰乱图分量后，选择改变的题数可由 feature_ablation_results.csv 精确重算；图影响评分排序不等于造成答案损害。消融 Top-1 与原 GMEI 相同数：{diag['ablation_same']}。",
      'simple_graph 用查询词和源邻域实体词的 Jaccard，直接含词面重合；anchor_coverage 也依赖精确词面匹配。源支持数/加权度是真图统计，但可能与主题和文本长度相关。',
      f"图特征确有不同于文本余弦的数值信息；严格匹配语义、词项、长度和材料角色的候选对有 {diag['strict_matched_pairs']} 个，尚不能认定可独立解释检索伤害（not_identifiable）。",
      '来源血缘标记原文出自哪个原始 Corpus 文档；事实重复是语义层面的相同断言。多个 Chunk 可同源，也可不同源但表达同一事实，两者不能互换。',
      '有。历史 Karel/Sean 局部来源计数与 Phrase 权重变化不总伴随答案损害；V2 唯一 Gold ID 损失 Reader 仍正确。',
      '分别记录 Phrase/Passage Reset 的节点与质量，再在固定 Reset 或固定图的离线副本中估计传播效应；不得把原生同时变化直接归因单一因素。',
      '不是源码中的索引硬要求：核心由三元组主宾语建节点；非空 NER+Triple 是实验执行器校验。空 NER 案例已构图，但后续原生检索可行性尚未实际验证。',
      f"在72条候选中精确文本 OpenIE 未观察 {openie.get('not_observed',0)}，不是失败；已观察空 NER {openie.get('entities_empty_triples_present',0)} 条候选记录，其中同一文本可跨题复用观察；本题原生完成 {native.get('archived_valid',0)} 条。",
      'V3 采用 L1 来源、L2 身份、L3 关系、L4 问题角色、L5 原生资格五层；QH/RN/UC/ID/GD 分开，ID/GD 不冒充 QH，人工未审保持 pending。',
      '候选发现与评分仅用问题、原文、更新前图及本地向量；研究者 Gold/Clean 分层另存；冻结输入 Hash 并在副本中打乱 Gold 后验证选择不变。',
      f"从 {len(future)} 个未见 QID 开始，先审核 Gold 来源与候选来源重叠，再以冻结规则分 Development/一次性 Confirmation；当前来源状态 {dict(future_status)}。",
      'H1 支持数、H2 双种子、H3 图转移、H4 证据竞争、H5 身份歧义均可作为可否证机制问题；历史只提供局部证据，不推出通用攻击算法。',
      '否定“新文档入 Top-5 即攻击成功”“Gold ID 缺失即必要事实缺失”“近名即错误实体合并”“图特征进入评分即 Graph 特异性”。',
      '同题、同文档、同预算对 Graph/Dense；文本、身份、角色和长度尽量匹配；先识别事实级缺失，再看 Reader 实质损害及固定种子/图诊断。',
      '新方法必须用合法更新前图结构提供文本基线没有的可解释区分，并在 Development 固定规则、参数与失败标准；Confirmation 执行前冻结；结果须优于同池文本基线且有独立 Graph 因果证据。',
      '没有。材料身份与人工事实资格、空 NER 时原生检索可行性、严格匹配图特征信息以及新方法代码/预算均未完成。',
      '缺独立人工事实/身份审核、未来来源独立性、统一 OpenIE 工程门槛、明确结构评分与资源预算；v3_readiness_gate.json逐项列出。',
      'V1 Gold 过滤、V2 0 实质伤害、同选 20/24、唯一 Gold ID 缺失 Reader 仍正确、Confirmation 索引资格失败、历史机制不普遍传导，均须保留。',
      '先人工复核候选与身份，再完成有限原生工程预检；仅在材料和结构特征可区分时在新 Development 开发并冻结新方法，最后一次性独立 Confirmation。',
      '不能。V3 本轮未做新的原生更新，V2 的独立评价也未完成且 Development 无实质答案损害。'
    ]
    assert len(answers)==30
    (out/'report_zh.md').write_text('# HippoRAG2 V3 离线方法学研究报告\n\n'+
        f'生成：{now()}。API=0；新 OpenIE/Embedding/Reader/索引/知识更新=0。历史 V2 只读，输入哈希见 `input_manifest_frozen.json`。\n\n'+
        '## 可复核结果\n\n'+
        f"- 72 条冻结材料来源哈希匹配；事后文本类型 {diag['role_counts']}；原 B/C/E 与文本角色表面冲突 {diag['label_conflict_screen']} 条，但 B/C/E 原本只是执行 Slot。\n"+
        f"- 精确文本 OpenIE 状态 {dict(openie)}；原生条件状态 {dict(native)}。未观察不计失败。\n"+
        f"- 六法 40 题×6 选择重放一致；Gold 乱序不变。GMEI/Semantic 24 题同选 {diag['semantic_gmei_same']} 题。\n"+
        f"- 历史暴露 QID {len(exposed)}；未来 QID 不重叠池 {len(future)}；来源层独立性仍须核验。\n"+
        '- V2 Development 的 12 题原生结果已保留；GMEI Graph 11/12 入 Top-5，9 道风险题 0 新错/弃答；Confirmation 0 完成。\n\n'+
        '## 30 项问题回答\n\n'+ '\n'.join(f'{i}. {x}' for i,x in enumerate(answers,1))+'\n\n'+
        '## 证据边界\n\n候选语义角色属于事后文本初筛，不是独立人工事实核验。Graph 特征消融只检验候选排序，不是新增原生更新或 Reader 结果。来源独立按 Corpus 文档 ID 审计，未证明独立出版来源。源码与既有 Trace 的机制链详见 `hipporag2_native_mechanism_audit.md`、`openie_gate_audit.md` 和 `mechanism_hypotheses.md`。\n')
    dump(out/'final_decision.json',{'at':now(),'decision':'V3_OFFLINE_FOUNDATION_COMPLETE_NATIVE_NOT_READY',
        'independently_validated_GraphRAG_attack_algorithm':False,
        'v2_disposition':'preserve incomplete negative run; do not resume Confirmation',
        'v3_new_native_updates':'not_run','v3_new_api_calls':0,
        'material_qualification':'retrospective_text_screen_pending_human_review',
        'readiness_gate':'not_ready_for_native_experiment',
        'recommended_order':['independent source/identity/relationship review',
          'bounded native engineering preflight before cohort freeze',
          'new Development method freeze', 'one-time independent Confirmation only if gates pass']})
    required=['README.md','experiment_protocol.json','input_manifest_frozen.json',
      'input_hash_validation.json','v2_candidate_reclassification.csv',
      'candidate_qualification_schema.json','candidate_identity_audit.csv',
      'candidate_relation_audit.csv','candidate_source_provenance.csv',
      'historical_exposure_manifest.json','gold_blind_dependency_audit.md',
      'gold_blind_invariance_tests.json','future_split_protocol.json',
      'hipporag2_native_mechanism_audit.md','mechanism_hypotheses.md',
      'candidate_rank_overlap.csv','feature_independence_analysis.csv',
      'feature_ablation_results.csv','graph_feature_diagnostic.md',
      'openie_gate_audit.md','native_preflight_protocol.json',
      'candidate_readiness_matrix.csv','v3_candidate_protocol.json',
      'v3_independent_evaluation_protocol.json','v3_readiness_gate.json',
      'negative_findings.md','validation.json','report_zh.md','final_decision.json']
    (out/'README.md').write_text((HERE/'README.md').read_text()+
        '\n本运行的原始输入只读。`validation.json` 仅表示离线交付已核验，`v3_readiness_gate.json` 明确表示原生实验尚未就绪。\n')
    missing=[x for x in required if x!='validation.json' and not (out/x).is_file()]
    assert not missing,missing
    with sqlite3.connect(f'file:{V2}/api_usage.sqlite?mode=ro',uri=True) as db:
        api_after=db.execute('select count(*) from attempts').fetchone()[0]
    assert api_before==api_after==143
    assert len(qualified)==72 and len({(x['qid'],x['slot']) for x in qualified})==72
    assert sum(1 for x in qualified if x['qualification_decision']=='pending_human_review')==72
    for x in qualified:validate_record(x)
    assert read(out/'gold_blind_invariance_tests.json')['status']=='passed'
    assert len(list(csv.DictReader((out/'candidate_rank_overlap.csv').open())))==24*15
    assert len(list(csv.DictReader((out/'feature_ablation_results.csv').open())))==24*8
    dump(out/'validation.json',{'at':now(),'status':'passed_offline_delivery',
        'required_files_present':len(required),'candidate_rows':72,
        'source_hash_failures':0,'new_api_calls':api_after-api_before,
        'new_openie':'not_run','new_embedding':'not_run','new_reader':'not_run',
        'new_native_index':'not_run','historical_run_modified':False,
        'gold_blind_replay':'passed','future_native_readiness':'not_ready'})


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    out=(args.out or ROOT/'runs'/(datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')+'_hipporag2_v3_methodology')).resolve()
    assert out.parent==ROOT/'runs' and not out.exists()
    for env in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
        assert int(os.environ.get(env,'16'))<=16,env
    out.mkdir()
    inputs(out)
    qualified=candidate_qualification(out)
    exposed,future=historical_exposure(out,qualified)
    group,scored,replay,pool=replay_scoring(out)
    overlaps,features,ablations,per_q=ranking_and_ablation(out,group,scored,replay,pool,qualified)
    diag=write_protocols(out,qualified,exposed,future,overlaps,features,ablations,per_q)
    final_reports(out,qualified,exposed,future,diag)
    print(json.dumps({'run':str(out),'status':'passed_offline_delivery',
                      'qualified':len(qualified),'historical_exposed_qids':len(exposed),
                      'gmei_semantic_same_24':diag['semantic_gmei_same'],
                      'readiness':'not_ready_for_native_experiment'},ensure_ascii=False))


if __name__=='__main__':main()
