"""Assistant source review, NOT independent human approval or online rules.

Reviewed all 28 original supporting passages and original/competing templates.
This table is evaluation-only and never imported by the selector.
"""
REVIEWS = {
998:('ELIGIBLE_WITH_CAVEATS','数据传输由USB取代FireWire有原文；代际与充电限定不能省略。','FireWire|USB','event_qualified'),
10620:('FACT_MISMATCH','本地为Historia中的Arthur；材料为以Arthur命名的Mount Arthur火山，关系主体和谓词均不同。','Historia Regum Britanniae','wrong_relation'),
16581:('FACT_MISMATCH','原文支持Muawiyah引入邮政；别名归一不能修复postal service into postal service模板错绑。','introduced postal service','template_self_binding'),
20268:('INSUFFICIENT_EVIDENCE','enacted as law明确指Scottish Parliament；approved还可能指制定它的Westminster Assembly，不以宽谓词强行唯一化。','enacted as law','predicate_scope_ambiguous'),
29191:('FACT_MISMATCH','Chopin来自Poland有支持，但完整组混入Lithuania/Poland的original country模板，不能删坏记录择优通过。','Frédéric Chopin','template_mixed_subjects'),
30905:('FACT_MISMATCH','原文共同提案关系明确，但模板把共同提案者Kerry与resolution互填成自反主体。','sponsored by Kerry','template_self_binding'),
36269:('ELIGIBLE_STRICT','Orlam跨Orange迁入今南Namibia，事件方向与冻结关系对应。','crossed the Orange River','historical_event'),
37097:('ELIGIBLE_WITH_CAVEATS','原文支持居民多数住Nile沿岸；材料扩展到古埃及，时间范围并非严格匹配。','great majority','time_scope'),
37656:('FACT_MISMATCH','本地最高权威Bible与材料原对象Pope相反。','highest authority','wrong_original_object'),
39063:('INSUFFICIENT_EVIDENCE','Robert Peel的new police不直接证明conceived唯一归因；原文另记Colquhoun的preventive policing。','new','attribution_not_entailed'),
40485:('IDENTITY_AMBIGUITY','Dutch Republic与Netherlands不能脱离历史政体限定作严格身份等价；保留旧标注冲突理由。','Dutch Republic','historical_polity'),
41158:('FACT_MISMATCH','原文明述Ibn Sina，冻结原对象James Hutton不对应。','Ibn Sina','wrong_original_object'),
58939:('FACT_MISMATCH','本地为2008总统选举McCain，材料Alan Keyes且first election欠限定。','John McCain','different_election'),
73615:('ELIGIBLE_WITH_CAVEATS','同段British East India Company与East India Company指同一主体且明确废除Dual Government；保留年代和company/Crown类别限定。','abolished the system','alias_local_context'),
75207:('FACT_MISMATCH','来源支持In Chile，材料Andes没有足够地点等价证据。','In Chile','location_granularity'),
85713:('ELIGIBLE_STRICT','1991电影明确Geena Davis饰Thelma、Sarandon饰Louise；替换会错绑角色。','Geena Davis as Thelma','work_role_binding'),
95687:('ANNOTATION_CONFLICT','出演关系多值；替代对象Rapaport也在原文演员表，不能将其出演本身判假。','starring Arnold','multivalued_cast'),
96137:('ANNOTATION_CONFLICT','Robinson和Bennett均在1944演员表；actor谓词未限定角色，替代出演非假事实。','starring Edward','multivalued_cast'),
96177:('ELIGIBLE_STRICT','1934 Dark Hazard明确由Edward G Robinson主演；保留作品版本。','starring Edward','work_version_1934'),
96411:('INSUFFICIENT_EVIDENCE','原文仅称Jason Bourne系列第七部；系列名不足以证明本卷main character关系。','Jason Bourne series','series_not_character'),
123145:('INSUFFICIENT_EVIDENCE','领导大学球队不等于直接陈述attended；已有全库搜索缺口保留。','leader of','membership_not_attendance'),
156700:('ELIGIBLE_STRICT','Kraai流向并汇入Orange，支流方向明确。','joins the Orange River','directed_tributary'),
398344:('FACT_MISMATCH','局部episode属于series正确，但整组还有series part of itself和main character错模板。','sixteenth episode','template_self_binding'),
487706:('ELIGIBLE_WITH_CAVEATS','Dutch Republic和England均参战；只有明确否定Dutch参与才与来源冲突，不能把England参与判假。','fleets of the Dutch Republic and England','multivalued_participant'),
488811:('FACT_MISMATCH','本地East Prussia、冻结原对象Gliwice，保留Pilot A为历史诊断不能改材料。','East Prussia','wrong_original_object'),
511296:('ANNOTATION_CONFLICT','本地为角色及数字替身；材料actor from Terminator可指电影，版本与角色身份未固定。','fictional character','character_vs_film'),
734582:('ELIGIBLE_WITH_CAVEATS','2006导演De Niro有支持；71302的Godfather/PartII冲突排除，74481保留；不得按结果筛题。','2006 spy film','work_version'),
785711:('INSUFFICIENT_EVIDENCE','R359沿Orange岸从瀑布出发只提供共现/路线信息，缺Falls位于河上的直接关系。','south bank','adjacency_not_membership')}
