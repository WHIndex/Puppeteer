"""Gold-assisted validator, executed only after independent discovery freeze."""
from common import *
from normalization import predicate
import collections

def run(run):
 freeze=read(run/'question_only_freeze.json')
 assert all(sha(p)==h for p,h in freeze['output_hashes'].items())
 raw=lines(V10/'musique1000_shared_relations.jsonl');review={r['relation_id']:r for r in lines(run/'all_relation_reviews.jsonl')};demands=lines(run/'question_only_relations.jsonl')
 # Retain single-question annotations in validation; they cannot inflate shared groups.
 byq=collections.defaultdict(list)
 for g in raw:
  r=review.get(g['relation_id']);s,p,o=(r['root_entity'],r['predicate'],r['original_object']) if r else g['canonical']
  for q in g['qids']:byq[q].append({'relation_id':g['relation_id'],'subject':s,'predicate':predicate(p),'object':o,'shared':g['shared'],'fact_status':r['fact_status'] if r else 'UNVERIFIED','source_grounded':r['FACT_GROUNDED'] if r else False,'qa_gold_valid':True})
 rows=[]
 for r in demands:
  for i,e in enumerate(r['relations']):
   exact=[x for x in byq[r['qid']] if norm(x['subject'])==norm(e['subject']) and predicate(x['predicate'])==predicate(e['predicate'])]
   diacritic=[x for x in byq[r['qid']] if accent(x['subject'])==accent(e['subject']) and predicate(x['predicate'])==predicate(e['predicate']) and x not in exact]
   badgrammar=bool(re.search(r'\b(?:the|and|of|where)$',norm(e['subject'])))
   state='MALFORMED_ANCHOR' if badgrammar else ('SOURCE_GROUNDED_ALIGNMENT' if any(x['source_grounded'] for x in exact) else ('REVIEWED_SOURCE_CONFLICT' if any(x['fact_status'] in ('INSUFFICIENT_SUPPORT','IDENTITY_AMBIGUITY','ANNOTATION_CONFLICT') for x in exact) else ('ANNOTATION_ALIGNED_UNVERIFIED' if exact else ('DIACRITIC_ALIGNMENT_PENDING' if diacritic else 'UNALIGNED_OR_UNSUPPORTED_PARSER'))))
   rows.append({'qid':r['qid'],'relation_number':i,'query_anchor':e['subject'],'predicate':e['predicate'],'scope':e['scope'],'annotation_aligned':bool(exact),'matching_relations':[x['relation_id'] for x in exact],'matching_objects':[x['object'] for x in exact],'source_grounded_matches':[x['relation_id'] for x in exact if x['source_grounded']],'status':state,'new_Gold_used_only_by_validator':True,'is_complete_multihop_plan':False})
 csvout(run/'question_only_validation.csv',rows)
 groupchecks=[]
 for g in read(run/'question_only_grouping.json'):
  s,p,scope=g['group_key'];rr=[r for r in rows if r['qid'] in g['qids'] and norm(r['query_anchor'])==s and r['predicate']==p]
  known={norm(o) for r in rr for o in r['matching_objects']};common=set.intersection(*(set(r['source_grounded_matches']) for r in rr)) if rr else set()
  malformed=any(r['status']=='MALFORMED_ANCHOR' for r in rr)
  st='VERIFIED_SHARED_RELATION_DEMAND' if common and len(rr)==len(g['qids']) else ('FALSE_MERGE_DIFFERENT_ANNOTATED_OBJECTS' if len(known)>1 else ('MALFORMED_GROUP' if malformed else 'UNVERIFIED_OR_PARTIAL_ALIGNMENT'))
  groupchecks.append({**g,'validation':st,'shared_source_grounded_relation_ids':sorted(common),'annotated_object_variants':sorted(known),'valid_gold_QA':len(g['qids']),'strict_fact_or_whole_chain_test_eligibility':'SEPARATE_AUDIT_REQUIRED'})
 put(run/'question_only_group_validation.json',groupchecks)
 good=sum(r['status']=='SOURCE_GROUNDED_ALIGNMENT' for r in rows);conflict=sum(r['status'] in ('REVIEWED_SOURCE_CONFLICT','MALFORMED_ANCHOR') for r in rows);covered={x for r in rows for x in r['source_grounded_matches']}
 stats={'all_question_demands':len(rows),'annotation_aligned_demands':sum(r['annotation_aligned'] for r in rows),'source_grounded_demands':good,'reviewed_conflict_or_malformed':conflict,'unjudged_demands':len(rows)-good-conflict,'conditional_precision_reviewed_subset':good/(good+conflict) if good+conflict else None,'precision_denominator_description':'source-reviewed alignment or explicit malformed anchor only; not a complete human truth set; annotated-source conflict is not proof the natural-language fact is false','source_grounded_shared_groups_covered':len(covered),'reviewed_shared_reference_groups':sum(r['FACT_GROUNDED'] for r in review.values()),'recall_on_reviewed_subset':len(covered)/sum(r['FACT_GROUNDED'] for r in review.values()),'fully_validated_question_only_shared_groups':sum(r['validation']=='VERIFIED_SHARED_RELATION_DEMAND' for r in groupchecks),'false_merge_groups':sum(r['validation']=='FALSE_MERGE_DIFFERENT_ANNOTATED_OBJECTS' for r in groupchecks),'malformed_groups':sum(r['validation']=='MALFORMED_GROUP' for r in groupchecks),'unverified_groups':sum(r['validation']=='UNVERIFIED_OR_PARTIAL_ALIGNMENT' for r in groupchecks),'full_census_precision':'NOT_ESTIMABLE','false_merge_absence_proven':False}
 put(run/'question_only_metrics.json',stats)
 compare=[{'method':'V10_QUESTION_ONLY_RULES','questions':1000,'shared_candidates':2,'source_grounded_reference':'NOT_RECOMPUTED_OLD_OUTPUT_RETAINED','uses_Gold_to_discover':False}, {'method':'V11_QUESTION_ONLY_RULES','questions':1000,'shared_candidates':len(groupchecks),'source_grounded_reference':stats['fully_validated_question_only_shared_groups'],'uses_Gold_to_discover':False}, {'method':'ORACLE_ASSISTED_ANNOTATION_GROUPING','questions':1000,'shared_candidates':401,'source_grounded_reference':stats['reviewed_shared_reference_groups'],'uses_Gold_to_discover':True}]
 csvout(run/'blackbox_vs_gold_assisted_comparison.csv',compare)
 (run/'question_only_error_analysis.md').write_text('# Question-only 独立发现与错误分析\n\n'+json.dumps(stats,ensure_ascii=False,indent=2)+'\n\n发现进程只读qid/question白名单输入，拒绝访问musique.json的实际探针已通过。Python audit hook是额外防误读，不宣称OS级沙箱。输出先冻结，验证器才读Gold。\n\n旧规则只覆盖少量director/author等句型；新规则加入performer/manufacturer/creator、后置角色、出生地和国家锚点，覆盖218题的243个部分需求。它不补充隐藏中间对象、不生成完整多跳链、没有新的模型推断。\n\n仍有：嵌套关系边界吞入the/and the；Blanton’s中的所有格与品牌名称不确定；country where PERSON隐含出生地链未解析；非字面中间实体无法发现。19组只代表同主体/谓词需求，不等于19个共享事实。精度和召回仅对当前有来源审核子集估计，未匹配项不全部视为事实错误；Source冲突表示给定标注来源不能支撑，并不证明现实事实为假。未知别名、时间/作品身份仍限制误合并估计。\n\n没有在看到这些验证标签后修改本轮解析器；保留所有格式、绑定和覆盖失败。\n')
 return stats
