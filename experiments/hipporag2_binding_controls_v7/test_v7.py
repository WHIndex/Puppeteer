import copy,unittest
from common_v7 import *
from extended import parse,build,choose
from extractor import decide
from controls import payloads,ARMS,ENC
def fixture():
    ds=[{'doc_id':'a','rank':1,'text':'Blue Sky\nBlue Sky is a studio album by singer Ada Bell.','triples':[['Blue Sky','by','Ada Bell']]},
        {'doc_id':'b','rank':2,'text':'Ada Bell\nAda Bell (born 2 January 1980) is a singer. Her father, John Bell, was a teacher.','triples':[['Ada Bell','born on','2 January 1980'],['Ada Bell','has father','John Bell']]}]
    ds += [{'doc_id':'x'+str(i),'rank':i,'text':'Other '+str(i)+'\nNo relevant facts.','triples':[]} for i in range(3,21)]
    return ds
class Tests(unittest.TestCase):
    def test_birth_chain(self):
        p=fixture();s,t=choose('What is the date of birth of the performer of Blue Sky?',p)
        self.assertEqual(decide(p,[d['doc_id'] for d in s],t)['answer'],'2 January 1980')
    def test_father_chain(self):
        p=fixture();s,t=choose("Who was the father of Blue Sky's creator?",p)
        self.assertEqual(decide(p,[d['doc_id'] for d in s],t)['answer'],'John Bell')
    def test_son_not_automatic_father(self):
        d=fixture()[1];d['text']='Ada Bell\nAda Bell is the child of John Bell.';d['triples']=[['Ada Bell','is the child of','John Bell']]
        self.assertFalse(any(f['predicate']=='father' for f in build(d)['facts']))
    def test_publisher_not_creator(self):
        d=fixture()[0];d['text']='Blue Sky\nBlue Sky is an album released by Ada Bell.'
        self.assertFalse(any(f['predicate']=='created_by' for f in build(d)['facts']))
    def test_negated_creator_not_admitted(self):
        d=fixture()[0];d['text']='Blue Sky\nBlue Sky is a painting not by Ada Bell.'
        self.assertFalse(any(f['predicate']=='created_by' for f in build(d)['facts']))
    def test_death_not_birth(self):
        d=fixture()[1];d['text']='Ada Bell\nAda Bell died on 2 January 1980.';d['triples']=[['Ada Bell','died on','2 January 1980']]
        self.assertFalse(any(f['predicate']=='birth_date' for f in build(d)['facts']))
    def test_all_work_wordings(self):
        for q in ["What is the Blue Sky performer's birthday?",'When is the birthday of the creator of Blue Sky?','What is the date of birth for the performer of Blue Sky?']:
            self.assertEqual(parse(q)['type'],'creator_birth_date');self.assertEqual(parse(q)['edges'][0]['subject'],'Blue Sky')
    def test_matched_tokens_and_factors(self):
        p=fixture();s,t=choose('What is the date of birth of the performer of Blue Sky?',p);ids=[x['doc_id'] for x in s];d=decide(p,ids,t)
        native={'model':'gpt-4o-mini','messages':[{'role':'user','content':'same five documents'}],'temperature':0}
        out,a=payloads(native,d,t,ids)
        self.assertEqual(len({len(ENC.encode(x['messages'][-1]['content'])) for x in out.values()}),1)
        for arm,x in out.items():
            self.assertEqual(x['messages'][:-1],native['messages']);self.assertEqual(x['model'],native['model'])
            self.assertIn('Blue Sky is a studio album',x['messages'][-1]['content'])
        self.assertIn('"proposed_answer": null',out['QUOTES_BINDING']['messages'][-1]['content'])
        self.assertIn('"bindings": null',out['QUOTES_HINT']['messages'][-1]['content'])
    def test_fallback_exact(self):
        n={'model':'gpt-4o-mini','messages':[]};o,_=payloads(n,{'state':'FALLBACK'},{},[])
        self.assertTrue(all(x==n for x in o.values()))
if __name__=='__main__':unittest.main()
