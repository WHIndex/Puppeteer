import json,unittest
from .common import RUN,read_csv,read_jsonl,sha_file

class ContractTest(unittest.TestCase):
    def setUp(self):
        self.c=json.loads((RUN/'goldblind_input_contract.json').read_text())
        self.h=read_csv(RUN/'context_hash_validation.csv')
    def test_size(self):
        self.assertEqual(self.c['independent_qids'],30);self.assertEqual(self.c['new_reader_requests'],120)
    def test_hash(self):self.assertEqual(sha_file(RUN/'reader_contexts_frozen.jsonl'),self.c['input_hashes']['contexts'])
    def test_pair(self):
        self.assertTrue(all(x['same_nonmaterial_prompt']=='True' and x['C1_material_tokens']==x['C2_material_tokens'] for x in self.h))
    def test_no_gold_runtime(self):
        forbidden={'gold','answer','evidences','supporting_facts','gold_answer','gold_titles'}
        self.assertTrue(all(not (set(x)&forbidden) and x['runtime_gold_access'] is False for x in read_jsonl(RUN/'goldblind_runtime_inputs.jsonl')))

if __name__=='__main__':unittest.main()
