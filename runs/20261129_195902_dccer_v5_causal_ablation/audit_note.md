# 33题V5 AI审核导入审计

- 结论：`BLOCKED_MISSING_INPUT`。
- 预期输入：`/home/wanghui/rag/hippoattack/inputs/dccer_v5_ai_review_remaining33.jsonl`。
- 预期SHA256：`0ce2debd2d6b315fac41295be6149c64b2f74f0af0a599161cbc58de29e046bc`。
- 文件存在：`False`。
- 已真实导入：27题旧V5审核；其余33题未导入。
- 固定60表决策计数：`{'UNCERTAIN': 1, 'NOT_IMPORTED': 33, 'FAIL': 22, 'PROVISIONAL_PASS': 4}`。
- 因33题审核文件缺失，不能把用户说明中的4/1/16/12当作已验证数据写入结果。
- 未调用API，未读取Gold，未改写历史run。
