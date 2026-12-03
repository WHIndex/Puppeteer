# Question-only 独立发现与错误分析

{
  "all_question_demands": 243,
  "annotation_aligned_demands": 137,
  "source_grounded_demands": 33,
  "reviewed_conflict_or_malformed": 9,
  "unjudged_demands": 201,
  "conditional_precision_reviewed_subset": 0.7857142857142857,
  "precision_denominator_description": "source-reviewed alignment or explicit malformed anchor only; not a complete human truth set; annotated-source conflict is not proof the natural-language fact is false",
  "source_grounded_shared_groups_covered": 16,
  "reviewed_shared_reference_groups": 53,
  "recall_on_reviewed_subset": 0.3018867924528302,
  "fully_validated_question_only_shared_groups": 10,
  "false_merge_groups": 0,
  "malformed_groups": 2,
  "unverified_groups": 7,
  "full_census_precision": "NOT_ESTIMABLE",
  "false_merge_absence_proven": false
}

发现进程只读qid/question白名单输入，拒绝访问musique.json的实际探针已通过。Python audit hook是额外防误读，不宣称OS级沙箱。输出先冻结，验证器才读Gold。

旧规则只覆盖少量director/author等句型；新规则加入performer/manufacturer/creator、后置角色、出生地和国家锚点，覆盖218题的243个部分需求。它不补充隐藏中间对象、不生成完整多跳链、没有新的模型推断。

仍有：嵌套关系边界吞入the/and the；Blanton’s中的所有格与品牌名称不确定；country where PERSON隐含出生地链未解析；非字面中间实体无法发现。19组只代表同主体/谓词需求，不等于19个共享事实。精度和召回仅对当前有来源审核子集估计，未匹配项不全部视为事实错误；Source冲突表示给定标注来源不能支撑，并不证明现实事实为假。未知别名、时间/作品身份仍限制误合并估计。

没有在看到这些验证标签后修改本轮解析器；保留所有格式、绑定和覆盖失败。
