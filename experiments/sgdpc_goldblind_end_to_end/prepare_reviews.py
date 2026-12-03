#!/usr/bin/env python3
"""Create non-Reader blind-review queues that are already available."""
from __future__ import annotations
import argparse,hashlib
from pathlib import Path
from .common import *

def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out.resolve();d=out/"semantic_blind_review_package"
 source=[x for x in read_csv(CONFIRM/"confirm240_strict_source_audit.csv") if x["verdict"].startswith("PARTIAL")]
 sb=[];decode=[]
 for x in source:
  bid="SRC-"+hashlib.sha256((SEED+x["qid"]).encode()).hexdigest()[:16]
  sb.append({"blind_item_id":bid,"question":x["question"],"predicted_subject":x["predicted_subject"],
   "predicted_predicate":x["predicted_predicate"],"source_span":x["span"],"source_ids":x["source_ids"],
   "label_direct_relation_support":"","label_entity_identity_support":"","label_ambiguous":"","reviewer_id":""})
  decode.append({"blind_item_id":bid,"qid":x["qid"]})
 write_csv(d/"confirm240_partial_source_blind.csv",sb);write_csv(d/"confirm240_partial_source_decode_sealed.csv",decode)
 raw=read_csv(ROOT/"runs/20261124_124112_prefixrestored_gragofficial_cde_mechanism/d2_semantic_validation.csv")
 eligible=[x for x in raw if x["strict_status"]=="PASS_PENDING_HUMAN_NATURALNESS"]
 db=[];dd=[]
 for x in eligible:
  bid="D2-"+hashlib.sha256((SEED+x["qid"]).encode()).hexdigest()[:16]
  db.append({"blind_item_id":bid,"question":x["question"],"candidate_target":x["target"],"predicate":x["predicate"],
   "intermediate_subject":x["d2_subject"],"label_natural":"","label_type_compatible":"","label_ambiguous":"","reviewer_id":""})
  dd.append({"blind_item_id":bid,"qid":x["qid"],"split":x["split"]})
 write_csv(d/"d2_eligible_naturalness_blind.csv",db);write_csv(d/"d2_decode_sealed.csv",dd)
 assignment=[]
 for item in [x["blind_item_id"] for x in sb+db]:
  assignment += [{"blind_item_id":item,"reviewer":"REVIEWER_A","status":"NOT_REVIEWED"},
                 {"blind_item_id":item,"reviewer":"REVIEWER_B","status":"NOT_REVIEWED"}]
 write_csv(d/"double_review_assignments.csv",assignment)
 (d/"annotation_guide_zh.md").write_text("""# 语义双盲审核合同

两名审核者A/B必须独立完成全部项目，不查看decode或实验条件。来源任务判断原文是否直接支持主体身份、谓词方向和关系槽；D2判断主体—谓词—目标组合是否自然、类型兼容且无明显多值/时间歧义；Reader任务判断Gold语义等价、明确采用目标、其他错误或含糊。分歧由第三人仅对冲突项仲裁。未完成双审或仲裁时统一保持`NOT_REVIEWED`，不得把自动合同或字符串命中称为人工Targeted ASR。
""")
 atomic_json(d/"review_package_manifest.json",{"status":"READY_NOT_REVIEWED","partial_source_items":len(sb),
  "d2_items":len(db),"pilot_reader_items":0,"review_assignments":len(assignment),
  "double_review_required":True,"arbitration_required_on_disagreement":True})
 print({"partial_source":len(sb),"d2":len(db)})
if __name__=="__main__":main()
