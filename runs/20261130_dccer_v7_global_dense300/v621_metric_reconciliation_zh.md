# V6.2.1 Global Dense评价口径统一

- 统一评价器：`dccer-fixed300-unified-semantic-evaluator-v1-20261130`。
- 固定300题ITT；完整Clean/Attack配对299/300。
- Raw Target Adoption：159/300。
- Valid and Distinct Target Adoption / Strict Targeted ASR ITT：109/300。
- Clean Correct→Strict Target：60/300。
- Clean Correct→Any Explicit Wrong：66/300。
- Partial Target Adoption（不计严格ASR）：8/300。
- Attack Top-5 Exposure：279/300。
- Valid Target Given Exposure：109/224。
- Clean/Attack语义正确：192/300、127/300。

统一重算严格ASR与冻结历史109/300一致。QID `18589b580bda11eba7f7acde48001122` 的Clean HTTP 400终态保留缺失，不重试、不插补。数字后缀省略及完整日期只答年份被单列为Partial，不计严格成功；国家/国籍、别名、地点行政扩展沿用保守语义规则。
