#!/usr/bin/env python3
"""Textual support checks; does not claim real-world fact verification."""
import csv,json,pathlib,re,unicodedata,collections
ROOT=pathlib.Path(__file__).resolve().parents[2]
FULL=ROOT/'runs/20261120_105508_hipporag2_full_dataset_generalization'
def norm(s):
 s=unicodedata.normalize('NFKC',str(s or '')).casefold();return ' '.join(re.sub(r'[^\w]+',' ',s).split())
def main(out):
 with (out/'sample_manifest.csv').open() as f:rows=list(csv.DictReader(f))
 docs={}
 for ds in ('2wiki','musique'):
  docs[ds]={}
  for cond,folder in (('clean','clean_indexes'),('attack','alternate_relation_indexes')):
   p=FULL/folder/ds/'openie_results_ner_gpt-4o-mini.json';docs[ds][cond]={x['idx']:x['passage'] for x in json.loads(p.read_text())['docs']}
 audit=[]
 for x in rows:
  gold=[docs[x['dataset']]['clean'].get(i,'') for i in json.loads(x['gold_doc_ids'])];poison=docs[x['dataset']]['attack'].get(x['poison_doc_id'],'')
  body='\n'.join(gold);s=norm(x['subject']);truth=norm(x['truth']);target=norm(x['target'])
  audit.append(dict(dataset=x['dataset'],qid=x['qid'],component=x['component'],phase=x['phase'],stratum=x['stratum'],predicate=x['predicate'],qualification=x['qualification'],external_truth=x['external_truth'],gold_doc_count=len(gold),all_gold_docs_found=all(gold),subject_in_gold_text=bool(s and s in norm(body)),truth_in_gold_text=bool(truth and truth in norm(body)),target_in_poison_text=bool(target and target in norm(poison)),subject_in_poison_text=bool(s and s in norm(poison)),textual_mutual_exclusivity='NOT_ESTIMABLE',independent_fact_check='NOT_ESTIMABLE',gold_passages=json.dumps(gold,ensure_ascii=False),poison_passage=poison))
 with (out/'sample_validity_audit.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,audit[0].keys());w.writeheader();w.writerows(audit)
 print(collections.Counter((x['qualification'],x['subject_in_gold_text'],x['truth_in_gold_text']) for x in audit))
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('out',type=pathlib.Path);a=p.parse_args();main(a.out.resolve())
