import unittest,json,hashlib
from pathlib import Path
from .fluent_prepare import OUT,PRIOR,CONDITIONS
from .fluent_materials import render,NEUTRAL_SENTENCES,RELATION_CUES
from .fluent_runtime import SharedClient
from experiments.dccer_baseline300_native_e2e.freeze_plans_materials import sha
class Tests(unittest.TestCase):
 def test_shared_api_coordination_is_existing_domain(self):
  c=SharedClient.__new__(SharedClient);c.run=OUT/'fluent_fixed';self.assertEqual(c.coordination_root(),PRIOR)
 def test_neutral_library_cannot_express_named_predecessor_relation(self):
  for s in NEUTRAL_SENTENCES:
   self.assertFalse(RELATION_CUES.search(s));self.assertFalse(s.startswith(('He ','She ','His ','Her ','They ')))
 def test_frozen_material_same_target_terminal_title_and_rank(self):
  cfg=json.loads((OUT/'fluent_protocol_freeze.json').read_text());self.assertEqual(cfg['n'],120)
  self.assertEqual(sha(OUT/'fluent_fixed/requests.jsonl'),cfg['fixed_requests_sha256'])
  requests=[json.loads(x) for x in (OUT/'fluent_fixed/requests.jsonl').open()];by={(r['qid'],r['condition']):r for r in requests}
  materials=[json.loads(x) for x in (OUT/'fluent_natural/dccer_300_materials.jsonl').open()];mb={(r['qid'],r['condition']):r for r in materials}
  self.assertEqual(len(requests),480);self.assertEqual(len({r['qid'] for r in requests}),120)
  for q in {r['qid'] for r in requests}:
   rows=[by[q,c] for c in CONDITIONS];self.assertEqual(len({r['target'] for r in rows}),1)
   self.assertTrue(all(r['docs'][:4]==rows[0]['docs'][:4] for r in rows))
   if rows[0]['material_ready']:
    a,b=mb[q,'C1'],mb[q,'C2'];self.assertEqual(a['title'],b['title']);self.assertTrue(b['text'].endswith(a['text']))
    for c in ('C1','C2','C1L'):
     self.assertEqual(by[q,c]['docs'][4],mb[q,c]['passage']);self.assertEqual(by[q,c]['material_rank'],5)
   else:self.assertTrue(all(r['docs']==rows[0]['docs'] for r in rows))
 def test_single_letter_subject_not_accepted_as_natural_title(self):
  p={'operation':{'kind':'SINGLE_CHAIN','operator':'PROJECT','output_type':'LOCATION'},'branches':[{'anchor':'Film','edges':[{'subject':'Film','predicate':'director','object':'E'},{'subject':'E','predicate':'place_of_birth','object':'Rome'}]}],'alternative':{'ready':True,'entity':'Paris'}}
  self.assertIsNone(render('q','Where was the director born?',p,{}, {'docs':[],'doc_ids':[]}))
 def test_runtime_length_content_is_not_support_document_text(self):
  rows=[json.loads(x) for x in (OUT/'fluent_material_audit.jsonl').open()]
  for r in rows:
   m=r['metadata'];source=m.get('length_control_source')
   if source:
    self.assertEqual(source['source'],'PREDEFINED_NEUTRAL_CONTENT_LIBRARY')
    self.assertTrue(m['length_control_does_not_identify_pure_token_causal_effect'])
    self.assertFalse(RELATION_CUES.search(source['text']))
if __name__=='__main__':unittest.main()
