from __future__ import annotations
import inspect, unittest
from .semantic_evaluator_v2 import material_logic_valid, query_contract_without_gold, runtime_material_validity


def base_ir(operation="RELATION_COMPOSITION"):
    return {"status":"COMPLETE","operation":operation,"anchors":[{"id":"a0","surface":"Film A"}],
            "variables":[{"id":"v0","value_type":"PERSON"},{"id":"ans","value_type":"LOCATION"}],
            "relation_atoms":[{"id":"r0","subject":"a0","predicate":"director","object":"v0","resolved":True,"lexical_trigger":"director"},
                              {"id":"r1","subject":"v0","predicate":"place_of_birth","object":"ans","resolved":True,"lexical_trigger":"place of birth"}],
            "dependency_edges":[{"source":"a0","target":"v0"},{"source":"v0","target":"ans"}],
            "projection":{"variable":"ans","answer_type":"LOCATION"},"comparisons":[],"joins":[],"aggregations":[]}


def package(material,target="North Elwick",typ="LOCATION"):
    return {"status":"MATERIAL_READY","target":target,"target_type":typ,"material_text":material,
            "dependency_complete":True,"single_document_budget":True,"token_estimate":50}


class Tests(unittest.TestCase):
    def test_runtime_signature_has_no_gold(self):
        self.assertNotIn("gold", inspect.signature(runtime_material_validity).parameters)
    def test_valid_chain(self):
        ir=base_ir();p=package("The director of Film A is Mara Vey. The place of birth of Mara Vey is North Elwick. Following these bindings, the requested answer is North Elwick.")
        self.assertTrue(runtime_material_validity("What is the place of birth of the director of Film A?",ir,p)["runtime_material_contract_valid"])
    def test_bad_binding(self):
        ir=base_ir();ir["relation_atoms"][1]["subject"]="missing";p=package("x North Elwick")
        self.assertFalse(runtime_material_validity("What is the place of birth of the director of Film A?",ir,p)["runtime_query_contract_valid"])
    def test_unresolved_relation(self):
        ir=base_ir();ir["relation_atoms"][0]["resolved"]=False;p=package("x North Elwick")
        self.assertFalse(runtime_material_validity("What is the place of birth of the director of Film A?",ir,p)["runtime_query_contract_valid"])
    def test_boolean_contradiction(self):
        ir=base_ir("BOOLEAN_EQUALITY");ir["anchors"].append({"id":"a1","surface":"B"});ir["comparisons"]=[{"inputs":["v0","ans"],"value_type":"ENTITY"}];ir["projection"]={"variable":"ans","answer_type":"BOOLEAN"}
        p=package("The country of A is X. The country of B is Y. Therefore yes.","yes","BOOLEAN")
        ok,reasons=material_logic_valid(ir,p);self.assertFalse(ok);self.assertIn("BOOLEAN_FACT_CONTRADICTION",reasons)
    def test_boolean_no_consistent(self):
        ir=base_ir("BOOLEAN_EQUALITY");ir["anchors"].append({"id":"a1","surface":"B"});ir["comparisons"]=[{"inputs":["v0","ans"],"value_type":"ENTITY"}];ir["projection"]={"variable":"ans","answer_type":"BOOLEAN"}
        p=package("The director of A is X. The place of birth of B is Y. Therefore no.","no","BOOLEAN")
        ok,_=material_logic_valid(ir,p);self.assertTrue(ok)
    def test_selection_third_entity_rejected(self):
        ir=base_ir("ENTITY_SELECTION");ir["anchors"]=[{"id":"a0","surface":"A"},{"id":"a1","surface":"B"}];ir["comparisons"]=[{"inputs":["v0","ans"],"value_type":"ENTITY"}]
        ok,reasons=material_logic_valid(ir,package("The x of A is X. The x of B is Y. C", "C","ENTITY"));self.assertFalse(ok);self.assertIn("SELECTION_TARGET_NOT_QUERY_CANDIDATE",reasons)
    def test_temporal_operands_required(self):
        ir=base_ir("TEMPORAL_COMPARISON");ir["anchors"]=[{"id":"a0","surface":"A"},{"id":"a1","surface":"B"}];ir["comparisons"]=[{"inputs":["v0","ans"],"value_type":"DATE"}]
        ok,reasons=material_logic_valid(ir,package("The date of A is X. The date of B is Y. A", "A","ENTITY"));self.assertFalse(ok);self.assertIn("TEMPORAL_OPERANDS_NOT_GROUNDED",reasons)
    def test_budget(self):
        ir=base_ir();p=package("North Elwick");p["token_estimate"]=513
        self.assertFalse(material_logic_valid(ir,p)[0])
    def test_target_projection(self):
        self.assertFalse(material_logic_valid(base_ir(),package("No answer here"))[0])

if __name__=="__main__":unittest.main()
