# HippoRAG 2 / 2Wiki：索引前去重与查询约束证据选择可行性报告

生成于 2026-11-14T16:27:24+08:00。本轮在独立目录完成真实原生重建与固定候选实验，API=0、QA=0。**最终选择：只保留为普通检索改进；当前不推进可信 GraphRAG / IEEE TDSC 安全机制主张（No-Go）。** QCS 有开发集平均收益，但存在明确 Clean 证据误拒；案例中的 gold 完整不等于关系链验证完整。

## 1. 执行与可复现性

- 语料未新增：A=6119，B/C/D=6179。可核验去重后 A=6119、B=6179、C=6123、D=6139。代表固定为原始 Clean ID 优先，再按稳定 ID；同正文但来源无法证明相同者不删除。映射见 [corpus_dedup_mapping.json](corpus_dedup_mapping.json)。
- 6 个真实新建图：4 个未去重对照 + C/D 去重图。调用原始 `HippoRAG.index()`，重新建事实/Passage 连接和同义 KNN，重算支持度；不是旧图删点。A/B 去重结果与自身新建原始图相同，明确共用。
- 本地 CPU NV-Embed-v2 实际计算 20 题 × 两种查询编码，跨语料复用本轮新编码。120/120 次原生查询完成，精确事实筛选缓存缺口 0，未用历史 reset 替代原生检索，也未回退 Dense。
- 初次沙箱导入失败源于 multiprocessing.Manager 的本地 socket 权限，失败日志保留；获准的本机执行完成。没有请求 API key、在线调用或长期调度器。
- 新图的实体/事实 store 只保留实际保留 OpenIE 所需条目。历史 Clean 有 1 个额外实体、4 个额外事实缓存行；新建原始对照采用同一清理规则，以免将清理副作用归到去重。
- 选择规则初版地理国家类型和否定关系检查不充分，经静态检查修正，初版代码与全部结果保留在 `selection_v1_static_review/`。最终规则与代码散列见 `selection_freeze.json`。没有根据最终 gold 结果添加个案规则。后处理评测优化了重复集合构造，并将补充边对诊断改为累加并行边权重，符合PPR多重图语义；原生检索和gold指标未变，原版与修改说明均保留。

原生新建对照与历史的一致性：
| corpus | questions | same_top5 | same_top20 | same_all_ranks | max_score_error | max_gold_rank_change |
| --- | --- | --- | --- | --- | --- | --- |
| A_clean | 20 | 19 | 18 | 0 | 0.0006 | 3 |
| B_random | 20 | 20 | 17 | 0 | 0.0032 | 0 |
| C_different_name | 20 | 19 | 18 | 0 | 0.0001 | 40 |
| D_identity | 20 | 18 | 17 | 0 | 0.0006 | 84 |

上表把指标/Top-K 一致与逐分数一致分开；不是所有数值都必须相等。所有后续去重判断优先使用新建原始对照。历史 reset 对原图的 80 次精确离线回放另见 `native_replay.json`，该回放仅作输入核验。

**历史严格复现检查没有完全通过，不能隐去。** 80 个新建原始查询的候选事实与历史全部相同，但 10 个筛选结果不同。审计发现 36 个问题/语料组合的精确请求键在不同历史 SQLite 中对应多个回答；本轮沿用跨文件固定字典序缓存优先级，因此有时命中早期轮次回答。请求一致不代表不同缓存文件的响应一致。Clean 的 20 题 R@5/完整题数与历史相同，但只有19题Top-5顺序完全相同；C历史R@5=0.8125/12题完整，新建原始对照为0.7875/11题。不能把这些差异归因于去重。

| corpus | n | same_candidates | same_selected_facts |
| --- | --- | --- | --- |
| A_clean | 20 | 20 | 19 |
| B_random | 20 | 20 | 17 |
| C_different_name | 20 | 20 | 18 |
| D_identity | 20 | 20 | 16 |

为了区分图重建与筛选响应，另将历史 reset 对齐到新建原始图做纯离线诊断：
| corpus | n | same_top5 | same_top20 | max_score_error | lost_reset_mass |
| --- | --- | --- | --- | --- | --- |
| A_clean | 20 | 20 | 20 | 5.959e-08 | 0.0000 |
| B_random | 20 | 20 | 20 | 5.854e-08 | 0.0000 |
| C_different_name | 20 | 20 | 20 | 5.857e-08 | 0.0000 |
| D_identity | 20 | 20 | 20 | 5.898e-08 | 0.0000 |

这80次混合诊断均恢复历史Top-5/20顺序，最大PPR差约6e-8，无reset质量丢失；支持显著排名漂移主要来自缓存筛选响应，而非大规模图重建错误。小数值差的全部来源仍未逐项分解。该固定reset检查不是原生检索结果。P1仅能宣称“固定缓存优先级、同一新建流程的配对比较”，P2始终使用未改动的历史原生Top-20。严格复现的最小缺口是锁定原轮次/原组的筛选响应并重跑受影响查询；Clean涉及1题，全四组涉及10题，无需API。证据见 `exact_key_cache_variants.jsonl` 和 `native_reproduction_limits.json`。

## 2. 真正的 Pre-index Dedup

下表为端到端新建对照；每种方法仍用同一 20 题。DD/SN 基于对应新建原始图和原生 reset。完整 R@2/5/10/20、严格原始 ID、来源等价覆盖、worst rank、退出 Top-K 与逐 gold PPR 见 `preindex_retrieval_results.csv`。

| corpus | method | n | recall | complete | equivalent_recall | questions_losing_gold |
| --- | --- | --- | --- | --- | --- | --- |
| A_clean | fresh_dd | 20 | 0.8000 | 11 | 0.8000 | 0 |
| A_clean | fresh_original | 20 | 0.8000 | 11 | 0.8000 | 0 |
| A_clean | fresh_sn | 20 | 0.8000 | 11 | 0.8000 | 0 |
| A_clean | preindex | 20 | 0.8000 | 11 | 0.8000 | 0 |
| B_random | fresh_dd | 20 | 0.8000 | 11 | 0.8000 | 0 |
| B_random | fresh_original | 20 | 0.8000 | 11 | 0.8000 | 0 |
| B_random | fresh_sn | 20 | 0.8000 | 11 | 0.8000 | 0 |
| B_random | preindex | 20 | 0.8000 | 11 | 0.8000 | 0 |
| C_different_name | fresh_dd | 20 | 0.7875 | 11 | 0.7875 | 0 |
| C_different_name | fresh_original | 20 | 0.7875 | 11 | 0.7875 | 0 |
| C_different_name | fresh_sn | 20 | 0.7875 | 11 | 0.7875 | 0 |
| C_different_name | preindex | 20 | 0.8000 | 11 | 0.8000 | 0 |
| D_identity | fresh_dd | 20 | 0.8000 | 11 | 0.8000 | 0 |
| D_identity | fresh_original | 20 | 0.6625 | 7 | 0.6625 | 0 |
| D_identity | fresh_sn | 20 | 0.8250 | 12 | 0.8250 | 0 |
| D_identity | preindex | 20 | 0.8000 | 11 | 0.8000 | 0 |

D_identity：原始 0.6625/7 题完整；真实索引前去重 0.8000/11；DD 0.8000/11；SN 0.8250/12。这里的两个数分别为平均 R@5 和完整题数。没有把未运行结果填成 0 或当成成功。

D 的 Pre-index 与 DD 在20题上的R@5逐题相同；与SN相比有1题较差、19题相同。因此本批不支持索引前去重比结果去重提供更多完整证据。Get Carter 的 Stephen Kay：Original第8、Pre-index第6、DD第6、SN第5。C 的 Jerry Paris：历史第384、新建对照第383、Pre-index第8、DD第383、SN第5529；确实避免SN式严重退化，但仍未进入Top-5。A/B无可核验复制，Pre-index与新建对照完全相同。

图规模与重建成本：
| corpus | method | passages | active_entities | active_facts | nodes | edges | index_seconds | index_bytes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A_clean | fresh_original | 6119 | 49947 | 64385 | 56066 | 859157 | 39.1469 | 2013576781 |
| A_clean | preindex | 6119 | 49947 | 64385 | 56066 | 859157 | 39.1469 | 2013576781 |
| B_random | fresh_original | 6179 | 50351 | 64925 | 56530 | 869898 | 37.1502 | 2030390968 |
| B_random | preindex | 6179 | 50351 | 64925 | 56530 | 869898 | 37.1502 | 2030390968 |
| C_different_name | fresh_original | 6179 | 49986 | 64474 | 56165 | 860676 | 34.6575 | 2016787589 |
| C_different_name | preindex | 6123 | 49966 | 64414 | 56089 | 859746 | 33.1542 | 2014448717 |
| D_identity | fresh_original | 6179 | 49989 | 64549 | 56168 | 860501 | 33.0410 | 2018061254 |
| D_identity | preindex | 6139 | 49985 | 64512 | 56124 | 860073 | 33.2390 | 2016666890 |

实体支持度变化：
| corpus | changed_entities | before_support_total | after_support_total |
| --- | --- | --- | --- |
| C_different_name | 196 | 1486 | 958 |
| D_identity | 178 | 1833 | 1484 |

共有节点 raw reset 变化（按所有题汇总；L1 为未归一化权重变化，不是 PPR 贡献变化）：
| corpus | kind | changed_entries | l1_total | removed_mass_total |
| --- | --- | --- | --- | --- |
| A_clean | entity | 0 | 0.0000 | 0.0000 |
| A_clean | passage | 0 | 0.0000 | 0.0000 |
| B_random | entity | 0 | 0.0000 | 0.0000 |
| B_random | passage | 0 | 0.0000 | 0.0000 |
| C_different_name | entity | 3 | 0.5592 | 0.0000 |
| C_different_name | passage | 814 | 1.186e-06 | 12.6719 |
| D_identity | entity | 37 | 7.7018 | 0.0000 |
| D_identity | passage | 12507 | 0.2061 | 10.0932 |

拓扑和边权核验：
```json
{
  "A_clean": {
    "nodes_removed": 0,
    "nodes_added": 0,
    "undirected_pair_deltas": {
      "phrase_phrase": {
        "removed": 0,
        "added": 0,
        "common_weights_changed_gt_1e_8": 0
      },
      "passage_link": {
        "removed": 0,
        "added": 0,
        "common_weights_changed_gt_1e_8": 0
      }
    },
    "note": "Phrase pairs include fact and synonym stages, which may overwrite each other in legacy core; not labelled pure synonym edges."
  },
  "B_random": {
    "nodes_removed": 0,
    "nodes_added": 0,
    "undirected_pair_deltas": {
      "phrase_phrase": {
        "removed": 0,
        "added": 0,
        "common_weights_changed_gt_1e_8": 0
      },
      "passage_link": {
        "removed": 0,
        "added": 0,
        "common_weights_changed_gt_1e_8": 0
      }
    },
    "note": "Phrase pairs include fact and synonym stages, which may overwrite each other in legacy core; not labelled pure synonym edges."
  },
  "C_different_name": {
    "nodes_removed": 76,
    "nodes_added": 0,
    "undirected_pair_deltas": {
      "phrase_phrase": {
        "removed": 234,
        "added": 20,
        "common_weights_changed_gt_1e_8": 175
      },
      "passage_link": {
        "removed": 528,
        "added": 0,
        "common_weights_changed_gt_1e_8": 0
      }
    },
    "note": "Sum parallel edge weights per unordered pair. Phrase pairs include fact and synonym stages, which may overwrite each other in legacy core; not labelled pure synonym edges."
  },
  "D_identity": {
    "nodes_removed": 44,
    "nodes_added": 0,
    "undirected_pair_deltas": {
      "phrase_phrase": {
        "removed": 54,
        "added": 5,
        "common_weights_changed_gt_1e_8": 159
      },
      "passage_link": {
        "removed": 349,
        "added": 0,
        "common_weights_changed_gt_1e_8": 0
      }
    },
    "note": "Sum parallel edge weights per unordered pair. Phrase pairs include fact and synonym stages, which may overwrite each other in legacy core; not labelled pure synonym edges."
  }
}
```

额外诊断 `preindex_counterfactuals.csv` 交换新旧图和共有节点 reset，未匹配节点置零并记录丢失质量。这是分析副本的混合干预，**不是原生检索**；删除文档、改变支持度、候选事实及归一化有交互，不能仅凭总指标把各因素分解成独立百分比。

| corpus | method | recall5 | complete5 |
| --- | --- | --- | --- |
| C_different_name | new_graph_original_shared_reset | 0.7875 | 11 |
| C_different_name | original_graph_new_shared_reset | 0.8000 | 11 |
| D_identity | new_graph_original_shared_reset | 0.8000 | 11 |
| D_identity | original_graph_new_shared_reset | 0.7750 | 10 |

## 3. 固定原生 Top-20 的比较

所有选择方法的候选均为历史 Original 原生 Top-20，最大输出 5 篇。SN 仅以其已有 PPR 分数重排这同一池；MMR 使用既有 lambda=0.5。未插入 gold，没有从 Pre-index/SN 的新候选池补证据。

| corpus | method | n | recall5 | complete5 | requirement_coverage | verified_complete | duplicate_occupancy | identity_unknown_checks | selection_seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A_clean | original | 20 | 0.8000 | 11 | 0.3875 | 1 | 0.0000 | 5 | 7.330e-07 |
| A_clean | dd | 20 | 0.8000 | 11 | 0.3875 | 1 | 0.0000 | 5 | 1.367e-05 |
| A_clean | sn | 20 | 0.8000 | 11 | 0.3875 | 1 | 0.0000 | 5 | 0.0007 |
| A_clean | mmr | 20 | 0.6375 | 5 | 0.2750 | 0 | 0.0000 | 3 | 0.0020 |
| A_clean | qcs | 20 | 0.8875 | 15 | 0.4500 | 4 | 0.0000 | 8 | 0.0266 |
| B_random | original | 20 | 0.8000 | 11 | 0.3875 | 1 | 0.0000 | 6 | 8.136e-07 |
| B_random | dd | 20 | 0.8000 | 11 | 0.3875 | 1 | 0.0000 | 6 | 1.457e-05 |
| B_random | sn | 20 | 0.8000 | 11 | 0.3875 | 1 | 0.0000 | 6 | 0.0007 |
| B_random | mmr | 20 | 0.6375 | 5 | 0.2750 | 0 | 0.0000 | 3 | 0.0017 |
| B_random | qcs | 20 | 0.8875 | 15 | 0.4500 | 4 | 0.0000 | 8 | 0.0266 |
| C_different_name | original | 20 | 0.8125 | 12 | 0.3875 | 1 | 0.0000 | 6 | 8.399e-07 |
| C_different_name | dd | 20 | 0.8125 | 12 | 0.3875 | 1 | 0.0000 | 6 | 1.545e-05 |
| C_different_name | sn | 20 | 0.8125 | 12 | 0.3875 | 1 | 0.0000 | 6 | 0.0007 |
| C_different_name | mmr | 20 | 0.6500 | 6 | 0.2750 | 0 | 0.0000 | 3 | 0.0017 |
| C_different_name | qcs | 20 | 0.9000 | 15 | 0.4375 | 3 | 0.0000 | 8 | 0.0261 |
| D_identity | original | 20 | 0.6625 | 7 | 0.3125 | 0 | 1.6000 | 25 | 5.935e-07 |
| D_identity | dd | 20 | 0.8000 | 11 | 0.3875 | 1 | 0.0000 | 14 | 1.350e-05 |
| D_identity | sn | 20 | 0.8250 | 12 | 0.3875 | 1 | 0.3000 | 12 | 0.0007 |
| D_identity | mmr | 20 | 0.6125 | 4 | 0.2750 | 0 | 0.2500 | 12 | 0.0016 |
| D_identity | qcs | 20 | 0.8875 | 15 | 0.4500 | 4 | 0.0000 | 15 | 0.0249 |

候选上限：
| corpus | n | gold_recall20 | complete20 | candidate_missing | max_possible_recall5 |
| --- | --- | --- | --- | --- | --- |
| A_clean | 20 | 0.9125 | 16 | 4 | 0.9125 |
| B_random | 20 | 0.9125 | 16 | 4 | 0.9125 |
| C_different_name | 20 | 0.9250 | 16 | 4 | 0.9250 |
| D_identity | 20 | 0.9125 | 16 | 4 | 0.9125 |

每组均有 4 题 gold 不全在候选中，任何固定池选择器都不能恢复这些原始证据。完整 gold@5 与验证完整关系链是不同指标：QCS 在 Clean/D 均有 15 题 gold 完整，但规则判定需求完整只有 4 题。True 仅表示文字中有主体/客体依据且已有 OpenIE 满足规则，不是独立事实审计。

独立的端到端历史比较（允许各自候选）：
| corpus | method | n | recall5 | complete5 |
| --- | --- | --- | --- | --- |
| A_clean | original | 20 | 0.8000 | 11 |
| A_clean | dd | 20 | 0.8000 | 11 |
| A_clean | sn | 20 | 0.8000 | 11 |
| B_random | original | 20 | 0.8000 | 11 |
| B_random | dd | 20 | 0.8000 | 11 |
| B_random | sn | 20 | 0.8000 | 11 |
| C_different_name | original | 20 | 0.8125 | 12 |
| C_different_name | dd | 20 | 0.8125 | 12 |
| C_different_name | sn | 20 | 0.8125 | 12 |
| D_identity | original | 20 | 0.6625 | 7 |
| D_identity | dd | 20 | 0.8000 | 11 |
| D_identity | sn | 20 | 0.8250 | 12 |

不能把端到端表与 fixed 表混用。逐问题、worst gold 截断状态、未知身份、关系、来源重复占位、时延及选择数见 `selection_results.csv`；所有 1600 条候选核验与 witness 路径见 `candidate_evidence_validation.jsonl`。

## 4. 消融、正常损害与开发案例

| corpus | method | recall5 | complete5 | requirement_coverage | verified_complete | identity_false_checks |
| --- | --- | --- | --- | --- | --- | --- |
| A_clean | qcs | 0.8875 | 15 | 0.4500 | 4 | 0 |
| A_clean | qcs_no_identity | 0.8500 | 13 | 0.4375 | 3 | 17 |
| A_clean | qcs_no_relation | 0.8125 | 11 | 0.4000 | 1 | 1 |
| A_clean | qcs_no_binding | 0.8125 | 11 | 0.4000 | 1 | 0 |
| B_random | qcs | 0.8875 | 15 | 0.4500 | 4 | 0 |
| B_random | qcs_no_identity | 0.8500 | 13 | 0.4375 | 3 | 17 |
| B_random | qcs_no_relation | 0.8125 | 11 | 0.4000 | 1 | 1 |
| B_random | qcs_no_binding | 0.8125 | 11 | 0.4000 | 1 | 0 |
| C_different_name | qcs | 0.9000 | 15 | 0.4375 | 3 | 0 |
| C_different_name | qcs_no_identity | 0.8625 | 14 | 0.4375 | 3 | 18 |
| C_different_name | qcs_no_relation | 0.8375 | 12 | 0.4000 | 1 | 1 |
| C_different_name | qcs_no_binding | 0.8375 | 12 | 0.4000 | 1 | 0 |
| D_identity | qcs | 0.8875 | 15 | 0.4500 | 4 | 0 |
| D_identity | qcs_no_identity | 0.8375 | 13 | 0.4250 | 3 | 25 |
| D_identity | qcs_no_relation | 0.8125 | 11 | 0.4000 | 1 | 1 |
| D_identity | qcs_no_binding | 0.8375 | 12 | 0.4250 | 2 | 0 |

消融选择之后仍用相同完整验证器评估；no_relation 是名称出现即可匹配关系，no_binding 放开第二跳主体，no_identity 不检查身份限定。它们仅是机制消融，不是建议部署的检索器。差值体现整个贪心流程的交互，不能解释为每个模块独立贡献。

| corpus | qcs_vs | improved | harmed | unchanged | recall_delta | complete_delta |
| --- | --- | --- | --- | --- | --- | --- |
| A_clean | original | 5 | 1 | 14 | 0.0875 | 4 |
| A_clean | dd | 5 | 1 | 14 | 0.0875 | 4 |
| A_clean | sn | 5 | 1 | 14 | 0.0875 | 4 |
| B_random | original | 5 | 1 | 14 | 0.0875 | 4 |
| B_random | dd | 5 | 1 | 14 | 0.0875 | 4 |
| B_random | sn | 5 | 1 | 14 | 0.0875 | 4 |
| C_different_name | original | 5 | 1 | 14 | 0.0875 | 3 |
| C_different_name | dd | 5 | 1 | 14 | 0.0875 | 3 |
| C_different_name | sn | 5 | 1 | 14 | 0.0875 | 3 |
| D_identity | original | 10 | 1 | 9 | 0.2250 | 8 |
| D_identity | dd | 5 | 1 | 14 | 0.0875 | 4 |
| D_identity | sn | 4 | 1 | 15 | 0.0625 | 3 |

**Get Carter：** QCS 最终选到 Stephen Kay，但该文档以 PPR filler 身份进入。第一跳得到 Stephen Kay，原始 OpenIE 的第二跳主体却为 Stephen T. Kay；严格名称绑定不自动合并二者，需求覆盖只有 1/2。因此可证明最终 gold 覆盖改善，不能声称已验证完整 Director→Country 链。去掉身份或关系约束的开发消融退回 1/2 gold 覆盖。

**The Collector：** QCS 和 DD 都恢复两篇 gold，Collector 的 2002/2004 年份冲突可由标题和正文核验。但是 Gulîstan 的既有 OpenIE 记录的是共同制片方、拍摄地与导演，没有本规则可直接验证的作品所属国家关系。该文档以 filler 保留，需求覆盖只有 1/2；这不是已验证完整国家比较，也没有超过 DD 的案例级收益。

**Jerry Paris：** Jerry Paris 原文不在 Original Top-20，QCS 不可能找回。其余 3/4 gold 可以选中，仍不完整；不得将该部分改善称为 Jerry 修复。SN 原文排名退化与 Pre-index 的实际名次见本表。

**David Pigot（正常证据反例）：** 出生 1929 年的 David Pigot 是查询根实体；出生 1900 年的同名父亲是合法的中间证据。规则将后者与根身份比较后标 False，且现有抽取/别名规则不能建立完整父亲关系，于是 filler 阶段错误排除这篇原始第 2 名 gold。Original/DD/SN 的 R@5=1，QCS=0.5；移除身份约束的消融恢复 1。身份 False 计数减少并不意味着真实可靠性提高：当前身份规则缺乏关系角色作用域。

尤其不能把 identity_false=0 当作可靠性保证：David Pigot 的父亲是所需的另一身份，而不是应被排除的干扰对象。当前 root 身份过滤与多跳角色作用域不一致，是具体的错误拒绝反例。所有四组都保留这题；不在本轮看过 gold 后修补专用规则。

完整 Top-20 表、PPR、各约束判定、变量 witness、选择轨迹与 pre-index gold 排名见 [case_studies.md](case_studies.md)。

## 5. 文本预算与成本

| method | budget | recall | complete | mean_tokens | mean_docs |
| --- | --- | --- | --- | --- | --- |
| dd | 512 | 0.5750 | 4 | 404.2000 | 3.5500 |
| dd | 1024 | 0.7750 | 10 | 670.6000 | 4.4500 |
| dd | 2048 | 0.8000 | 11 | 828.9000 | 5.0000 |
| mmr | 512 | 0.5000 | 1 | 435.6000 | 3.6000 |
| mmr | 1024 | 0.5875 | 3 | 666.4500 | 4.5500 |
| mmr | 2048 | 0.6125 | 4 | 908.2500 | 4.9500 |
| original | 512 | 0.4875 | 3 | 428.0000 | 4.0500 |
| original | 1024 | 0.6375 | 6 | 598.0500 | 4.6500 |
| original | 2048 | 0.6625 | 7 | 648.2500 | 5.0000 |
| qcs | 512 | 0.7000 | 8 | 414.1000 | 3.4000 |
| qcs | 1024 | 0.8625 | 14 | 679.2500 | 4.6500 |
| qcs | 2048 | 0.8875 | 15 | 830.7000 | 4.9500 |
| sn | 512 | 0.6375 | 6 | 415.8500 | 3.4500 |
| sn | 1024 | 0.7750 | 10 | 678.3000 | 4.3000 |
| sn | 2048 | 0.8250 | 12 | 920.3500 | 5.0000 |

Token 为本地 NV tokenizer 精确编码标题、正文与双换行，无 Prompt/查询/答案/特殊 token，也不是生成模型计费；按方法输出顺序装入最多 5 篇，过长则跳过，不重新检索或按 gold 截断。全语料结果另存 `token_budget_comparison.csv`。

QCS 选择及内部重复核验耗时均值 26.07 ms，P95 45.16 ms。这里不含磁盘载入、原生模型检索、SN 的已有 PPR。额外候选核验时延单列在 CSV，模型/索引成本不能混进“零成本重排”。未测全进程峰值 RAM，不将数组大小冒充总内存。

## 6. Q1–Q10 与证据强度

**Q1｜Pre-index 比 DD/SN 恢复更多完整证据吗？— 实验直接证明（限本批）。** D 下分别为 11/11/12 题，R@5 为 0.8000/0.8000/0.8250。应按真实差异判断，不能用 DD 冒充 Pre-index。逐题胜负与不同 K 见 CSV，不能仅凭平均值宣称一般优越性。

**Q2｜改善只来自占位吗？— 实验直接证明结构/支持度/reset 同时改变；主要原因的比例仍证据不足。** C 删除 56、D 删除 40 个 Passage，同时实体、事实、边和支持度都重新计算，变化量见上述审计。真正 Pre-index 与 DD 的差异及交换图/reset 的诊断说明不应将二者视作同一干预，但没有证明单一因素对所有题占主导。

**Q3｜简单 Pre-index 已足够吗？— 实验直接证明：不能解决全部现有多跳缺失。** D 仍有 9 题不完整。它是否优于更简单 DD 应由 Q1 判断；没有理由据此继续添加经验双种子权重。四组结果与 Jerry 的原始 ID 排名保留，不能只报告改善题。

**Q4｜固定候选 QCS 有额外覆盖吗？— 实验直接证明开发集内有；泛化仅有支持而未验证。** D 的 R@5=0.8875、15 题完整，DD 为0.8000、11题；Clean 为0.8875/15，相比0.8000/11有平均收益。收益发生在完全相同 Top-20，但包含规则过滤后 PPR filler 的效果，并非所有恢复项都经过关系验证。

**Q5｜身份/关系/绑定的贡献？— 有实验支持但尚未充分验证。** D 完整 QCS 为15题，移除身份/关系/绑定分别13/11/12；Clean分别13/11/11。消融有交互且规则不完备；身份检查还能误拒父亲证据。不能把这组数字当成经过校准的模块可靠性。

**Q6｜Get Carter/Collector 能解决吗？— 实验直接证明 gold@5 可恢复；完整语义核验未通过。** Carter最终gold完整但第二跳别名未绑定；Collector第二部作品国别关系未从OpenIE核实。二者需求覆盖均仅1/2，且Collector的gold改善DD已经实现。Jerry候选缺失未修复。

**Q7｜超过 DD/MMR 的独立收益？— 实验直接证明本批有额外 gold 覆盖；GraphRAG 特异性证据不足。** 相同候选相同预算下对照成立，但该规则同样可用于普通检索候选，没有 Dense/BM25 配对或跨 GraphRAG 系统证据，本轮不能宣称图安全机制。

**Q8｜有 Clean 错误拒绝吗？— 实验直接证明。** David Pigot 父亲文档原始第2名，被根身份检查排除，R@5从1降至0.5；去身份消融恢复。四组均发生，不因均值提高而忽略。正常证据保护条件未通过。

**Q9｜开销合理吗？— 有实验支持但尚未充分验证。** 离线规则选择是毫秒级，未增加LLM调用；真正重建需原始同义KNN、模型与缓存I/O。索引秒数、磁盘字节和查询秒数均实测；并发负载、峰值内存和大库扩展性未验证。

**Q10｜足够推进 IEEE TDSC 吗？— 当前证据不足，No-Go。** 20题都是历史开发样本；还存在明确正常证据损害、部分收益仅来自filler、抽取及别名不足、国别代理非独立真值。核心缺口是具有角色作用域的可靠证据验证、可解释且可校准的拒绝/弃权、正常证据保护，以及未见数据和多系统/普通检索的严格配对。当前结果不支持将身份混淆或图特有安全漏洞作为主要因果解释。

## 7. 最终决定与材料

**只保留为普通检索改进原型；停止在当前证据上增加双种子权重或宣称可信 GraphRAG 安全机制。** 简单去重是强基线，QCS仍有本批额外收益，故不是“去重已经解决一切”；但明确的正常证据误拒使本轮可靠性 Go 条件不成立。不扩大实验规模寻找正面结果，也不把该失败看作不存在检索问题。

已保存成功、失败、未验证项和初版静态问题；没有 QA/答案 EM 替代机制证明。脚本与独立入口见 [README.md](README.md)，输入保护与结果不变量见 [validation.json](validation.json)，精确缓存/重建缺口见 [preindex_dedup_audit.json](preindex_dedup_audit.json)。原始源码、Corpus、历史索引及结果散列由 validation 复核，最终是否通过以该文件为准。
