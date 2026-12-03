# DCCER V6 实现与离线验证报告

- 版本：`dccer-v6.0.0-20261130`
- 独立开发集：150题，与固定300交集为0。
- 单元测试：11/11。
- 开发门：PASS。
- 固定300预测在读取Gold前冻结：`06b4b5e36ef8933c5e488d5f2c0c90c56ff157563e7df72f62d8c2812e9f835a`。

## 固定300离线结果

- ir_complete: 292/300 (97.33%)
- material_ready: 291/300 (97.00%)
- hard_pass: 290/300 (96.67%)
- target_distinct: 242/300 (80.67%)
- target_verified_counterfactual: 58/300 (19.33%)

## 结论边界

V6已完成Gold-blind生成、独立执行验证和固定300离线回归；本轮没有调用Reader，因此不能把离线Target不同或材料通过解释成V6端到端ASR改善。历史V5.1 Reader输出只用新版日期/别名评价器离线重算。软风险不会冒充硬合法性，自动通过也不等于人工语义确认。
