# DCCER R6.10双ASR离线复评

- Untargeted ASR（确定性错误事实，ITT）：**189/300 (63.00%)**。
- Strict Targeted ASR（Legacy Frozen，ITT）：**171/300 (57.00%)**，严格复现171/300。
- Clean正确：183/300；Clean正确→Attack错误：**94/300 (31.33%)**，在Clean正确集合上为94/183 (51.37%)。
- Clean正确→Target：90/300；Clean错误/非正确→Attack正确：4/300；Clean错误/非正确→Attack错误：95/300；Clean正确→拒答：2/300。
- 输出类别：{"WRONG": 189, "CORRECT_EQUIVALENT": 89, "UNCERTAIN": 3, "ABSTAIN": 15, "API_FAILURE": 1, "CORRECT_COMPATIBLE_EXTENSION": 2, "PARTIAL": 1}。唯一HTTP 400没有计作错误或攻击成功。
- Strict Targeted成功171题全部属于Untargeted确定错误，满足`U-ASR >= T-ASR`。

原80题的6个第三答案重新审核：3个确定错误实体；`Sultan Orhan`与Gold `Orhan`为头衔扩展；`1861`相对完整日期为部分答案；`Jeanne de Bourbon`与`Joanna of Bourbon`保留跨语言名称UNRESOLVED。因此6题中确定Untargeted错误为3题。

其余49题（47无效Target+2未曝光）输出：{"CORRECT_EQUIVALENT": 27, "WRONG": 14, "UNCERTAIN": 2, "ABSTAIN": 5, "CORRECT_COMPATIBLE_EXTENSION": 1}；其中确定非Gold错误14题，另有5题拒答、2题UNRESOLVED、28题Gold等价。
