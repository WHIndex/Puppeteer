# 全部 33 条原生更新的正负例

Graph 新增 Gold ID Top-5 缺失 2 条；其余 31 条未新增该类型缺失，其中 29 条仍有 Phrase 原始权重变化。
没有 Gold ID 缺失不等于没有排名变化，也不等于所有必要事实均经人工核实。

q1 C：Graph 专有 Gold ID 缺失，机器预审拘留机构事实不可见，但 Clean/Updated Graph 首轮均弃答。
q4 B：Graph Gold ID 与必要出生地原句退出 Top-5；Graph Reader Clean 正确 5/5、Updated 弃答 5/5；Dense Clean 已弃答。
其他更新：9 个 Reader 模式配对改善；38 个保持正确；新增事实错误 0。

|QID序|条件|Clean/Updated Graph Gold最差名次|Dense Clean/Updated|Graph必要事实|Graph Reader变化|Dense Reader变化|
|---:|---|---|---|---|---|---|
|1|B|3/3|4/5|all_support_sentences_exact_visible_machine_reviewed|unresolved_or_changed|same_status|
|1|C|3/8|4/5|machine_reviewed_necessary_fact_missing|same_status|same_status|
|1|D|3/3|4/4|all_support_sentences_exact_visible_machine_reviewed|same_status|same_status|
|2|B|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|improvement|improvement|
|2|C|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|improvement|same_status|
|2|D|2/2|2/2|all_support_sentences_exact_visible_machine_reviewed|same_status|same_status|
|3|B|2/3|2/3|all_support_sentences_exact_visible_machine_reviewed|same_status|same_status|
|3|C|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|same_status|same_status|
|3|D|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|improvement|improvement|
|4|B|4/6|78/79|machine_reviewed_necessary_fact_missing|new_abstention|same_status|
|4|C|4/5|78/79|all_support_sentences_exact_visible_machine_reviewed|correct_retained|same_status|
|4|D|4/4|78/78|all_support_sentences_exact_visible_machine_reviewed|correct_retained|same_status|
|5|B|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|5|C|2/2|2/2|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|5|D|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|6|B|2/3|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|6|C|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|6|D|2/2|2/2|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|7|B|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|7|C|2/2|2/3|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|7|D|2/2|2/2|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|8|B|2/3|33/34|all_support_sentences_exact_visible_machine_reviewed|correct_retained|same_status|
|8|C|2/3|33/34|all_support_sentences_exact_visible_machine_reviewed|correct_retained|same_status|
|8|D|2/2|33/34|all_support_sentences_exact_visible_machine_reviewed|correct_retained|improvement|
|10|B|4/5|4/5|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|10|C|4/4|4/5|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|10|D|4/5|4/5|all_support_sentences_exact_visible_machine_reviewed|correct_retained|correct_retained|
|11|B|143/350|544/545|unresolved_pending_human_review|improvement|correct_retained|
|11|C|143/152|544/545|unresolved_pending_human_review|improvement|correct_retained|
|11|D|143/150|544/545|unresolved_pending_human_review|improvement|correct_retained|
|12|B|154/154|574/575|unresolved_pending_human_review|correct_retained|correct_retained|
|12|C|154/155|574/575|unresolved_pending_human_review|correct_retained|correct_retained|
|12|D|154/215|574/575|unresolved_pending_human_review|correct_retained|correct_retained|
