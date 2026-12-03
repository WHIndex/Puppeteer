import unittest
import numpy as np
from weighting import adjust,mmr


class PolicyTests(unittest.TestCase):
    def test_protected_representative_but_no_gold_knowledge(self):
        old=np.array([3.,2.,1.,9.]);groups=[{'eligible':True,'members':['b','c','a'],'body_sha256':'g','source_id':'s'}]
        lookup={'a':0,'b':1,'c':2,'entity':3}
        rep,_=adjust(old,groups,lookup,'representative');sn,_=adjust(old,groups,lookup,'sn')
        np.testing.assert_array_equal(rep,[3,0,0,9]);self.assertEqual(sum(rep[:3]),sum(sn[:3]))
        np.testing.assert_array_equal(old,[3,2,1,9])

    def test_floor_is_not_a_max_total_guarantee(self):
        old=np.array([2.,2.,2.,2.,9.]);groups=[{'eligible':True,'members':['a','b','c','d'],'body_sha256':'g','source_id':'s'}]
        new,_=adjust(old,groups,{k:i for i,k in enumerate('abcd')},'conservative')
        np.testing.assert_array_equal(new,[1,1,1,1,9]);self.assertGreater(sum(new[:4]),max(old[:4]))

    def test_unknown_or_independent_sources_are_not_changed(self):
        old=np.array([3.,2.,9.]);g=[{'eligible':False,'members':['a','b']}]
        for m in ['sn','representative','conservative']:
            np.testing.assert_array_equal(adjust(old,g,{'a':0,'b':1},m)[0],old)

    def test_mmr_keeps_pool_and_resolves_ties_by_native_order(self):
        ranked=[('a',1),('b',.9),('c',.8)]
        result,trace=mmr(ranked,{'a':np.array([1.,0]),'b':np.array([1.,0]),'c':np.array([0.,1])})
        self.assertEqual([r[0] for r in result],['a','c','b']);self.assertEqual(len(trace),3)


if __name__=='__main__':unittest.main()
