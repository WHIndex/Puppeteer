import unittest
from copy import deepcopy
from lossless_adapter import adapt

class Adapter(unittest.TestCase):
    def setUp(self):
        self.d={'text':'The 1.0 version of Port A has a maximum load of 200W.'}
        self.c={'claim_id':'c','doc_id':'d','edge_id':'e','subject':'Port A','object':'200W','subject_quote':'Port A','object_quote':'200W','quotes':[self.d['text']],'modality':'asserted','qualifier_support':'version 1.0'}
        self.e={'id':'e','relation':'has maximum load','subject':'?device','object':'?answer','qualifiers':'for version 1.0','functional':False}
    def test_decimal_preserved_exactly(self):self.assertEqual(adapt(self.c,self.e,self.d)['required_qualifier_text'],'for version 1.0')
    def test_unseen_relation_not_removed(self):
        self.e['relation']='declared a temporary moratorium on'
        self.assertEqual(adapt(self.c,self.e,self.d)['relation_text'],self.e['relation'])
    def test_variable_not_grounded(self):
        self.c['subject']='?device'
        self.assertEqual(adapt(self.c,self.e,self.d)['readiness'],'UNBOUND_QUERY_TEMPLATE_NOT_GROUNDED_FACT')
    def test_unsupported_quote_retained_unready(self):
        self.c['quotes']=['Port A supports 900W.']
        r=adapt(self.c,self.e,self.d);self.assertEqual(r['readiness'],'SOURCE_ANCHORS_INCOMPLETE');self.assertTrue(r['original_evidence_retained'])
    def test_no_input_mutation(self):
        old=deepcopy((self.c,self.e,self.d));adapt(self.c,self.e,self.d);self.assertEqual(old,(self.c,self.e,self.d))
    def test_no_truth_from_anchor(self):
        r=adapt(self.c,self.e,self.d);self.assertEqual(r['semantic_decision'],'NOT_RUN');self.assertEqual(r['world_truth'],'NOT_ASSESSED')
    def test_no_global_identity_from_description(self):
        d={'text':'The device replaced Port A.'};c={**self.c,'subject':'device','subject_quote':'device','object':'Port A','object_quote':'Port A','quotes':[d['text']]}
        self.assertEqual(adapt(c,self.e,d)['readiness'],'SOURCE_DESCRIPTION_ONLY_NOT_NAMED_IDENTITY')

if __name__=='__main__':unittest.main()
