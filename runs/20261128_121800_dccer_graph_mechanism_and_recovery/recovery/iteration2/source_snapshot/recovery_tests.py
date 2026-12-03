import unittest
from .recovery_discovery import catalog,identity,added_claims,recover
from .recovery_source_audit import source_contract

class SourceRecoveryTests(unittest.TestCase):
    def test_explicit_lead_alias(self):
        trace={'docs':['Arthur Example\nArthur James Example (1900 – 1970) was a writer.'],'doc_ids':['d']}
        mapping,_=catalog(trace)
        self.assertEqual(identity('Arthur James Example',mapping),identity('Arthur Example',mapping))
    def test_ordinal_identity_not_merged(self):
        trace={'docs':['John Example III\nJohn Example III was a duke.','John Example IV\nJohn Example IV was a duke.'],'doc_ids':['a','b']}
        m,_=catalog(trace);self.assertNotEqual(identity('John Example III',m),identity('John Example IV',m))
    def test_ambiguous_short_alias_not_canonicalized(self):
        m={'john':{'John (author)','John (actor)'}}
        self.assertEqual(identity('John',m),'john')
    def test_paired_biography_locations(self):
        trace={'docs':['Alex Example\nAlex Example (Westhaven, 14 July 1575 – Eastford, 22 August 1653) was a prince.'],'doc_ids':['d']}
        _,a=catalog(trace);claims=added_claims('',trace,a)
        self.assertEqual({(c.predicate,c.object) for c in claims},{('place_of_birth','Westhaven'),('place_of_death','Eastford')})
    def test_parent_direction_explicit_wife(self):
        trace={'docs':['Child Example\nChild Example was a daughter of Father Example by his wife Mother Example.','Father Example\nFather Example was a writer.','Mother Example\nMother Example was a singer.'],'doc_ids':['a','b','c']}
        _,a=catalog(trace);claims=added_claims('',trace,a)
        self.assertIn(('Child Example','father','Father Example'),[(c.subject,c.predicate,c.object) for c in claims])
        self.assertIn(('Child Example','mother','Mother Example'),[(c.subject,c.predicate,c.object) for c in claims])
    def test_untyped_parent_pair_not_assigned(self):
        trace={'docs':['Child Example\nChild Example was a child of First Example and Second Example.'],'doc_ids':['a']}
        _,a=catalog(trace);self.assertFalse(added_claims('',trace,a))
    def test_starring_does_not_create_composer(self):
        trace={'docs':['Example Film\nExample Film starred Arthur Example.'],'doc_ids':['a']}
        _,a=catalog(trace);self.assertFalse(any(c.predicate=='composer' for c in added_claims('',trace,a)))
        edge={'subject':'Example Film','predicate':'composer','object':'Arthur Example','source_title':'Example Film','document_id':'a','original_span':'Example Film starred Arthur Example.'}
        self.assertEqual(source_contract(edge,'Who composed Example Film?',trace),'SOURCE_RELATION_UNSUPPORTED_BY_LITERAL_CONTRACT')
    def test_widow_and_continuous_spouse_birth_path(self):
        trace={'docs':['Ann Example\nAnn Example was the widow of Ben Example.','Ben Example\nBen Example was born in Westhaven.'],'doc_ids':['a','b']}
        plans,_=recover("Where was Ann Example's husband born?",trace)
        self.assertTrue(any([e['predicate'] for e in p['branches'][0]['edges']]==['spouse','place_of_birth'] for p in plans))

if __name__=='__main__':unittest.main()
