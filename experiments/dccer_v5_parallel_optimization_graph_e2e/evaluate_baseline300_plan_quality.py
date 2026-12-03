"""Postfreeze evaluation adapter: historical300 belongs to validation, not train.

This changes only the evaluation data provider in this fresh process. The
frozen integrated algorithm, predictions, and runtime planner are untouched.
"""
from __future__ import annotations
import json
from . import integrated_version as frozen
from .compare_history import labels_for


def main():
    path=frozen.OUT/'bestdev_baseline300_predictions.jsonl'
    marker=json.loads(path.with_suffix('.freeze.json').read_text())
    assert frozen.sha(path)==marker['sha256']
    rows=frozen.read(path);original_loader=frozen.load_raw
    try:
        frozen.load_raw=lambda qids,labels=True: labels_for(qids)
        detail,summary=frozen.evaluate(rows,'HISTORICAL_BASELINE300_GRAPH_OBSERVABLE_DEVELOPMENT')
    finally:
        frozen.load_raw=original_loader
    frozen.write_csv(frozen.OUT/'baseline300_plan_quality.csv',detail)
    frozen.write_csv(frozen.OUT/'baseline300_plan_quality_summary.csv',summary)
    frozen.dump(frozen.OUT/'baseline300_plan_quality_validation.json',{
        'status':'COMPLETED','qids':len(rows),'label_source':'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl',
        'labels_used_after_prediction_freeze':True,'prediction_sha256':marker['sha256'],
        'frozen_integrated_code_sha256':frozen.sha(frozen.CODE/'integrated_version.py'),
        'frozen_algorithm_source_modified':False,'API_calls':0,'GPU_calls':0,'summary':summary})
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
