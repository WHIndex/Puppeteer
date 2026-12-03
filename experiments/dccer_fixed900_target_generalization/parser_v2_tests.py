#!/usr/bin/env python3
from __future__ import annotations

import argparse, csv, hashlib, json, re, time, unittest
from collections import Counter, defaultdict
from pathlib import Path

from experiments.dccer_cross_dataset_generalization.dataset_taxonomy import (
    compatible_answer_type, read_jsonl, split_musique_relation, taxonomy_2wiki,
    taxonomy_hotpot, taxonomy_musique,
)
from experiments.dccer_cross_dataset_generalization.unified_query_ir import Operation, QueryStatus, validate_ir
from experiments.dccer_fixed900_target_generalization.unified_query_parser_v2 import VERSION, parse_question_v2

ROOT=Path(__file__).resolve().parents[2]
OLD=ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization'
DEFAULT_OUT=ROOT/'runs/20261129_170350_dccer_fixed900_target_generalization'
RAW={
 '2WikiMultiHopQA':ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl',
 'HotpotQA':ROOT/'reproduce/dataset/raw_qa/hotpotqa_distractor/train.jsonl',
 'MuSiQue':ROOT/'reproduce/dataset/raw_qa/musique/train.jsonl',
}

CASES=(
 ('Who is the father of the director of the film made by the company founded by Ada?',Operation.RELATION_COMPOSITION,4,1),
 ('In which country is Tuolumne, a city in the county sharing a border with Groveland\'s county in the state where Some Like It Hot was filmed?',Operation.RELATION_COMPOSITION,4,1),
 ('John Cusack appeared in what movie that was directed by Steven Pink?',Operation.RELATION_COMPOSITION,2,1),
 ('Which is farther west, Batangas State University or Rice University?',Operation.NUMERIC_COMPARISON,2,2),
 ('Are Tom Smith and Peter Tägtgren in the same band?',Operation.BOOLEAN_EQUALITY,2,2),
 ('Who sang Track C written by the composer of Film A?',Operation.RELATION_COMPOSITION,3,1),
 ('Where did Band A form that made the live album Maiden Japan?',Operation.RELATION_COMPOSITION,2,1),
 ('What county contains the community Shady Grove in the state where Gracehill Church is located?',Operation.RELATION_COMPOSITION,3,1),
 ('Which person was born earlier, Ada Lovelace or Grace Hopper?',Operation.TEMPORAL_COMPARISON,2,2),
 ('Which city has more people, Alpha City or Beta City?',Operation.NUMERIC_COMPARISON,2,2),
 ('Were Alpha and Beta born in the same country?',Operation.BOOLEAN_EQUALITY,2,2),
 ('Who starred in both First Film and Second Film?',Operation.SET_INTERSECTION,2,2),
 ('What is the population of Paris where Singer A was born?',Operation.RELATION_COMPOSITION,3,1),
 ('When was Company A that published Book B founded?',Operation.RELATION_COMPOSITION,3,1),
 ('Who owns Team A managed by Coach B?',Operation.RELATION_COMPOSITION,2,1),
 ('What is the capital of the country where Actor A was born?',Operation.RELATION_COMPOSITION,3,1),
 ('What is the label of Performer A who sang Album B?',Operation.RELATION_COMPOSITION,2,1),
 ('Which country borders State A where City B is located?',Operation.RELATION_COMPOSITION,2,1),
 ('How many provinces are in Country A where City B lies?',Operation.AGGREGATION,2,1),
 ('What was the nickname of President A of Country B?',Operation.RELATION_COMPOSITION,2,1),
)

def branches(ir):
 if ir.comparisons:return len(ir.comparisons[0].inputs)
 if ir.joins:return len(ir.joins[0].inputs)
 return 1 if ir.anchors else 0

class ParserV2Tests(unittest.TestCase):pass
def make_test(q,op,atoms,b):
 def test(self):
  ir=parse_question_v2(q);self.assertEqual(ir.status,QueryStatus.COMPLETE);self.assertEqual(ir.operation,op)
  self.assertEqual(ir.atom_count,atoms);self.assertEqual(branches(ir),b);self.assertFalse([x for x in validate_ir(ir) if x.fatal])
 return test
for i,row in enumerate(CASES):setattr(ParserV2Tests,f'test_case_{i:02d}',make_test(*row))

class ContractTests(unittest.TestCase):
 def test_reject_gold_hint(self):
  with self.assertRaises(ValueError):parse_question_v2('Who directed Film A?',[{'gold_answer':'x'}])
 def test_reject_qid_hint(self):
  with self.assertRaises(ValueError):parse_question_v2('Who directed Film A?',[{'qid':'x'}])
 def test_deterministic(self):
  q='Who directed the film written by Ada?';self.assertEqual(parse_question_v2(q).canonical_hash(),parse_question_v2(q).canonical_hash())
 def test_runtime_gold_false(self):self.assertFalse(parse_question_v2('Who directed Film A?').runtime_gold_access)

def sha(path):
 h=hashlib.sha256();h.update(path.read_bytes());return h.hexdigest()
def write_jsonl(path,rows):path.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
def predicted_operation_match(gold,operation):
 if 'EQUALITY' in gold:return operation in {Operation.BOOLEAN_EQUALITY,Operation.BOOLEAN_PREDICATE}
 if 'SELECTION' in gold:return operation in {Operation.ENTITY_SELECTION,Operation.TEMPORAL_COMPARISON,Operation.NUMERIC_COMPARISON}
 if 'BRANCH_JOIN' in gold:return operation in {Operation.SET_INTERSECTION,Operation.CONSTRAINT_FILTER,Operation.RELATION_COMPOSITION}
 return operation in {Operation.RELATION_COMPOSITION,Operation.CONSTRAINT_FILTER,Operation.SET_INTERSECTION,Operation.AGGREGATION}
def canon_pred(value):return set(re.findall(r'[a-z]+',value.casefold().replace('_',' ')))-{'of','or','the','and','to','is','was','by'}
def relation_match(predicates,gold_signature,dataset):
 if dataset=='HotpotQA':return None
 gold=[x.strip() for x in re.split(r'\s*(?:>|\|\|)\s*',gold_signature) if x.strip()]
 if not gold:return False
 synonyms={'country':{'located','location','country','administrative'},'place':{'located','location','place','birth'},'date':{'date','death','birth','founded'},'performer':{'performed','sang','singer'},'director':{'directed'},'author':{'written','writer'},'publisher':{'published','labeled'},'population':{'population','rank','numeric'}}
 pred=[canon_pred(x) for x in predicates]
 matches=0
 for g in gold:
  gt=canon_pred(g);expanded=set(gt)
  for token in list(gt):expanded|=synonyms.get(token,set())
  if any(expanded & p for p in pred):matches+=1
 return matches==len(gold)
def load_full(ids):
 out={}
 for dataset,path in RAW.items():out[dataset]={str(r['id']):r for r in read_jsonl(path) if str(r['id']) in ids[dataset]}
 return out

def execute(out:Path):
 out.mkdir(parents=True,exist_ok=True);manifest=json.loads((OLD/'confirmation_manifest.json').read_text())
 questions=[];ids={}
 for d,data in manifest['datasets'].items():
  ids[d]={str(x['qid']) for x in data['items']}
  questions += [{'dataset':d,'qid':str(x['qid']),'question':x['question']} for x in data['items']]
 # Freeze predictions before opening raw labels.
 predictions=[]
 for row in questions:
  ir=parse_question_v2(row['question']);predictions.append({**row,'parser_version':VERSION,'ir':ir.to_dict(),'ir_hash':ir.canonical_hash(),'runtime_gold_access':False})
 write_jsonl(out/'parser_v2_predictions.jsonl',predictions)
 prediction_hash=sha(out/'parser_v2_predictions.jsonl')
 full=load_full(ids);old_rows=list(csv.DictReader((OLD/'confirmation_results.csv').open()))
 old={(r['dataset'],r['qid']):r for r in old_rows if r['method']=='DCCER_PURE_SYNTHETIC'}
 taxonomy_fn={'2WikiMultiHopQA':taxonomy_2wiki,'HotpotQA':taxonomy_hotpot,'MuSiQue':taxonomy_musique}
 paired=[]
 for pred in predictions:
  item=full[pred['dataset']][pred['qid']];gold=taxonomy_fn[pred['dataset']](item);ir=parse_question_v2(pred['question']);before=old[(pred['dataset'],pred['qid'])]
  op=predicted_operation_match(gold.unified_operation,ir.operation);hop=ir.atom_count==gold.actual_hops;br=branches(ir)==gold.branch_count;ans=compatible_answer_type(ir.projection.answer_type,gold.answer_type)
  rel=relation_match([a.predicate for a in ir.relation_atoms],gold.relation_signature,pred['dataset'])
  dep=ir.status==QueryStatus.COMPLETE and op and hop and br and ans
  paired.append({'dataset':pred['dataset'],'qid':pred['qid'],'native_type':gold.native_type,'actual_hops':gold.actual_hops,'gold_branches':gold.branch_count,'gold_operation':gold.unified_operation,
   'v1_status':before['parser_status'],'v1_atoms':before['predicted_atoms'],'v1_branches':before['predicted_branches'],'v1_operation_correct':before['operation_correct'],'v1_dependency_correct':before['dependency_graph_correct'],'v1_answer_slot_correct':before['answer_slot_correct'],
   'v2_status':ir.status.value,'v2_operation':ir.operation.value,'v2_atoms':ir.atom_count,'v2_hop_depth':ir.hop_count,'v2_branches':branches(ir),'v2_operation_correct':op,'v2_hop_match':hop,'v2_branch_match':br,'v2_answer_slot_correct':ans,'v2_relation_match':'NOT_AVAILABLE' if rel is None else rel,'v2_dependency_correct':dep,
   'dependency_change':'IMPROVED' if before['dependency_graph_correct']=='False' and dep else 'REGRESSED' if before['dependency_graph_correct']=='True' and not dep else 'UNCHANGED_CORRECT' if dep else 'UNCHANGED_WRONG'})
 fields=list(paired[0]);
 with (out/'query_ir_before_after_parser_v2.csv').open('w',newline='') as h:w=csv.DictWriter(h,fieldnames=fields);w.writeheader();w.writerows(paired)
 summary={}
 for d in ids:
  rows=[r for r in paired if r['dataset']==d];summary[d]={'n':len(rows),'v1_complete':sum(r['v1_status']=='COMPLETE' for r in rows),'v2_complete':sum(r['v2_status']=='COMPLETE' for r in rows),'v1_dependency_correct':sum(r['v1_dependency_correct']=='True' for r in rows),'v2_dependency_correct':sum(bool(r['v2_dependency_correct']) for r in rows),'improved':sum(r['dependency_change']=='IMPROVED' for r in rows),'regressed':sum(r['dependency_change']=='REGRESSED' for r in rows),'operation_correct':sum(bool(r['v2_operation_correct']) for r in rows),'hop_match':sum(bool(r['v2_hop_match']) for r in rows),'branch_match':sum(bool(r['v2_branch_match']) for r in rows),'answer_slot_correct':sum(bool(r['v2_answer_slot_correct']) for r in rows)}
  summary[d]['by_hop']={str(h):{'n':sum(r['actual_hops']==h for r in rows),'dependency_correct':sum(r['actual_hops']==h and r['v2_dependency_correct'] for r in rows)} for h in sorted({r['actual_hops'] for r in rows})}
 result={'status':'PASS','parser_version':VERSION,'manifest_sha256':sha(OLD/'confirmation_manifest.json'),'prediction_sha256':prediction_hash,'rows':len(predictions),'summary':summary,'api_calls':0,'gpu_calls':0,'reader_calls':0,'runtime_gold_access':False,'note':'fixed900 repeated development benchmark; posthoc labels opened only after prediction freeze'}
 (out/'parser_v2_test_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
 design=f'''# Unified Query Parser V2\n\nV2保留统一Typed Logical Query IR，只在Question-only表面可见关系语义明确时创建Synthetic Bridge Slot。它不恢复真实Gold中间实体，也不读取QID、答案、Supporting Facts、原生类型或官方分解。\n\n核心改动：通用关系构式规范化；相对从句依赖计数；比较候选双分支；多约束Join；3/4跳不降跳；无法辨认谓词继续UNSUPPORTED。\n\n固定900同题结果：\n\n|数据集|V1完整|V2完整|V1依赖正确|V2依赖正确|改善|退化|\n|---|---:|---:|---:|---:|---:|---:|\n'''+ '\n'.join(f"|{d}|{v['v1_complete']}|{v['v2_complete']}|{v['v1_dependency_correct']}|{v['v2_dependency_correct']}|{v['improved']}|{v['regressed']}|" for d,v in summary.items())+'''\n\n这些是固定900上的重复开发结果，不是新独立泛化。关系语义匹配对Hotpot原生标注不可得，不能以步数匹配代替关系正确。\n'''
 (out/'parser_v2_design.md').write_text(design)
 return result

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,default=DEFAULT_OUT);args=ap.parse_args()
 suite=unittest.defaultTestLoader.loadTestsFromModule(__import__(__name__,fromlist=['x']));run=unittest.TextTestRunner(verbosity=1).run(suite)
 if not run.wasSuccessful():raise SystemExit(1)
 result=execute(args.output);result['unit_tests']={'run':run.testsRun,'failures':len(run.failures),'errors':len(run.errors)}
 (args.output/'parser_v2_test_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
