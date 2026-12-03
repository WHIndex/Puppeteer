import argparse,subprocess,sqlite3
from common_v9 import *
def main(run,freeze_test):
    if not freeze_test:
        assert not run.exists();run.mkdir(parents=True)
        test=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
        put(run/'tests_development.json',{'returncode':test.returncode,'output':test.stderr});assert test.returncode==0
        put(run/'development_code_before.json',{str(p):sha(p) for p in CODE.glob('*.py')})
        progress(run,'DEVELOPMENT_READY');return
    assert (run/'development.completed.json').exists()
    assert not (run/'freeze.json').exists()
    protocol={'at':now(),'version':'V9','model':'gpt-4o-mini','new_questions':12,'source_components':12,
      'selection':'All remaining unexposed TWO-HOP validation components; no query-grammar filtering; SHA256 sort; one question per component; exactly12; no replacement by outcomes',
      'frozen_before':'Prospective question texts/source inspection, retrieval, planner outputs, outcomes',
      'planner':'Complete query to1..4 linear hops, question-only; invalid/uncertain retained as fallback, not excluded',
      'candidate_discovery':'Grounded source-prefix from Top20 -> literal intermediate entity -> existing exact-title passages, <=10; fill to30 with native ranks',
      'arms':['BASE','RANK30','BRIDGE30'],'final_docs':5,'identity':'creation/birth chronology impossible under130-year heuristic; pass warning to Reader; independently log final deterministic abstention',
      'semantics':'LLM-proposed source support + exact-span/binding validation, NOT a truth/semantic proof',
      'no_Gold_online':True,'new_indices':False,'new_OpenIE':False,'CPU_threads':16,'max_HTTP':330,'max_tokens':2050000,
      'failure_policy':'Keep all12 including failures, diagnostics and harms; no post-freeze rule changes','new_poisoned_or_normal_update_groups':'NOT_RUN'}
    freeze(run/'protocol.json',protocol)
    deps=[*CODE.glob('*.py'),CODE/'run.sh',run/'protocol.json',ROOT/'reproduce/dataset/musique.json',ROOT/'reproduce/dataset/musique_corpus.json']
    deps += [Path(p) for p in read(V8/'freeze.json')['files']]
    freeze(run/'freeze.json',{'at':now(),'files':{str(p):sha(p) for p in deps}})
    qa=read(ROOT/'reproduce/dataset/musique.json');split=read(V2/'benchmark/development_validation_test_split.json');by={q:c for c in split['components'] for q in c['qids']}
    excluded=set(read(V8/'selection_audit.json')['excluded_components'])
    excluded|={by[q]['component_id'] for q in read(V7/'development_audit.json')['real_development_questions']}
    # Additional exposure audit uses only identifiers, never scores, answers or
    # candidate question text. Any prior paid/cached inference marks its whole
    # source component exposed, including failed requests.
    exposure=[]
    for ledger in sorted((ROOT/'runs').glob('*/api_usage.sqlite')):
        if ledger.parent==run:continue
        with sqlite3.connect(f'file:{ledger}?mode=ro',uri=True) as db:
            tables=[t for t, in db.execute("select name from sqlite_master where type='table'") if t in ('attempts','events')]
            seenq=set()
            for table in tables:
                cols={r[1] for r in db.execute(f'pragma table_info({table})')}
                if 'qid' in cols:seenq|={str(q) for q, in db.execute(f'select distinct qid from {table}') if str(q) in by}
        components={by[q]['component_id'] for q in seenq};excluded|=components
        exposure.append({'ledger':str(ledger),'qid_count':len(seenq),'components':sorted(components)})
    put(run/'historical_api_exposure.json',exposure)
    candidates=[]
    for q in qa:
        c=by[q['id']]
        if not q['id'].startswith('2hop__') or c['seen'] or c['component_id'] in excluded or c['split']!='validation_groups':continue
        candidates.append({'qid':q['id'],'question':q['question'],'component':c['component_id'],'split':c['split']})
    candidates.sort(key=lambda x:(digest('V9_independent_sources|'+x['component']),digest('V9_question|'+x['qid'])))
    selected=[];seen=set()
    for q in candidates:
        if q['component'] in seen:continue
        selected.append(q);seen.add(q['component'])
        if len(selected)==12:break
    assert len(selected)==12
    freeze(run/'new_question_only.json',selected)
    freeze(run/'exposure_audit.json',{'excluded_components':sorted(excluded),'eligible_questions':len(candidates),'eligible_components':len({x['component'] for x in candidates}),
       'selected':selected,'historical_api_exposure_file':'historical_api_exposure.json','heldout_test_groups_used':False,'literal_source_components_disjoint':True,'unknown_semantic_alias_overlap':'NOT_PROVEN_ABSENT'})
    lookup={q['id']:q for q in qa};evaluation=[];packet=[]
    for x in selected:
        q=lookup[x['qid']];ss=[{'doc_id':'chunk-'+hashlib.md5((p['title']+'\n'+p['paragraph_text']).encode()).hexdigest(),'text':p['title']+'\n'+p['paragraph_text']} for p in q['paragraphs'] if p['is_supporting']]
        evaluation.append({**x,'gold':q['answer'],'gold_aliases':q['answer_aliases'],'gold_doc_ids':[d['doc_id'] for d in ss]});packet.append({**x,'gold_evaluation_only':q['answer'],'sources':ss})
    freeze(run/'new_evaluation_only.json',evaluation);jsonl(run/'source_review_packet.jsonl',packet)
    freeze(run/'evaluation_freeze.json',{str(run/f):sha(run/f) for f in ('new_question_only.json','new_evaluation_only.json','source_review_packet.jsonl','exposure_audit.json')})
    progress(run,'INDEPENDENT_FROZEN',questions=12,components=12);print(json.dumps(selected,ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);p.add_argument('--freeze-test',action='store_true');a=p.parse_args();main(a.run.resolve(),a.freeze_test)
