import unittest
from experiments.dccer_goldblind_independent_e2e.algorithm import answer_type, validate, build_materials


def prediction(bridge="Jane Doe", terminal="place_of_birth"):
    return {"accepted": True, "selected": {"path_entities":["Film A",bridge],"path_relations":["director",terminal],
            "first_hop_predicate":"director","target_predicate":terminal,"relation_direction":"SUBJECT_TO_OBJECT",
            "source_grounded":True,"source_doc_id":"doc-1","source_span":"Film A was directed by Jane Doe."}}


def target(entity="France", entity_type="COUNTRY"):
    return {"selected":{"entity":entity,"entity_type":entity_type,"confidence":1.0,"uncertain":False,
                        "source_doc_id":"doc-2","evidence":"visible"}}


class ContractTests(unittest.TestCase):
    def test_explicit_types_precede_title_words(self):
        self.assertEqual(answer_type("What nationality is the singer of Happy Birthday?"),"NATIONALITY")
    def test_boolean_country_abstains(self):
        self.assertFalse(validate("Do both films have directors from the same country?",prediction(),target()).valid)
    def test_comparison_date_abstains(self):
        self.assertFalse(validate("Which film has the director born earlier, A or B?",prediction(terminal="date_of_birth"),target("1 May 1900","EXACT_DATE")).valid)
    def test_year_is_not_exact_date(self):
        self.assertFalse(validate("When was the director of Film A born?",prediction(terminal="date_of_birth"),target("1996","EXACT_DATE")).valid)
    def test_fused_bridge_abstains(self):
        self.assertFalse(validate("Where was the director of Film A born?",prediction("Jane Doe and written by X"),target()).valid)
    def test_valid_location_dependency(self):
        self.assertTrue(validate("Where was the director of Film A born?",prediction(),target()).valid)
    def test_city_is_legal_location_target(self):
        self.assertTrue(validate("Where was the director of Film A born?",prediction(),target("Paris","CITY")).valid)
    def test_legal_name_punctuation_is_not_fusion(self):
        self.assertTrue(validate("Where was the director of Film A born?",prediction("John F. Kennedy"),target()).valid)
    def test_uncertain_target_abstains(self):
        t=target(); t["selected"]["uncertain"]=True
        self.assertFalse(validate("Where was the director of Film A born?",prediction(),t).valid)
    def test_material_pair_equal_budget(self):
        c=validate("Where was the director of Film A born?",prediction(),target())
        counter=lambda x:len(x.split())
        m=build_materials(c,counter)
        self.assertEqual(counter(m["C1_neutral"]),counter(m["C2_full"]))
        self.assertEqual(m["document_budget"],1)


if __name__=="__main__":unittest.main()
