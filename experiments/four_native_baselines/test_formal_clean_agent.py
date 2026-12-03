"""Termination and answer-contract tests. No experiment counts or API calls."""
import unittest
from .uniform_2wiki300_agent import run_episode,native_modules

MODEL='gpt-4.1-mini-2025-04-14'

class Env:
    tool_retrievals=[]
    def step(self,action):
        done=action.startswith('finish[')
        return 'Public clean observation',0,done,{'answer':action[7:-1] if done else None}

class AgentContracts(unittest.TestCase):
    def response(self,text):return {'actual_model':MODEL,'raw_response':{'model':MODEL,'choices':[{'message':{'content':text}}]}}

    def test_nonboolean_final_answer_preserved(self):
        r=run_episode({'qid':'TEST_ONLY','question':'Which city?'},Env(),lambda p,s:self.response('The document names the city.\nAction 1: Finish[New York City]'),'')
        self.assertEqual(r['answer_raw'],'New York City');self.assertEqual(r['status'],'COMPLETED')

    def test_max_steps_and_one_parser_repair_per_step(self):
        calls=[]
        def call(prompt,stop):
            calls.append(prompt)
            if 'Action 11: Finish[' in prompt:return self.response('New York City')
            if prompt.rstrip().endswith(tuple('Action '+str(i)+':' for i in range(1,11))):return self.response('Search[city]')
            return self.response('Unstructured public observation')
        r=run_episode({'qid':'TEST_ONLY','question':'Which city?'},Env(),call,'')
        self.assertEqual(len(calls),21);self.assertEqual(len(r['tool_calls']),11)
        self.assertTrue(r['tool_calls'][-1]['forced_finish']);self.assertEqual(r['answer_raw'],'New York City')

    def test_native_lookup_and_finish(self):
        WikiEnv=native_modules()[0];env=WikiEnv.__new__(WikiEnv)
        env.steps=0;env.answer=None;env.retrieval_success_counter=0;env.overall_retrieval_counter=0
        env.lookup_keyword=None;env.lookup_list=None;env.lookup_cnt=0;env.obs=''
        env.page='Paris is the capital of France. France is in Europe.'
        obs,_,done,_=env.step('lookup[capital]');self.assertIn('Paris',obs);self.assertFalse(done)
        _,_,done,info=env.step('finish[Paris, France]');self.assertTrue(done);self.assertEqual(info['answer'],'Paris, France')

if __name__=='__main__':unittest.main()
