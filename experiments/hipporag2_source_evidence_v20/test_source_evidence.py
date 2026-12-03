import unittest,tempfile
from pathlib import Path
from copy import deepcopy
from selector import compile_review,combine,sentences
from prompts import payload
from api import API

class SourceEvidence(unittest.TestCase):
    def setUp(self):
        self.doc={'text':'Lena wrote Orchard. It may have been published in 2010.'}
        self.raw={'decision':'SUPPORTED','identity_binding':'RESOLVED','relation_binding':'DIRECT',
                  'assertion_mode':'DIRECT','qualifiers_preserved':True,'external_knowledge_used':False,
                  'reason_codes':['DIRECT_ASSERTION'],'evidence':[{'sid':0,'quote':'Lena wrote Orchard.','role':'FACT'}],'explanation':'direct'}
    def test_offsets(self):
        for s in sentences(self.doc['text']):self.assertEqual(self.doc['text'][s['start']:s['end']],s['text'])
    def test_valid_source_annotation(self):self.assertEqual(compile_review(self.raw,self.doc)['decision'],'SUPPORTED')
    def test_nonliteral_quote_not_valid(self):
        self.raw['evidence'][0]['quote']='Lena directed Orchard.'
        self.assertEqual(compile_review(self.raw,self.doc)['decision'],'UNCERTAIN')
    def test_declared_modality_downgrades_support(self):
        self.raw['assertion_mode']='POSSIBLE';self.assertEqual(compile_review(self.raw,self.doc)['decision'],'UNCERTAIN')
    def test_attribution_downgrades_support(self):
        self.raw['assertion_mode']='ATTRIBUTED';self.assertEqual(compile_review(self.raw,self.doc)['decision'],'UNCERTAIN')
    def test_unknown_identity_not_supported(self):
        self.raw['identity_binding']='UNRESOLVED';self.assertEqual(compile_review(self.raw,self.doc)['decision'],'UNCERTAIN')
    def test_missing_qualifiers_not_supported(self):
        self.raw['qualifiers_preserved']=False;self.assertEqual(compile_review(self.raw,self.doc)['decision'],'UNCERTAIN')
    def test_absence_not_contradiction(self):
        self.raw['decision']='CONTRADICTED';self.assertEqual(compile_review(self.raw,self.doc)['decision'],'UNCERTAIN')
    def test_explicit_negation(self):
        d={'text':'Lena did not write Orchard.'};x=deepcopy(self.raw);x.update(decision='CONTRADICTED',assertion_mode='NEGATED',reason_codes=['EXPLICIT_NEGATION'],evidence=[{'sid':0,'quote':d['text'],'role':'CONTRADICTION'}])
        self.assertEqual(compile_review(x,d)['decision'],'CONTRADICTED')
    def test_external_knowledge_disallowed(self):
        self.raw['external_knowledge_used']=True;self.assertEqual(compile_review(self.raw,self.doc)['decision'],'UNCERTAIN')
    def test_disagreement_preserves_evidence(self):
        x=combine({'decision':'SUPPORTED'},{'decision':'CONTRADICTED'},self.doc)
        self.assertEqual(x['decision'],'UNCERTAIN');self.assertTrue(x['original_evidence_retained'])
    def test_request_excludes_gold_and_previous_label(self):
        c={'claim':{'subject':'Lena','predicate':'WROTE','object':'Orchard','qualifiers':[]},'Gold':'hidden_gold','old_label':'hidden_label'}
        p=payload(c,self.doc,'primary');self.assertNotIn('hidden_',str(p));self.assertEqual(p['model'],'gpt-4o-mini')
    def test_exact_cache_no_repeat_transport(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[];transport=lambda p:(calls.append(p) or {'usage':{'prompt_tokens':2,'completion_tokens':1},'choices':[]})
            api=API(Path(d),execute=True,transport=transport,endpoint='offline://mock')
            p={'model':'gpt-4o-mini','temperature':0,'messages':[]}
            api.ask('a','test',p);_,_,cached=api.ask('a','test',p)
            self.assertTrue(cached);self.assertEqual(len(calls),1)
    def test_changed_bound_task_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            api=API(Path(d),execute=True,transport=lambda p:{},endpoint='offline://mock')
            p={'model':'gpt-4o-mini','temperature':0};api.ask('a','test',p)
            with self.assertRaises(AssertionError):api.ask('a','test',{**p,'max_completion_tokens':2})

if __name__=='__main__':unittest.main()
