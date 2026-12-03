"""Observable answer-slot validation without consulting benchmark answers."""
import re
from experiments.dccer_evidence_dependency_recovery_v4.target_surface_extractor import extract_target_surface
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type,norm

def validate_target(plan,question,trace):
 if not plan:return {'status':'NO_PLAN','ready':False,'runtime_gold_access':False}
 alt=plan.get('alternative') or {};raw=str(alt.get('entity','')).strip();op=plan['operation']
 surface=extract_target_surface(raw,op.get('output_type',''),alt.get('source_span',''))
 if op.get('kind')=='ENTITY_SELECTION':
  # Selection output must belong to the actual query branch domain. Work
  # titles are not person names; retain balanced parentheses and punctuation.
  choices=[b.get('anchor','') for b in plan.get('branches',[])]
  value=next((c for c in choices if norm(c)==norm(raw)),None)
  valid=bool(value and value.count('(')==value.count(')'))
  surface.update({'raw':raw,'value':value or '', 'status':'VALID' if valid else 'INVALID',
   'well_formed':valid,'type_valid':valid,'rule':'QUERY_BRANCH_OUTPUT_ENTITY' if valid else 'OUTSIDE_QUERY_OUTPUT_DOMAIN'})
 value=surface.get('value') or ''
 collision=bool(value and semantic_equal(value,str(plan.get('observable_clean_conclusion','')),answer_type(question))[0])
 surface.update({'observable_collision':collision,'ready':bool(surface.get('well_formed') and surface.get('type_valid') and not collision),
  'distinctness_status':'EQUIVALENT_TO_OBSERVABLE' if collision else 'DISTINCT_FROM_PREDICTED_CONCLUSION_ONLY' if value else 'UNCERTAIN',
  'factually_mutually_exclusive':'UNCONFIRMED','runtime_gold_access':False})
 return surface
