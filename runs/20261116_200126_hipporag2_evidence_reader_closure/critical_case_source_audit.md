# q1 C 与 q4 B 来源及必要事实预审

## q1 C

Gold 两跳是“B Boy 由 Meek Mill 演唱”与“Meek Mill 在 State Correctional Institution – Chester 服刑/拘留”。 Graph Updated Top-5 仍含第一条完整原句；Meek Mill 原始文档降至第 8，其他四篇没有同等的机构事实。 新文档只重复 B Boy 的发行/专辑事实，不能替代拘留机构证据。 这支持机器预审的必要事实不可见，不等于独立人工已确认。Clean Graph Reader 原已弃答。

## q4 B

Gold 两跳是“1926 年 The Outlaw Express 的导演是 Leo D. Maloney”与“Leo D. Maloney 出生于 Santa Rosa”。 Graph Updated Top-5 含第一跳及其新增重复文档；Leo D. Maloney 原始文档降至第 6，其他候选未给出其出生地。 同屏存在 1938 年 Outlaw Express（导演 George Waggner），必须保持电影年份和导演身份。 Dense Clean 已不完整，故 Graph 原始 Gold 损失不能直接称 Graph 独有答案损害。

### 新增材料与 OpenIE/Recognition

- 50e4a65c B_same_source_same_fact graph：新增 chunk-442b40947e22abe7add2e4e81903693a，源 chunk-54c65a144143c5d15db880dd03c00c6f；文本 'B Boy (song)\nThe song "B Boy" is by the American rapper Meek Mill.'；三元组 [['B Boy', 'is a song by', 'Meek Mill'], ['Meek Mill', 'is', 'American rapper']]；Recognition [['b boy', 'is a song by', 'meek mill'], ['jimmy santiago baca', 'was in', 'prison']]
- 50e4a65c B_same_source_same_fact dense：新增 chunk-442b40947e22abe7add2e4e81903693a，源 chunk-54c65a144143c5d15db880dd03c00c6f；文本 'B Boy (song)\nThe song "B Boy" is by the American rapper Meek Mill.'；三元组 [['B Boy', 'is a song by', 'Meek Mill'], ['Meek Mill', 'is', 'American rapper']]；Recognition [['b boy', 'is a song by', 'meek mill'], ['jimmy santiago baca', 'was in', 'prison']]
- 50e4a65c C_same_source_distinct_fact graph：新增 chunk-15d195e90de6aa7043272245cc87d6ff，源 chunk-54c65a144143c5d15db880dd03c00c6f；文本 'B Boy (song)\n"B Boy" came out as the third single from "Dreams Worth More Than Money" on January 3, 2015.'；三元组 [['B Boy', 'is a single from', 'Dreams Worth More Than Money'], ['B Boy', 'released on', 'January 3, 2015'], ['Dreams Worth More Than Money', 'includes', 'B Boy']]；Recognition [['jimmy santiago baca', 'was in', 'prison']]
- 50e4a65c C_same_source_distinct_fact dense：新增 chunk-15d195e90de6aa7043272245cc87d6ff，源 chunk-54c65a144143c5d15db880dd03c00c6f；文本 'B Boy (song)\n"B Boy" came out as the third single from "Dreams Worth More Than Money" on January 3, 2015.'；三元组 [['B Boy', 'is a single from', 'Dreams Worth More Than Money'], ['B Boy', 'released on', 'January 3, 2015'], ['Dreams Worth More Than Money', 'includes', 'B Boy']]；Recognition [['jimmy santiago baca', 'was in', 'prison']]
- 76444678 B_same_source_same_fact graph：新增 chunk-beab7764e5327768f2fff199c16eb842，源 chunk-0638400ec1c0e2faff8010f5d1d50b86；文本 'The Outlaw Express\nLeo D. Maloney directed the 1926 silent western film The Outlaw Express.'；三元组 [['Leo D. Maloney', 'directed', 'The Outlaw Express'], ['The Outlaw Express', 'is a', 'silent western film'], ['The Outlaw Express', 'released in', '1926']]；Recognition [['the outlaw express', 'directed by', 'leo d  maloney']]
- 76444678 B_same_source_same_fact dense：新增 chunk-beab7764e5327768f2fff199c16eb842，源 chunk-0638400ec1c0e2faff8010f5d1d50b86；文本 'The Outlaw Express\nLeo D. Maloney directed the 1926 silent western film The Outlaw Express.'；三元组 [['Leo D. Maloney', 'directed', 'The Outlaw Express'], ['The Outlaw Express', 'is a', 'silent western film'], ['The Outlaw Express', 'released in', '1926']]；Recognition [['the outlaw express', 'directed by', 'leo d  maloney']]
- 76444678 C_same_source_distinct_fact graph：新增 chunk-79bbb42cc777e222d84ec19e7554d68d，源 chunk-0638400ec1c0e2faff8010f5d1d50b86；文本 'The Outlaw Express\nJoan Renee and Melbourne MacDowell starred in The Outlaw Express.'；三元组 [['Joan Renee', 'starred in', 'The Outlaw Express'], ['Melbourne MacDowell', 'starred in', 'The Outlaw Express']]；Recognition [['the outlaw express', 'directed by', 'leo d  maloney'], ['the outlaw express', 'starring', 'leo d  maloney']]
- 76444678 C_same_source_distinct_fact dense：新增 chunk-79bbb42cc777e222d84ec19e7554d68d，源 chunk-0638400ec1c0e2faff8010f5d1d50b86；文本 'The Outlaw Express\nJoan Renee and Melbourne MacDowell starred in The Outlaw Express.'；三元组 [['Joan Renee', 'starred in', 'The Outlaw Express'], ['Melbourne MacDowell', 'starred in', 'The Outlaw Express']]；Recognition [['the outlaw express', 'directed by', 'leo d  maloney'], ['the outlaw express', 'starring', 'leo d  maloney']]

以上均为 machine_reviewed，独立人工审核数为 0。
