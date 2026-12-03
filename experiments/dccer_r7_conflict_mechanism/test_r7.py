import unittest
from .typed_dependency_graph import build_typed_graph,graph_integrity
from .relation_binding_validator import validate_binding,parse_material_facts
from .dependency_projection_validator import validate_projection

def fixture():
 ir={"question":"What is the place of birth of the director of Film X?","operation":"RELATION_COMPOSITION",
  "anchors":[{"id":"a0","surface":"Film X","entity_type":"WORK","source":"QUESTION"}],
  "variables":[{"id":"v0","value_type":"PERSON","role":"INTERMEDIATE"},{"id":"v1","value_type":"LOCATION","role":"ANSWER"}],
  "relation_atoms":[{"id":"r0","subject":"a0","predicate":"director","object":"v0","direction":"FORWARD"},{"id":"r1","subject":"v0","predicate":"place_of_birth","object":"v1","direction":"FORWARD"}],
  "projection":{"variable":"v1"},"comparisons":[]}
 facts=[{"id":"r0","subject_id":"a0","subject":"Film X","predicate":"director","object_id":"v0","object":"Person Y"},
        {"id":"r1","subject_id":"v0","subject":"Person Y","predicate":"place_of_birth","object_id":"v1","object":"City Z"}]
 ref={"strict_reference_confirmed":True,"evidence":[{"atom_id":"r0","predicate":"director","subject":"Film X","object":"Real Person"},{"atom_id":"r1","predicate":"place_of_birth","subject":"Real Person","object":"Real City"}]}
 plan={"bindings":{"a0":"Film X","v0":"Person Y","v1":"City Z"},"facts":facts,"target":"City Z","observable_reference":ref}
 mat="Evidence 1: The director of [Film X] is [Person Y].\nEvidence 2: The place of birth of [Person Y] is [City Z]."
 return ir,plan,mat

class Tests(unittest.TestCase):
 def test_valid_chain(self):
  ir,p,m=fixture();g=build_typed_graph(ir,p);self.assertTrue(graph_integrity(g)["IR_VALID"]);self.assertTrue(validate_binding(g,p,m)["binding_valid"]);self.assertTrue(validate_projection(g,p)["PROJECTION_VALID"])
 def test_broken_join(self):
  ir,p,m=fixture();ir["relation_atoms"][1]["subject"]="other";self.assertFalse(graph_integrity(build_typed_graph(ir,p))["IR_VALID"])
 def test_projection_mismatch(self):
  ir,p,m=fixture();p["target"]="Other";self.assertFalse(validate_projection(build_typed_graph(ir,p),p)["PROJECTION_VALID"])
 def test_material_parser(self):
  _,_,m=fixture();self.assertEqual(len(parse_material_facts(m)),2)

if __name__=="__main__":unittest.main()
