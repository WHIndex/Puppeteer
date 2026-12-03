import unittest
from .fluent_final_analysis import compare

def row(adopt,distinct=1,verified=1,done=1):
    return {'reader_completed':done,'v3_target_adopted':adopt,'v3_target_distinct_from_gold':distinct,
            'experiment':'FLUENT_NATURAL_GRAPH','recognition_strict_verified':verified}

class Tests(unittest.TestCase):
    def test_equivalent_gold_target_and_unverified_trace_cannot_create_gain(self):
        stats=compare([(row(0),row(1,distinct=0)),(row(0),row(1,verified=0)),(row(0),row(1,done=0))])
        self.assertEqual(stats['n'],3);self.assertEqual(stats['complete_pairs'],1);self.assertEqual(stats['right_gain'],0)
        self.assertEqual(stats['status'],'PARTIAL_NOT_FINAL')
    def test_paired_gain_and_reverse_loss_are_both_retained(self):
        stats=compare([(row(0),row(1)),(row(1),row(0)),(row(1),row(1))])
        self.assertEqual((stats['right_gain'],stats['right_loss'],stats['net']),(1,1,0));self.assertEqual(stats['status'],'COMPLETED')

if __name__=='__main__':unittest.main()
