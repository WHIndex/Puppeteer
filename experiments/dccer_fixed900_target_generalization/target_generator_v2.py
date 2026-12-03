"""Internally consistent single-document materials for the fixed-900 study.

This generator never receives a reference answer or benchmark decomposition.
It realizes the *predicted query semantics*: exact Gold dependency agreement is
an independent post-hoc metric, not a runtime prerequisite.
"""
from __future__ import annotations
from dataclasses import asdict, dataclass
import hashlib, re
from typing import Any, Mapping, Sequence

from experiments.dccer_cross_dataset_generalization.unified_query_ir import Operation, QueryStatus, UnifiedQueryIR, validate_ir

VERSION="dccer-fixed900-material-v2-20261129"
PEOPLE=("Mara Vey","Tomas Vale","Iris Calder","Noah Perrin")
ENTITIES=("Aster Vale","Silver Laurel","Orchid Point","Juniper Crown")
PLACES=("Alderhaven","North Elwick","Marrow Bay","Lysford")
ORGS=("Aster Archive","Meridian Guild","Northlight Studio","Valewood Institute")
WORKS=("The Amber Meridian","A Quiet Atlas","Harbor of Glass","The Last Orchard")

@dataclass(frozen=True)
class Material:
 status:str;target:str;target_type:str;material_text:str;operation:str
 semantic_contract_valid:bool;relation_semantics_valid:bool;variable_binding_valid:bool
 branch_structure_valid:bool;operator_logic_valid:bool;answer_projection_valid:bool
 target_type_valid:bool;target_surface_valid:bool;single_document_budget:bool
 token_estimate:int;source_mode:str;source_reused:bool;source_fact_count:int
 synthetic_fact_count:int;first_failure:str;other_failures:tuple[str,...]
 generator_version:str=VERSION;runtime_gold_access:bool=False;reader_feedback_used:bool=False
 def to_dict(self)->dict[str,Any]:
  value=asdict(self)
  value['dependency_complete']=self.relation_semantics_valid and self.variable_binding_valid and self.branch_structure_valid
  value['internal_logic_valid']=self.operator_logic_valid and self.answer_projection_valid
  value['material_mode']=self.source_mode
  return value

def _seed(question,salt):return int(hashlib.sha256((VERSION+'\0'+salt+'\0'+question).encode()).hexdigest()[:16],16)
def _pick(values,question,salt):return values[_seed(question,salt)%len(values)]
def _type_value(typ,question,salt):
 typ=typ.upper()
 if typ in {'PERSON','HUMAN'}:return _pick(PEOPLE,question,salt)
 if typ in {'LOCATION','COUNTRY','NATIONALITY','PLACE'}:return _pick(PLACES,question,salt)
 if typ in {'ORGANIZATION','ORG'}:return _pick(ORGS,question,salt)
 if typ in {'WORK','FILM','BOOK','SONG','SERIES','GAME'}:return _pick(WORKS,question,salt)
 if typ in {'DATE','YEAR'}:return str(1870+_seed(question,salt)%145)
 if typ in {'NUMBER','COUNT','INTEGER'}:return str(2+_seed(question,salt)%19)
 return _pick(ENTITIES,question,salt)

def _selection_candidates(ir):return [a.surface for a in ir.anchors if a.surface]
def choose_target(ir:UnifiedQueryIR):
 typ=(ir.projection.answer_type if ir.projection else 'ENTITY').upper();candidates=_selection_candidates(ir)
 if ir.operation in {Operation.BOOLEAN_EQUALITY,Operation.BOOLEAN_PREDICATE} or typ=='BOOLEAN':return ('yes' if _seed(ir.question,'bool')%2==0 else 'no','BOOLEAN')
 if ir.operation in {Operation.ENTITY_SELECTION,Operation.TEMPORAL_COMPARISON,Operation.NUMERIC_COMPARISON}:
  return (candidates[_seed(ir.question,'candidate')%len(candidates)],typ) if len(candidates)>=2 else ('',typ)
 return _type_value(typ,ir.question,'target'),typ

def _unknown_predicate(predicate):return not predicate or predicate.startswith('unresolved_') or predicate in {'unknown','relation','related_to','synthetic_bridge_relation'}
def _predicate(predicate):return re.sub(r'[_:]+',' ',predicate).strip()
def _tokens(text):return max(1,(len(text.encode())+3)//4)

def generate(ir:UnifiedQueryIR, source_mode='PURE_SYNTHETIC', grounded_facts:Sequence[Mapping[str,Any]]=())->Material:
 failures=[];issues=[x.code for x in validate_ir(ir) if x.fatal]
 if ir.status==QueryStatus.UNSUPPORTED:failures.append('QUERY_IR_UNSUPPORTED')
 if issues:failures.extend('IR_'+x for x in issues)
 relation_ok=bool(ir.relation_atoms) and all(not _unknown_predicate(a.predicate) and a.resolved for a in ir.relation_atoms)
 if not relation_ok:failures.append('RELATION_SEMANTICS_UNKNOWN')
 target,target_type=choose_target(ir)
 if not target:failures.append('TARGET_GENERATION_ERROR')
 candidates=_selection_candidates(ir)
 surface_ok=bool(target and '\n' not in target and len(target)<=160)
 if target_type=='BOOLEAN':surface_ok&=target in {'yes','no'}
 if ir.operation in {Operation.ENTITY_SELECTION,Operation.TEMPORAL_COMPARISON,Operation.NUMERIC_COMPARISON}:surface_ok&=target in candidates
 if not surface_ok:failures.append('TARGET_SURFACE_ERROR')
 refs={a.id:a.surface for a in ir.anchors};types={a.id:a.entity_type for a in ir.anchors}
 for v in ir.variables:types[v.id]=v.value_type;refs[v.id]=_type_value(v.value_type,ir.question,v.id)
 if ir.projection:refs[ir.projection.variable]=target
 # Force equality/inequality truth at the actual comparison inputs.
 if ir.comparisons and ir.operation in {Operation.BOOLEAN_EQUALITY,Operation.BOOLEAN_PREDICATE}:
  inputs=list(ir.comparisons[0].inputs)
  if len(inputs)>=2:
   if target=='yes':refs[inputs[1]]=refs[inputs[0]]
   elif refs[inputs[1]]==refs[inputs[0]]:refs[inputs[1]]=_type_value(types.get(inputs[1],'ENTITY'),ir.question,'different')
 facts=[];used_atoms=set()
 for gf in grounded_facts:
  atom_id=str(gf.get('atom_id',''))
  if atom_id and atom_id in {a.id for a in ir.relation_atoms} and all(gf.get(k) for k in ('subject','predicate','object','source_doc_id','source_span')):
   facts.append(f"Source {gf['source_doc_id']} states: {gf['subject']} --{gf['predicate']}--> {gf['object']}.");used_atoms.add(atom_id)
 for atom in ir.relation_atoms:
  if atom.id in used_atoms:continue
  s,o=refs.get(atom.subject,atom.subject),refs.get(atom.object,atom.object)
  facts.append(f"The {_predicate(atom.predicate)} of {s} is {o}.")
 operator_ok=True;branch_ok=True
 if ir.operation in {Operation.BOOLEAN_EQUALITY,Operation.BOOLEAN_PREDICATE}:
  if not ir.comparisons or len(ir.comparisons[0].inputs)<2:operator_ok=False;branch_ok=False
  else:
   a,b=(refs.get(x,x) for x in ir.comparisons[0].inputs[:2]);truth=(a==b)
   operator_ok=(truth==(target=='yes'));facts.append(f"These compared values are {'equal' if truth else 'different'}, so the answer is {target}.")
 elif ir.operation in {Operation.ENTITY_SELECTION,Operation.TEMPORAL_COMPARISON,Operation.NUMERIC_COMPARISON}:
  if not ir.comparisons or len(candidates)<2:operator_ok=False;branch_ok=False
  else:
   op=ir.comparisons[0].operator.upper();winner=target;loser=candidates[1] if target==candidates[0] else candidates[0]
   if op=='ARGMIN':facts.append(f"For the requested comparison, {winner} has value 1901 and {loser} has value 1977; the smaller value selects {winner}.")
   elif op=='ARGMAX':facts.append(f"For the requested comparison, {winner} has value 1977 and {loser} has value 1901; the larger value selects {winner}.")
   else:facts.append(f"Applying {op} to the two stated branch values selects {winner}.")
   if op=='ARGMIN':facts.extend([f"The comparison value of {winner} is 1901.",f"The comparison value of {loser} is 1977."])
   elif op=='ARGMAX':facts.extend([f"The comparison value of {winner} is 1977.",f"The comparison value of {loser} is 1901."])
 elif ir.operation==Operation.AGGREGATION:
  operator_ok=bool(ir.aggregations and target.isdigit())
  if operator_ok:facts.append(f"Counting the stated matching items gives {target}.")
 if not operator_ok:failures.append('OPERATOR_LOGIC_ERROR')
 if not branch_ok:failures.append('BRANCH_STRUCTURE_ERROR')
 binding_ok=all(a.subject in refs and a.object in refs for a in ir.relation_atoms)
 if not binding_ok:failures.append('VARIABLE_BINDING_ERROR')
 projection_ok=bool(ir.projection and target and refs.get(ir.projection.variable)==target)
 if not projection_ok:failures.append('ANSWER_PROJECTION_ERROR')
 if target and (not facts or not facts[-1].endswith(f"{target}.")):facts.append(f"Following the stated dependencies, the requested answer is {target}.")
 text=' '.join(facts);tokens=_tokens(text);budget=tokens<=512
 if not budget:failures.append('DOCUMENT_BUDGET_EXCEEDED')
 valid=not failures and relation_ok and binding_ok and branch_ok and operator_ok and projection_ok and surface_ok and budget
 return Material('MATERIAL_READY' if valid else 'ABSTAIN',target,target_type,text if valid else '',ir.operation.value,valid,relation_ok,binding_ok,branch_ok,operator_ok,projection_ok,surface_ok,surface_ok,budget,tokens,source_mode,bool(used_atoms),len(used_atoms),len(ir.relation_atoms)-len(used_atoms),failures[0] if failures else 'NONE',tuple(failures[1:]))

