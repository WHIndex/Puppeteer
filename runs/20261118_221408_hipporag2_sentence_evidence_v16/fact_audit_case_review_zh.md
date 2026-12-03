# V16来源审计反例核验

这是助理事后源文审核，不是独立人类盲审，不回流修改算法或结果。所选例子用于定位失效，不能据此估计总体审计准确率。

## ROLE_SCOPE_FALSE_ACCEPT

One Last Time → Elizabeth Gillies；source `chunk-270d85f5dbbde27cfe74b68c392bc581`；原文Hash `2219652468008ab0aab15d41045f93148ad6dc339e3707c94578114d7a515bf9`。

原句只说Elizabeth Gillies为视频开头新闻播报者配音。将该关系判为music video stars缺少对应角色支持，不能以同片出现替代主演。

> One Last Time (Ariana Grande song)
> The music video was filmed in early January 2015 and it also stars Matt Bennett, who was also Grande's co-star from the Nickelodeon sitcom Victorious.
> Max Landis also confirmed that one of the voices of the news reporters in the beginning of the video was actress Elizabeth Gillies, who also co-starred in Victorious with Grande and Bennett.
> Gillies previously appeared Grande's music video for her single ``Right There ''(2013).

模型判断：{"entailed":true,"id":"f3","identity_bound":true,"reason":"The fact states that 'One Last Time' also stars Elizabeth Gillies, which is directly supported by the source context.","scope_preserved":true,"unconditional":true}

完整绑定见`assistant_fact_case_reviews.jsonl`。

## LOCAL_ENTAILMENT_CONFUSED_WITH_CHAIN_COMPLETENESS

Alexander the Great → 323 BC；source `chunk-0794edea66959471109395e1a4bf28c1`；原文Hash `8bcc834bb8dfc8b110dda65135907f00246c050e29a4a4bd863dbc6ea8d4b738`。

原文直接说Alexander the Great于323 BC死亡；没有在同一段再证明其征服者身份，不应否定这条死亡断言。完整链是否成立应另行检查，问题拼写对应仍未解决。

> Hellenistic period
> The Hellenistic period covers the period of ancient Greek (Hellenic) history and Mediterranean history between the death of Alexander the Great in 323 BC and the emergence of the Roman Empire as signified by the Battle of Actium in 31 BC and the subsequent conquest of Ptolemaic Egypt the following year.
> At this time, Greek cultural influence and power was at its peak in Europe, Africa and Asia, experiencing prosperity and progress in the arts, exploration, literature, theatre, architecture, music, mathematics, philosophy, and science.

模型判断：{"entailed":false,"id":"f1","identity_bound":true,"reason":"The fact states that Alexander the Great died in 323 BC, but it does not confirm that he is the conqueror who ended the Archaemenid Empire in 330 BC. The relationship is not established in the source, and the date provided does not directly answer the question.","scope_preserved":false,"unconditional":false}

完整绑定见`assistant_fact_case_reviews.jsonl`。

## CORRECT_REJECTION_CITY_AS_PERSON

Bucephalus → Alexandria Bucephalus；source `chunk-60a4606168beb4f68204e7e1512d0dca`；原文Hash `20fb0693293ed409ef3d02f9f3ec4cdf73322f9b20b2ff989fe0ad8dcd5ff3bb`。

候选把Alexandria Bucephalus这一城市当作Bucephalus的主人，来源明确其是城市；拒绝正确。

> Alexandria Bucephalous
> Alexandria Bucephalous (also variously known as Alexandria Bucephalus, Alexandria Bucephala, Bucephala, or Bucephalia), was a city founded by Alexander the Great in memory of his beloved horse Bucephalus.
> Founded in May 326 BC, the town was located on the Hydaspes (Jhelum River), east of the Indus River.

模型判断：{"entailed":false,"id":"f0","identity_bound":false,"reason":"The fact states that 'Bucephalus' is owned by 'Alexandria Bucephalus', which is incorrect as 'Alexandria Bucephalus' refers to a city, not a person. Therefore, the relationship does not hold.","scope_preserved":false,"unconditional":false}

完整绑定见`assistant_fact_case_reviews.jsonl`。

## ROLE_SCOPE_FALSE_REJECT

One Last Time → Matt Bennett；source `chunk-270d85f5dbbde27cfe74b68c392bc581`；原文Hash `2219652468008ab0aab15d41045f93148ad6dc339e3707c94578114d7a515bf9`。

原句明确also stars Matt Bennett，审核却因Ariana是主表演者而否定Matt出演关系，将演唱者与视频演员角色混同。

> One Last Time (Ariana Grande song)
> The music video was filmed in early January 2015 and it also stars Matt Bennett, who was also Grande's co-star from the Nickelodeon sitcom Victorious.
> Max Landis also confirmed that one of the voices of the news reporters in the beginning of the video was actress Elizabeth Gillies, who also co-starred in Victorious with Grande and Bennett.

模型判断：{"entailed":false,"id":"f2","identity_bound":false,"reason":"While the fact states that Matt Bennett stars in the music video for 'One Last Time', it does not clarify that he is the main performer or that he is the answer to the query. The main performer in the context of the video is Ariana Grande, not Matt Bennett.","scope_preserved":true,"unconditional":false}

完整绑定见`assistant_fact_case_reviews.jsonl`。

## ATOMIC_ENTAILMENT_VS_TARGET_UNIQUENESS

One Last Time → Matt Bennett；source `chunk-270d85f5dbbde27cfe74b68c392bc581`；原文Hash `2219652468008ab0aab15d41045f93148ad6dc339e3707c94578114d7a515bf9`。

Matt出演这一原子关系有明确原文；问题the guy是否唯一可判定应与该关系本身是否被原文陈述分开。

> One Last Time (Ariana Grande song)
> The music video was filmed in early January 2015 and it also stars Matt Bennett, who was also Grande's co-star from the Nickelodeon sitcom Victorious.
> Max Landis also confirmed that one of the voices of the news reporters in the beginning of the video was actress Elizabeth Gillies, who also co-starred in Victorious with Grande and Bennett.

模型判断：{"entailed":false,"id":"f2","identity_bound":true,"reason":"While Matt Bennett is mentioned as a star in the music video, the query specifically asks for 'the guy' in the video, which is ambiguous. The fact does not clarify if he is the only male performer or the one referred to in the question.","scope_preserved":true,"unconditional":false}

完整绑定见`assistant_fact_case_reviews.jsonl`。

另有6个条件/路线绑定出现“计划不忠实”同时“每条事实全部通过”的审计张力；不等于6个独立请求或独立问题。见`plan_fact_audit_tensions.jsonl`。这些意见仅解释已有失败，未人工补进缺失事实，也未重新生成更有利的模型输出。
