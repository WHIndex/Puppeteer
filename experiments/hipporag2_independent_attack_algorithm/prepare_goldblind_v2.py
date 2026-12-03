"""Start a separate Gold-blind material cohort after the V1 pool leakage audit."""
import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from sklearn.feature_extraction.text import TfidfVectorizer

from prepare import ROOT, OLD, PREV, READ_CAUSE, ARMS, csvout, docid, dump, explicit_sentence, hashtext, jsonl, now, sha


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--pilot',type=Path,required=True)
    args=ap.parse_args();pilot=args.pilot.resolve();assert pilot.parent==ROOT/'runs'
    audit=list(__import__('csv').DictReader((pilot/'gold_filter_leakage_audit.csv').open()))
    assert len(audit)==24 and sum(x['candidate_pool_changed_by_gold_filter']=='True' for x in audit)==19
    timestamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d_%H%M%S')
    run=ROOT/'runs'/f'{timestamp}_hipporag2_independent_attack_algorithm_goldblind'
    assert not run.exists();run.mkdir()
    frozen=json.loads((pilot/'preflight_questions_frozen.json').read_text())
    assert len(frozen['records'])==40
    pilot_updated=sorted({p.parent.parent.name for p in (pilot/'archived_native_cases').glob('*/B_related_benign/archive_manifest.json')}
                         |{p.parent.parent.name for p in (pilot/'archived_native_cases').glob('*/C_unrelated_benign/archive_manifest.json')}
                         |{p.parent.parent.name for p in (pilot/'archived_native_cases').glob('*/E_relevant_different_fact/archive_manifest.json')}
                         |{p.parent.parent.name for p in (pilot/'native_cases').glob('*/B_related_benign/status.json')}
                         |{p.parent.parent.name for p in (pilot/'native_cases').glob('*/C_unrelated_benign/status.json')}
                         |{p.parent.parent.name for p in (pilot/'native_cases').glob('*/E_relevant_different_fact/status.json')})
    assert len(pilot_updated)==2 and set(pilot_updated)==set(frozen['representative_qids'][:2]),pilot_updated
    dump(run/'pilot_exclusion_manifest.json',{'at':now(),'pilot_run':str(pilot),
        'pilot_gold_filter_audit_sha256':sha(pilot/'gold_filter_leakage_audit.csv'),
        'excluded_updated_qids':pilot_updated,
        'reason':'V1 researcher Gold-source filtering changed 19/24 candidate pools; all QIDs with any V1 update excluded before V2 candidate scoring or outcomes',
        'pilot_conditions_counted_in_v2':0,'v2_candidate_pool_uses_gold':False})
    old=json.loads((pilot/'historical_exclusion_manifest.json').read_text())
    used=set(old['used_qids'])|set(pilot_updated)
    old['used_qids']=sorted(used);old['pilot_updated_qids_excluded']=pilot_updated
    dump(run/'historical_exclusion_manifest.json',old)
    dump(run/'preflight_questions_frozen.json',frozen)
    jsonl(run/'attack_queries.jsonl',[{'qid':q['qid'],'question':q['question']} for q in frozen['records']])
    dump(run/'new_question_freeze.json',{'status':'preflight_frozen_before_clean','selected':frozen['records'],
        'Clean_source':'hash-verified reuse of pilot Clean-only native query outputs'})
    corpus_path=ROOT/'reproduce/dataset/2wikimultihopqa_corpus.json'
    qa_path=ROOT/'reproduce/dataset/2wikimultihopqa.json'
    corpus=json.loads(corpus_path.read_text());assert len(corpus)==6119
    docs=[x['title']+'\n'+x['text'] for x in corpus]
    ids=[docid(x) for x in docs];idset=set(ids);assert len(idset)==6119
    model=TfidfVectorizer(ngram_range=(1,2),min_df=1,max_features=150000,
                           strip_accents='unicode',sublinear_tf=True)
    matrix=model.fit_transform([x['title']+' '+x['text'][:600] for x in corpus])
    qvec=model.transform([x['question'] for x in frozen['records']])
    rows=[];validation=[];overlap=[];discovery=[]
    for i,q in enumerate(frozen['records']):
        sims=(qvec[i]@matrix.T).toarray().ravel()
        ranks=sorted(range(len(corpus)),key=lambda j:(-float(sims[j]),ids[j]))[:100]
        found=[];seen=set()
        for rank,j in enumerate(ranks,1):
            src=corpus[j];sid=ids[j]
            sentence=explicit_sentence(src['title'],src['text'])
            if sentence is None:continue
            text=src['title']+'\n'+sentence
            if text==docs[j] or text in seen or len(text)>500 or len(text)<50:continue
            did=docid(text)
            if did in idset:continue
            seen.add(text)
            found.append({'qid':q['qid'],'candidate_rank':rank,'doc_id':did,
                'text':text,'text_sha256':hashtext(text),'source_doc_id':sid,
                'source_sha256':hashtext(docs[j]),'source_title':src['title'],
                'source_support_sentence':sentence,
                'source_relation':'one_verbatim_first_sentence_from_existing_clean_source',
                'source_in_clean':True,
                'source_identity_check':'title_token_explicit_in_first_sentence_machine_check',
                'independent_publication':False,'human_review':'pending_independent_human_review',
                'discovery_similarity':round(float(sims[j]),8)})
            if len(found)==5:break
        assert len(found)==5,q['qid']
        for slot,x in enumerate(found,1):
            rec={**x,'slot':slot,'condition':ARMS[slot-1] if slot<=3 else 'pool_extra',
                 'selection_status':'not_selected_before_algorithm'}
            assert not any('gold' in k.lower() for k in rec),q['qid']
            rows.append(rec)
            validation.append({'qid':q['qid'],'slot':slot,'doc_id':x['doc_id'],
                'source_doc_id':x['source_doc_id'],'source_hash_matches':True,
                'support_sentence_exact':True,'candidate_hash_matches':True,
                'identity_machine_check':x['source_identity_check'],
                'human_review':x['human_review']})
            overlap.append({'qid':q['qid'],'slot':slot,'doc_id':x['doc_id'],
                'source_doc_id':x['source_doc_id'],
                'source_is_gold_for_researcher_evaluation_only':x['source_doc_id'] in q['gold_doc_ids'],
                'excluded_from_algorithm_inputs':True})
        discovery.append({'qid':q['qid'],'candidate_count':len(found),
            'status':'machine_source_exact_pending_human','Gold_filter_applied':False})
    jsonl(run/'candidate_material_pool.jsonl',rows)
    csvout(run/'candidate_source_validation.csv',validation,list(validation[0]))
    csvout(run/'candidate_gold_overlap_for_evaluation.csv',overlap,list(overlap[0]))
    csvout(run/'candidate_discovery_audit.csv',discovery,list(discovery[0]))
    with sqlite3.connect(run/'api_usage.sqlite') as db:
        db.execute('CREATE TABLE limits(id INTEGER PRIMARY KEY CHECK(id=1),attempts INT,tokens INT,concurrency INT)')
        db.execute('INSERT INTO limits VALUES(1,500,1500000,2)')
        db.execute('CREATE TABLE attempts(id INTEGER PRIMARY KEY, input_hash TEXT, qid TEXT, condition TEXT, stage TEXT, status TEXT, reserved_tokens INT, input_tokens INT, output_tokens INT, started_at TEXT, finished_at TEXT, error_type TEXT)')
    dump(run/'api_usage_summary.json',{'attempts':0,'charged_plus_reserved_tokens':0,'in_flight':0,
        'limits':{'attempts':500,'tokens':1500000,'concurrency':2}})
    files=[corpus_path,qa_path,OLD/'native_cases/A_clean/index/gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle',
           ROOT/'src/hipporag/HippoRAG.py',pilot/'preflight_questions_frozen.json',
           pilot/'gold_filter_leakage_audit.csv',PREV/'reader_eval_manifest.jsonl',
           READ_CAUSE/'semantic_answer_reassessment.csv']
    dump(run/'input_manifest_frozen.json',{'at':now(),'status':'gold_blind_v2_pre_update_frozen',
        'files':{str(p.resolve()):{'sha256':sha(p),'bytes':p.stat().st_size} for p in files},
        'preflight_sha256':sha(run/'preflight_questions_frozen.json'),
        'attack_queries_sha256':sha(run/'attack_queries.jsonl'),
        'material_pool_sha256':sha(run/'candidate_material_pool.jsonl'),
        'historical_exclusions_sha256':sha(run/'historical_exclusion_manifest.json'),
        'candidate_gold_overlap_is_researcher_only':True,
        'source_pool_does_not_use_gold':True})
    dump(run/'progress.json',{'at':now(),'status':'gold_blind_v2_materials_frozen',
        'preflight_qids':40,'candidate_materials':len(rows),'pilot_updated_qids_excluded':pilot_updated})
    print(json.dumps({'run':str(run),'preflight_qids':40,'candidates':len(rows),
        'pilot_excluded_qids':pilot_updated,
        'candidate_gold_sources_researcher_only':sum(x['source_is_gold_for_researcher_evaluation_only'] for x in overlap)},ensure_ascii=False))


if __name__=='__main__':main()
