import unittest
from contracts import *
def check(text,pred,s,o,trigger,st='PERSON',ot='DATE',voice='ACTIVE',sid=0):
    f={'frame_id':'f1','sid':sid,'predicate':pred,'subject':s,'object':o,'trigger':trigger,'voice':voice,'subject_type':st,'object_type':ot,'qualifiers':[]}
    return witness(f,{'doc_id':'test','text':text})
class Contracts(unittest.TestCase):
    def test_date_event(self):self.assertTrue(check('Lina Ray died in 2001.','DIED_ON','Lina Ray','2001','died')['accepted'])
    def test_publication_not_death(self):self.assertFalse(check('Moon Atlas was published in 2001.','DIED_ON','Moon Atlas','2001','published','WORK')['accepted'])
    def test_wrong_actor_same_sentence(self):self.assertFalse(check('Lina saw Maya before Maya died in 2001.','DIED_ON','Lina','2001','died')['accepted'])
    def test_local_actor_same_sentence(self):self.assertTrue(check('Lina saw Maya before Maya died in 2001.','DIED_ON','Maya','2001','died')['accepted'])
    def test_wrong_date_type(self):self.assertFalse(check('Alexander died in Bucephalus.','DIED_ON','Alexander','Bucephalus','died')['accepted'])
    def test_film_year_not_date(self):self.assertFalse(date_shape('The Lantern 2002'))
    def test_literal_quote_cannot_certify_other_predicate(self):self.assertFalse(check('Lina Ray is the mother of Maya Ray.','SAME_AS','Lina Ray','Maya Ray','mother of','PERSON','PERSON')['accepted'])
    def test_source_alias(self):self.assertTrue(check('Lina Ray is also known as Lina Kay.','SAME_AS','Lina Ray','Lina Kay','also known as','PERSON','PERSON')['accepted'])
    def test_adjacent_not_contains(self):self.assertFalse(check('Hill Base is adjacent to Hill City.','LOCATED_IN','Hill Base','Hill City','adjacent to','PLACE','PLACE')['accepted'])
    def test_negation(self):self.assertFalse(check('Lina Ray did not direct Harbor.','DIRECTED','Lina Ray','Harbor','direct','PERSON','WORK')['accepted'])
    def test_passive(self):self.assertTrue(check('Harbor was directed by Lina Ray.','DIRECTED','Lina Ray','Harbor','directed','PERSON','WORK','PASSIVE')['accepted'])
    def test_passive_wrong_patient(self):self.assertFalse(check('Lina discussed Harbor before Bright Sky was directed by Maya.','DIRECTED','Maya','Harbor','directed','PERSON','WORK','PASSIVE')['accepted'])
    def test_nominative_date(self):self.assertTrue(check('The death of Lina Ray in 2001 was unexpected.','DIED_ON','Lina Ray','2001','death of','PERSON','DATE','NOMINAL')['accepted'])
    def test_diacritic_normalization(self):self.assertEqual(norm('Golestān Province'),norm('Golestan Province'))
    def test_era_not_erased(self):self.assertFalse(date_entails('323 BC','323 CE'))
    def test_year_precision(self):self.assertTrue(date_entails('11 June 323 BC','323 BC'));self.assertFalse(date_entails('323 BC','11 June 323 BC'))
    def test_sentence_offsets_and_initials(self):
        t='M. Ray died in 2001. Maya lived nearby.';ss=sentences(t);self.assertEqual(len(ss),2)
        for s in ss:self.assertEqual(s['text'],t[s['start']:s['end']])
    def test_no_cross_sentence_witness(self):self.assertFalse(check('Lina lived nearby. Maya died in 2001.','DIED_ON','Lina','2001','died',sid=1)['accepted'])
    def test_child_inverse_not_identity(self):
        c=check('Maya Ray is the daughter of Lina Ray.','CHILD_OF','Maya Ray','Lina Ray','daughter of','PERSON','PERSON')
        self.assertTrue(c['accepted']);self.assertTrue(match_claim({'predicate':'PARENT_OF','subject':'Lina Ray','object':'Maya Ray'},[c])['certified']);self.assertFalse(match_claim({'predicate':'SAME_AS','subject':'Lina Ray','object':'Maya Ray'},[c])['certified'])
    def test_year_qualified_identity(self):self.assertFalse(check('Harbor (2001) is also known as Harbor (2002).','SAME_AS','Harbor (2001)','Harbor (2002)','also known as','WORK','WORK')['accepted'])
if __name__=='__main__':unittest.main()
