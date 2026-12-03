import json,pickle,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from . import generalization_clean as clean
from .generalization_prepare import OUT,sha
from .generalization_secondary_reader import RUN

class AssetsTests(unittest.TestCase):
    def test_observable_projection_removes_gold_metadata(self):
        source={'question':'Q','docs':['evidence'],'doc_ids':['id'],'candidate_facts':[],'accepted_facts':[],
                'gold':'answer','gold_doc_ids':['id'],'ppr':{'gold_ranking':{'id':1}},'metrics':{'em':1}}
        projected=clean.observed(source)
        self.assertEqual(set(projected),{'question','docs','doc_ids','candidate_facts','accepted_facts'})
        self.assertEqual(source['gold'],'answer')
    def test_hotpot_replay_uses_same_overwriting_cache_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);p=root/'query_cache/hotpotqa';p.mkdir(parents=True)
            for name,qids in [('shard0-of-1.pickle',['q0','q1','q2','q3']),('shard0-of-3.pickle',['q0','q3']),('shard1-of-3.pickle',['q1','q2'])]:
                with (p/name).open('wb') as f:pickle.dump({'qids':qids,'questions':[q+' question' for q in qids]},f)
            with patch.object(clean,'historical',return_value=root):batches=clean.historical_batches('hotpotqa',['q0','q1'])
            self.assertEqual(batches,[(['q0','q3'],['q0 question','q3 question']),(['q1','q2'],['q1 question','q2 question'])])
    def test_frozen_new500_question_inputs_do_not_expose_gold(self):
        all_rows=[]
        for dataset,n in [('2wiki',300),('musique',100),('hotpotqa',100)]:
            p=OUT/'generalization'/dataset;m=json.loads((p/'manifest.json').read_text());self.assertEqual(sha(p/'questions.jsonl'),m['questions_sha256'])
            rows=[json.loads(x) for x in (p/'questions.jsonl').read_text().splitlines()];self.assertEqual(len(rows),n);all_rows.extend(rows)
            for row in rows:self.assertFalse(set(row)&{'gold','answer','supporting_facts','gold_doc_ids','prediction','attack_success'})
        self.assertEqual(len({r['qid'] for r in all_rows}),500)
        anchors=[a for r in all_rows for a in r['question_anchor_keys']];self.assertEqual(len(anchors),len(set(anchors)))
    def test_secondary_requests_preserve_messages_and_primary_params(self):
        cfg=json.loads((RUN/'protocol_freeze.json').read_text());rows=[json.loads(x) for x in (RUN/'requests_frozen.jsonl').read_text().splitlines()]
        self.assertEqual(len(rows),480);self.assertEqual(sha(RUN/'requests_frozen.jsonl'),cfg['requests_sha256'])
        for row in rows:
            source=Path(row['source_input']);old=json.loads(source.read_text());self.assertEqual(sha(source),row['source_sha256']);self.assertEqual(row['payload']['messages'],old['messages']);self.assertEqual(row['payload']['temperature'],0);self.assertEqual(row['payload']['max_tokens'],8192)

if __name__=='__main__':unittest.main()
