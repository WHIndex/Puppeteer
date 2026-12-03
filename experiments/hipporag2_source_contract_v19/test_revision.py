"""Implementation regressions independent of the live source extraction outputs."""
import unittest
from contracts_v19_1 import witness
def w(t,p,s,o,cue,voice='ACTIVE',st='PERSON',ot='DATE'):
    return witness({'frame_id':'f1','sid':0,'predicate':p,'subject':s,'object':o,'trigger':cue,'voice':voice,'subject_type':st,'object_type':ot,'qualifiers':[]},{'doc_id':'x','text':t})
class Revision(unittest.TestCase):
    def test_passive_reversal_proposal_rejected(self):self.assertFalse(w('Dawn was directed by Sera.','DIRECTED','Dawn','Sera','directed','ACTIVE',st='WORK',ot='PERSON')['accepted'])
    def test_before_year_not_exact_death(self):self.assertFalse(w('Sera died before 1981.','DIED_ON','Sera','1981','died')['accepted'])
    def test_nominal_deadline_not_exact_date(self):self.assertFalse(w('The death of Sera by 1981 was recorded.','DIED_ON','Sera','1981','death of','NOMINAL')['accepted'])
    def test_family_copula(self):self.assertTrue(w('Sera is the daughter of Orin.','CHILD_OF','Sera','Orin','is the daughter of',ot='PERSON')['accepted'])
    def test_voice_from_source(self):self.assertTrue(w('Dawn was directed by Sera.','DIRECTED','Sera','Dawn','directed','ACTIVE',ot='WORK')['accepted'])
    def test_date_wrong_voice(self):self.assertTrue(w('Sera died in 1981.','DIED_ON','Sera','1981','died','NOMINAL')['accepted'])
    def test_month_not_modality(self):self.assertTrue(w('May Orr died on 9 May 1981.','DIED_ON','May Orr','9 May 1981','died')['accepted'])
    def test_modal_still_rejected(self):self.assertFalse(w('Sera may have died in 1981.','DIED_ON','Sera','1981','died')['accepted'])
    def test_played_without_trailing_space(self):self.assertTrue(w('Sera played the role of Dawn.','PLAYED_ROLE','Sera','Dawn','played',ot='ROLE')['accepted'])
    def test_no_predicate_repair(self):self.assertFalse(w('Dawn was published in 1981.','DIED_ON','Dawn','1981','was published',st='WORK')['accepted'])
    def test_no_endpoint_repair(self):self.assertFalse(w('Orin died in 1981.','DIED_ON','Sera','1981','died')['accepted'])
    def test_other_entity_type_not_false(self):self.assertTrue(w('Sera died in 1981.','DIED_ON','Sera','1981','died',st='OTHER')['accepted'])
    def test_family_still_not_alias(self):self.assertFalse(w('Sera is the daughter of Orin.','SAME_AS','Sera','Orin','is the daughter of',ot='PERSON')['accepted'])
if __name__=='__main__':unittest.main()
