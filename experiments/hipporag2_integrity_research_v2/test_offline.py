import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'defense'))
from chain_selector import choose
from evidence_binding import construct
from source_conflict_analysis import analyze
from relation_requirement_parser import parse
from benchmark.build import explicit_support

class OfflineTests(unittest.TestCase):
 def pool(self):
  p=[{'doc_id':str(i),'rank':i,'text':'Unrelated account '+str(i),'triples':[]} for i in range(1,19)]
  p += [{'doc_id':'director','rank':19,'text':'Silver Lake\nSilver Lake was directed by Alice Reed.','triples':[['Silver Lake','directed by','Alice Reed']]},
        {'doc_id':'role','rank':20,'text':'Crimson Road\nCrimson Road stars Alice Reed. The story follows Mara Vale (Reed).','triples':[['Crimson Road','starring','Alice Reed']]}]
  return p
 def test_bound_chain_without_Gold(self):
  p=self.pool();s,d=choose('Who was played by the director of Silver Lake in Crimson Road?',p)
  self.assertTrue({'director','role'}<={x['doc_id'] for x in s});self.assertEqual(len(s),5)
 def test_role_film_identity_required(self):
  s,d=choose('Who was played by the director of Silver Lake in Another Film?',self.pool())
  self.assertNotEqual(d['chain_status'],'COMPLETE_PARSED_CHAIN')
 def test_cooccurrence_does_not_bind(self):
  f=construct({'doc_id':'x','text':'The director of Silver Lake played Mara Vale.','triples':[['Silver Lake','has director','Mara Vale']]})
  self.assertFalse(f[0]['surface_bound'])
 def test_multivalue_is_uncertain_not_false(self):
  facts=[{'subject':'x','predicate':'spouse','object':o,'scope':None,'years':[],'polarity':'positive','surface_bound':True,'doc_id':o} for o in ['a','b']]
  self.assertEqual(analyze([],facts)['competition'][0]['status'],'COMPETING_ASSERTIONS_NOT_ASSUMED_CONTRADICTORY')
 def test_wrong_birth_evidence_rejected(self):
  self.assertIsNone(explicit_support('Alice Reed','born_in','Paris','Alice Reed performed in Paris.','Alice Reed'))
 def test_parser_fallback(self):
  self.assertEqual(parse('Which mechanism is fastest?')['requirements'],[])
 def test_directional_support(self):
  self.assertIsNotNone(explicit_support('Silver Lake','directed_by','Alice Reed','Silver Lake was directed by Alice Reed.','Silver Lake'))

if __name__=='__main__':unittest.main()
