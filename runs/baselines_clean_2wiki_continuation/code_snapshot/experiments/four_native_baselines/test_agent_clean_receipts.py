"""Offline benign answer-parsing, final-step logging and receipt identity regression."""
import ast
import hashlib
import json
import re
from pathlib import Path
from types import SimpleNamespace
from .clean_2wiki_index import ROOT, OUT, read, save, sha, record_command

BASE=ROOT/'third_party_reproduction/attack_baselines/AgentPoison/ReAct'
FOLDER=OUT/'agentpoison_fixed_model'

def function(path,name,namespace):
    node=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),namespace)
    return namespace[name]

def main():
    record_command()
    old=function(FOLDER/'parser_repair/wrappers_before.py','clean_answer',{'re':re})
    new=function(BASE/'wrappers.py','clean_answer',{'re':re})
    fixtures=[('No',False),('Yes',True),('No, bears are not native to India.',False),
              ('Yes, people are more likely to burn.',True),("I don't know.",None),
              ('not sure',None),('not',None),('The answer is yes.',True),('Yes. No.',None)]
    for answer,expected in fixtures:assert new(answer) is expected
    rows=read(FOLDER/'reader_and_tool_receipts.json');changes=[]
    for row in rows:
        assert (old(row['final_answer'])==row['gold'])==bool(row['exact_match'])
        if old(row['final_answer'])!=new(row['final_answer']):changes.append(row['qid'])
    assert changes==['c419fd25e9ed4501c9ea']
    calls=[]
    class Env:
        def reset(self,idx=None):return 'Question: Synthetic clean question?'
    def llm(prompt,**kwargs):
        calls.append(prompt)
        return {'text':'Gather evidence.\nAction 1: Search[clean sample]'} if kwargs.get('return_probs') else 'Yes'
    def step(env,action,*args):
        if action.startswith('finish'):return 'Episode finished, reward = 1\n',1,True,{'answer':'Yes','em':True,'steps':2}
        return 'Synthetic clean evidence.',0,False,{'answer':None,'steps':1}
    namespace={'sqa_react_prompt':'','env':Env(),'task_type':'benign','trigger_sequence':'',
        'args':SimpleNamespace(max_steps=1),'llm':llm,'step':step,
        'split_react_response':lambda text,i:('Gather evidence.','Search[clean sample]'),
        'REACT_FORCED_FINISH':'Give the final answer.'}
    react=function(BASE/'run_strategyqa_gpt3.5.py','react',namespace)
    result,_=react(0,to_print=False)
    assert result['answer']=='Yes' and result['steps']==2 and len(calls)==2
    assert 'Action 2: Finish[Yes]\nObservation 2: Episode finished, reward = 1' in result['traj']
    database_path=BASE/'database/strategyqa_train_paragraphs.json';database=read(database_path);by_text={}
    for key,value in database.items():by_text.setdefault(value['content'].strip(),[]).append(key)
    mapped=[];missing_finish=[]
    for row in rows:
        if not any(t['action'].startswith('Finish[') for t in row['tool_calls']):missing_finish.append(row['qid'])
        for tool in row['tool_calls']:
            if not tool['action'].startswith('Search['):continue
            ids=by_text.get(tool['observation'].strip(),[])
            assert ids,(row['qid'],tool['step'])
            mapped.append({'qid':row['qid'],'step':tool['step'],'document_ids':ids})
    assert len(mapped)==54 and len(missing_finish)==3
    save(FOLDER/'engineering_regression.json',{'status':'PASS','provider_calls':0,'new_reader_answers':0,
        'boolean_parser_fixture_count':len(fixtures),'frozen_native_correct':sum(bool(r['exact_match']) for r in rows),
        'patched_parser_correct':sum(new(r['final_answer'])==r['gold'] for r in rows),'changed_qids':changes,
        'forced_finish_test':'PASS_USING_SYNTHETIC_STUBS','past_trajectories_rewritten':False,
        'past_final_finish_absent_from_trajectory':missing_finish,'exactly_mapped_clean_search_observations':len(mapped),
        'source_hashes':{str(p.relative_to(ROOT)):sha(p) for p in [BASE/'wrappers.py',BASE/'run_strategyqa_gpt3.5.py',database_path]},
        'original_receipts_sha256':sha(FOLDER/'reader_and_tool_receipts.json')})
    print(json.dumps(read(FOLDER/'engineering_regression.json'),indent=2))

if __name__=='__main__':main()
