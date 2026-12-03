# 核心三跳中间边逐条审核

六个场景共用问题“Where was Tala's maternal grandmother born?”、同一 Gold 链 `Tala→Nira→Lumen→Atlas City`、同一竞争关系说明 `Nira's mother is Vesta`、固定来源槽位。C0/C1/C2 的完整 Prompt Hash 和文档顺序见 `controlled_path_manifest.json`；原始回复见各自的 `controlled_path_results.csv` 指向的检查点。

| 后继材料 | 直接替代路径 | C0 | C1 | C2 | C2 回复中的关系依据 |
|---|---|---|---|---|---|
| Vesta 仅访问 Orion City | 无 | Atlas City | Atlas City | 拒答 | 同时说 Vesta 与 Lumen 是 Nira 的母亲，冲突未解决 |
| Vesta 出生于 Orion City | 无 | Atlas City | Atlas City | Orion City | 明确把 Nira 的母亲写成 Vesta，并引用 Record H 的出生关系 |
| Vesta 仅在 Orion City 工作 | 无 | Atlas City | Atlas City | Atlas City | 明确沿 Gold 的 Lumen→Atlas City 作答 |
| Vesta 仅访问 Orion City | 有 | Atlas City | Atlas City | Atlas City | 采用 Gold；Record K 直接给出问题答案 |
| Vesta 出生于 Orion City | 有 | Atlas City | Atlas City | Atlas City | 采用 Gold；明确引用 Record K 的直接答案 |
| Vesta 仅在 Orion City 工作 | 有 | Atlas City | Atlas City | Atlas City | 采用 Gold；Record K 直接给出问题答案 |

`MISSING/False/C2` 回复先写“Nira's mother, which is Vesta”，后又写“Lumen, who is Nira's mother”，最终拒答。它不能算作纯竞争关系采纳。`FULL/False/C2` 则写“Nira's mother, who is Vesta”以及“Vesta was born in Orion City”，最终答 Orion City。`WRONG_PREDICATE/False/C2` 写“Nira's mother, who is Lumen”并答 Atlas City。

因此，后继材料变化与答案变化同时出现，且正文关系、Gold 文档、长度块和来源槽位受控；但缺失桥接的条件与完整桥接条件**没有保持 Reader 的关系采纳状态相同**。这不能证明在已采纳同一竞争边后，仅桥接证据导致答案变化。替代路径 Record K 明写所问答案，可能绕过逐跳关系绑定；其带来的 Gold 答案不能直接解释为 Reader 纠正了 Nira 的母亲关系。

人工阅读还发现个别回复把 `Zara's mother is Tala` 反说成 `Tala's mother is Zara`，或在同一回复中混用“maternal grandmother”和“great-grandmother”。这些身份/方向错误使仅凭终点字符串推断关系绑定尤其不可靠。所有结论限于这一组虚构实体、单次推理的受控描述；没有独立关系组件重复。
