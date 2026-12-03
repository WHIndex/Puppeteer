import unittest
import numpy as np
from utils import map_restricted_reset, topk_metrics, historical_provenance, chunk_id, duplicate_groups


class AnalysisTests(unittest.TestCase):
    def test_common_support_restricts_donor_and_recipient_symmetrically(self):
        donor_ids=['entity-a','chunk-a','entity-extra'];r=np.array([2.,3.,7.])
        common={'entity-a','chunk-a'}
        source, a=map_restricted_reset(donor_ids,r,donor_ids,common)
        target, b=map_restricted_reset(donor_ids,r,['chunk-a','entity-a','chunk-extra'],common)
        np.testing.assert_array_equal(source,[2,3,0]);np.testing.assert_array_equal(target,[3,2,0])
        self.assertEqual(a['unmapped_mass'],7);self.assertEqual(b['unmapped_mass'],7)
        self.assertEqual(a['retained_mass'],b['retained_mass'])

    def test_topk_coverage_and_boundary_do_not_confuse_single_gold_with_complete(self):
        ranked=[('a',.5),('repeat',.4),('b',.3),('other',.2)]
        rows=topk_metrics('test','native',ranked,{'a','b'},{'repeat'}, {'repeat':'known-source'}, ks=[2,3])
        self.assertEqual(rows[0]['recall'],.5);self.assertFalse(rows[0]['complete_evidence_coverage'])
        self.assertAlmostEqual(rows[0]['worst_gold_boundary_margin'],-.1)
        self.assertEqual(rows[0]['documents_without_verified_source'],1)
        self.assertTrue(rows[1]['complete_evidence_coverage'])
        self.assertEqual(rows[1]['worst_gold_boundary_margin'],0)

    def test_gold_removed_by_dedup_remains_a_strict_original_id_failure(self):
        row=topk_metrics('x','dedup',[('copy',.5),('b',.2)],{'original','b'},{'copy'},ks=[2])[0]
        self.assertEqual(row['recall'],.5)
        self.assertEqual(row['missing_gold_count'],1)
        self.assertEqual(row['worst_gold_rank'],float('inf'))
        self.assertFalse(row['complete_evidence_coverage'])

    def test_local_copy_pointer_establishes_original_provenance_but_body_alone_does_not(self):
        clean=[{'title':'Original','text':'Verified body.'},{'title':'Unrelated','text':'Verified body.'}]
        text='Profile\nVerified body.';cid=chunk_id(text)
        row={'group':'C','chunk_id':cid,'title':'Profile','text':'Verified body.',
             'sources':['local:reproduce/dataset/2wikimultihopqa_corpus.json#Original']}
        texts={chunk_id(x['title']+'\n'+x['text']):x['title']+'\n'+x['text'] for x in clean}
        texts[cid]=text
        provenance,audit=historical_provenance([row],'C',texts,clean)
        self.assertEqual(provenance[cid],provenance[chunk_id('Original\nVerified body.')])
        self.assertNotIn(chunk_id('Unrelated\nVerified body.'),provenance)
        self.assertFalse(duplicate_groups(texts,provenance)[0]['eligible'])
        self.assertTrue(audit[0]['exact_normalized_body_equal'])


if __name__=='__main__':unittest.main()
