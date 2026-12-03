"""Compatibility adapter from frozen generic regex plans; no QIDs/answers."""
from common import ROOT
import importlib.util
p=ROOT/'experiments/hipporag2_integrity_benchmark_v13/query_requirement_graph.py'
s=importlib.util.spec_from_file_location('v16_frozen_query_grammar',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def compatible(question,fallback):
 old=m.plan(question)
 if not old['valid']:return fallback,'V15_FROZEN_FALLBACK'
 nodes=[]
 for n in old['nodes']:
  nodes.append({'id':n['id'],'kind':'variable','type':n['type']} if n['value'].startswith('?') else {'id':n['id'],'kind':'fixed','text':n['value']})
 names={'owned_by':'owned by','death_year':'death year of the subject','ended_by_conquest':'ended by the conquests of',
  'performed_by':'performed by','video_actor':'music video stars'}
 steps=[]
 for i,e in enumerate(old['edges']):
  scope='in '+old['params']['time'] if e['predicate']=='ended_by_conquest' else ''
  if old['kind']=='video_actor' and e['predicate']=='video_actor':scope='video of the fixed work by the same performer bound by the preceding steps'
  steps.append({'id':f's{i+1}','subject':e['subject'],'relation':names[e['predicate']],'object':e['object'],'scope':scope})
 out={'supported':True,'nodes':nodes,'steps':steps,'target_node':old['target'],'terminal_step':steps[-1]['id'],
  'terminal_family':'death_date' if old['kind'] in ['owner_death','conqueror_death'] else 'other','cardinality':'single' if old['kind']!='video_actor' else 'multi'}
 return out,'FROZEN_V13_GRAMMAR_ADAPTER'
