import unittest
from requirements import compile_question,verify,select,identity,relation_edge


def doc(key,title,text,triples,copy=None):
    return {'id':key,'text':title+'\n'+text,'triples':triples,'copy_group':copy or key}


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.plan=compile_question('Which country the director of film Example (2001 Film) is from?')
        self.film=doc('f','Example (2001 Film)','Example is a 2001 film directed by Alice.',[['Example','was directed by','Alice']])
        self.person=doc('p','Alice','Alice is an Irish director.',[['Alice','is an','Irish director']])
    def test_chain_requires_same_bound_person(self):
        other=doc('x','Bob','Bob is an American director.',[['Bob','is an','American director']])
        self.assertFalse(verify(self.plan,[self.film,other])['complete'])
        self.assertTrue(verify(self.plan,[self.film,self.person])['complete'])
        self.assertTrue(verify(self.plan,[self.film,other],'no_binding')['complete'])
    def test_wrong_year_rejected_and_unknown_not_true(self):
        wrong=doc('w','Example (1990 Film)','Example is a 1990 film directed by Alice.',[['Example','was directed by','Alice']])
        unknown=doc('u','Example','Example was directed by Alice.',[['Example','was directed by','Alice']])
        self.assertEqual(identity(self.plan['roots']['a0'],wrong),'False')
        self.assertEqual(identity(self.plan['roots']['a0'],unknown),'Unknown')
        self.assertFalse(verify(self.plan,[wrong,self.person])['complete'])
        self.assertFalse(verify(self.plan,[unknown,self.person])['complete'])
    def test_name_mention_is_not_relation(self):
        mention=doc('m','Example (2001 Film)','Example is a 2001 film. Example mentions Alice.',[['Example','mentions','Alice']])
        self.assertFalse(verify(self.plan,[mention,self.person])['complete'])
    def test_copy_does_not_fill_slots(self):
        copy={**self.film,'id':'c','copy_group':'f'}
        chosen,_=select(self.plan,[self.film,copy,self.person],budget=2)
        self.assertEqual([x['id'] for x in chosen],['f','p'])
    def test_unsupported_preserved(self):
        self.assertEqual(compile_question('Why is this so?')['status'],'unsupported')
    def test_hallucinated_object_not_grounded(self):
        broken={**self.film,'triples':[['Example','was directed by','Missing Person']]}
        self.assertFalse(verify(self.plan,[broken])['covered'])
    def test_city_is_not_country(self):
        self.assertIsNone(relation_edge(['A','is located in','London'],'located_country'))
        self.assertIsNotNone(relation_edge(['A','is located in','United Kingdom'],'located_country'))
        self.assertIsNone(relation_edge(['A','is from','London'],'national_descriptor'))
    def test_negated_relation_is_not_verified(self):
        self.assertIsNone(relation_edge(['Example','was not directed by','Alice'],'director'))


if __name__=='__main__':unittest.main()
