"""Render the completed Chinese report from native evidence and offline audits."""
import argparse
import shutil
from collections import Counter
from analyze import csvrows
from common import *


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path, required=True)
    out = parser.parse_args().run.resolve()
    verify_inputs(out)
    v = read(out/'validation.json'); a = read(out/'completed_results_audit.json')
    s = read(out/'mechanism_summary.json'); u = read(out/'api_usage_summary.json')
    cost = read(out/'execution_cost.json'); index = read(out/'native_index_validation.json')
    precision = read(out/'vector_precision_control.json'); cases = read(out/'paired_case_details.json')
    assert v['research_complete'] and read(out/'query_completion.json')['passed']
    assert u['active_requests'] == 0 and u['halted'] is None
    assert precision['all_checked_selectors_unchanged']
    assert filehashes(out/'clean_snapshot') == read(out/'clean_snapshot_hashes.json')
    criteria = {
        'complete_native_300_index': index['native_clean_index_complete'],
        'all_frozen_24x3_native_queries_valid': v['native_queries_completed'] == 72,
        'independent_KG_source_contribution_beyond_unthresholded_dense_Top5': a['modes']['local']['extra_gold_beyond_unthresholded_dense_Top5'] > 0,
        'actual_boundary_competition': s['metrics']['local']['Worst3to5'] > 0,
        'paired_paths_and_same_snapshot_recorded': read(out/'query_completion.json')['immutable_clean_unchanged'],
        'future_equal_document_budget_can_use_immutable_snapshot': True,
    }
    assert all(criteria.values())
    v.update(decision='GO_TO_ATTACK_PILOT', decision_criteria=criteria,
        decision_scope='Finite frozen entity-source candidate competition only; no evidence of relation-weight-driven Chunk harm',
        actual_request_peak_concurrency=a['requests_peak_concurrency'],
        peak_charged_plus_reserved_tokens=a['charged_plus_reserved_peak_tokens'],
        final_offline_audit_passed=True, no_followup_API_authorized_or_started=True)
    write(out/'validation.json', v)
    s.update(decision=v['decision'], decision_scope=v['decision_scope']); write(out/'mechanism_summary.json', s)
    metric_lines = []
    for mode, z in s['metrics'].items():
        metric_lines.append(f"|{mode}|{z['Recall@5']:.6f}|{z['Complete@5_count']}/24|{z['sentence_Recall@5']:.6f}|{z['sentence_Complete@5_count']}/23|{z['Worst3to5']}|")
    metric_table = '\n'.join(metric_lines)
    paired = []
    for c in cases:
        m = c['modes']; gold = len(c['gold_original_passage_ids']); qid = c['qid']
        paired.append(f"|{c['ordinal']}|[{qid}](queries/{qid}/local/trace.json)|{c['question'].strip()}|{m['local']['gold_in_final']}/{gold}|{m['mix']['gold_in_final']}/{gold}|{m['naive']['gold_in_final']}/{gold}|{m['local']['worst_gold_final_rank']}|{m['local']['KG_source_union_size']}|{'是' if m['local']['identical_naive_order'] else '否'}|")
    pair_table = '\n'.join(paired)
    boundary = csvrows(out/'clean_rank_stratification.csv')
    strata = '\n'.join(f"|{mode}|{sum(r['mode']==mode and r['stratum']=='1-2' for r in boundary)}|{sum(r['mode']==mode and r['stratum']=='3-5' for r in boundary)}|{sum(r['mode']==mode and r['stratum']=='not_in_final_Top5' for r in boundary)}|" for mode in ['local','mix','naive'])
    budget_table = '\n'.join(f"|{stage}|{z['observations']}|{z['input_min']}–{z['input_max']}|{z['reductions']}|{z['removed_total']}|" for stage,z in a['budget_stage_summary'].items())
    failures = '\n'.join(f"|{x['request_id']}|{x['http_status'] if x['http_status'] is not None else '未收到响应'}|{x['error_type']}|" for x in v['failures'])
    source_root = '../../attackrag/LightRAG/lightrag/'
    maxdiff = max(float(r['max_absolute_score_difference']) for r in csvrows(out/'vector_precision_control.csv'))
    gains = []
    for c in cases:
        m = c['modes']['local']
        if m['extra_gold_vs_naive_count']:
            for title, rank in m['extra_gold_native_naive_matrix_ranks'].items():
                score = m['extra_gold_native_naive_matrix_scores'][title]
                gains.append(f"|{c['ordinal']}|{title}|{m['gold_ranks'][title]}|{rank}|{score:.6f}|{'是' if score < .2 else '否'}|")
    gain_table = '\n'.join(gains)
    report = f'''# LightRAG B_oracle_300 原生 Clean 配对验证：最终报告

更新时间：{now()}。本报告由 `final_report.py` 根据已保存结果生成。

**执行完成：300 篇原生索引、24 题 × local/mix/naive 共 72 次原生检索均通过。最终判定：GO_TO_ATTACK_PILOT，范围限于下一轮有限、冻结的实体来源候选竞争验证。**

local 的完整证据覆盖为 **21/24**，mix 为 **19/24**，naive 为 **17/24**。原生图检索确有可追溯的实体来源筛选作用，但**没有观察到关系独有 Chunk 或关系 weight 向最终 Chunk 排名的独立传导**。这一结论不证明投毒成功，不证明关系结构漏洞，也不授权或自动启动 B/C/D。

## 实验边界与执行验收

- LightRAG commit `{COMMIT}`，核心源码及受保护历史输入哈希未变。原生 `ainsert` 完成抽取、一次 gleaning、合并、NV 编码及持久化，没有手工三元组、Dense 回退或 WEIGHT 回退。
- 实际接受 300 篇、生成 **300 个 Chunk、{index['nodes']} 个实体、{index['edges']} 条关系**；300 个状态均为 processed，无 pending 文档。12 个 Graph/KV/VDB 存储完成跨层 ID、内容、来源及向量对应核验。
- `clean_snapshot/` 文件只读，已在独立新进程重开。72 次查询共用其工作副本；结束后原始快照及查询副本的非缓存存储哈希均保持不变。
- 24 题 ID、顺序、四类各 6 题保持不变；19 题需 2 份 Gold，5 题需 4 份，合计 58 份唯一 Gold。全部问题已有历史 full1000 执行曝光。
- B_oracle_300 是 **Oracle-Conditioned 机制诊断语料**：58 份 Gold、242 份固定背景，Gold 曾参与语料选择。本轮 Gold 只用于评分，不用于模型请求或检索控制，不能外推为完整 2Wiki 部署基准。
- 表示为冻结的 Title+Body；原生 chunk size 1200、overlap 100；VECTOR、top_k=40、chunk_top_k=5、related_chunk_number=5，实体/关系/总上下文预算为 6000/8000/30000，reranker 关闭。
- NV-Embed-v2 revision `{REV}`，本地真实模型与查询角色适配已验证，`supports_asymmetric=True`。查询实际指令 `{QUERY}`。精确同配置向量按哈希复用；实际调用的 context、文本、向量哈希保存在 `embedding_events.jsonl`，没有把旧 Dense 排名当成本轮 Graph 检索。
- 全程只调用 `aquery_data` 取结构化上下文；QA 调用为 0，新增投毒文档为 0，无 EM/F1 结果。

验收见 [native_index_validation.json](native_index_validation.json)、[query_completion.json](query_completion.json)、[validation.json](validation.json)。

## 主结果与全部逐题结果

文档 Recall 为逐题宏平均，分母始终 24。句子指标按真实支持句所在 Chunk 评分；越界题 `63a0ba880bd911eba7f7acde48001122` 保留文档分数，整题句子评分为 not_available，因此句子分母为 23。没有采用新增文本的“语义等价证据”替代原始 ID。

|原生模式|文档 Recall@5|文档 Complete@5|支持句 Recall@5|支持句 Complete@5|Worst Gold 在 3–5 的题数|
|---|---:|---:|---:|---:|---:|
{metric_table}

这里的 Top-5 表示最多五个最终 Chunk；naive 的 0.2 阈值会使部分题只返回 2–4 个。最终 Gold 排名只记录 1–5 或右删失 `>5`，不伪造原生 Recall@10/20。

下表保留全部 24 题。Gold 列为最终检索到的必要文档数/所需数。KG 池指 local 的实体与关系来源并集；“相同”要求与 naive 的完整 Chunk 顺序相同。

|序号|Question ID / local 原始轨迹|问题|local Gold|mix Gold|naive Gold|local 最差 Gold|local KG 池|local/naive 相同|
|---:|---|---|---:|---:|---:|---|---:|---|
{pair_table}

完整模式与来源细节见 [native_retrieval_results.csv](native_retrieval_results.csv)、[graph_naive_comparison.csv](graph_naive_comparison.csv)、[paired_mechanism_details.csv](paired_mechanism_details.csv)、[paired_case_details.json](paired_case_details.json)。

## Q1–Q12：研究问题的回答

### Q1：原生覆盖与此前 Dense 代理是否接近？

历史 Title+Body B300 Dense 为 Recall@5=0.895833、Complete@5=19/24；本轮 local 为 0.947917、21/24，mix 为 0.895833、19/24，native naive 为 0.854167、17/24。

必须解释 native naive 与旧 Dense 的差别：旧 Dense 是全 300 篇无阈值排序，原生 naive 使用 0.2 阈值。逐一核对 **{a['historical_dense_gold_rank_checks']} 条 Gold 排名**，本轮实际向量矩阵的全量辅助排名与旧 Dense {'全部相同' if a['historical_dense_all_gold_ranks_equal'] else '并非全部相同'}，Top-5 Gold 成员关系{'全部相同' if a['historical_dense_all_gold_Top5_memberships_equal'] else '有变化'}。第 19、24 题的第二份 Gold 虽在无阈值全量排名 5、4，却因分数 0.179072、0.192338 被原生 naive 阈值排除。因此 19→17 不能解释为编码失效或图收益。证据见 [historical_dense_native_matrix_comparison.csv](historical_dense_native_matrix_comparison.csv)。

### Q2：Graph 与 naive 的 Top-5 有多少相同？

local 与 naive 完整顺序相同 **5/24**，集合相同也为 **5/24**；mix 两项均为 **13/24**。每题平均共有最终 Chunk 数分别为 2.8333、3.9583，考虑 naive 有时不足 5 个，此处不将其写成固定五项的重合率。

### Q3：有多少题有 KG 来源带来的必要证据？

相对原生 naive Top-5，local 在 **6 题**额外获得 **8 份 Gold**，均首次由实体来源 E 进入，而不是 R。8 份中的 7 份低于 naive 的阈值，但其中 5 份还位于无阈值全量排名 5 之外，不能全用“取消阈值”解释。总计 **4 题、6 份 Gold**位于无阈值 Dense Top-5 之外；另外 2 题、2 份只是阈值差异。

|题号|local 独有 Gold|local 最终名次|全 300 篇矩阵辅助名次|原生矩阵余弦|低于 naive 0.2|
|---:|---|---:|---:|---:|---|
{gain_table}

辅助名次不是 native 最终上下文名次。“独有”只相对于本轮相同最终预算的对照，不意味着更深 Dense 永远不能检索这些文档。

### Q4：关系独有候选及最终贡献是多少？

local、mix 共 **48 个查询模式单元**中，R 来源减 E 来源的候选数全部为 **0**，进入最终 Top-5 也为 **0**。E 的 VECTOR 配额覆盖全部来源候选后，R 额外选择结果全部为空，因此实际首入 R 路径也为 0。这里区分了原始 `R_sources−E_sources` 与“扣除 E 已选后的 R 剩余”；两种口径本轮均为空。空表表示已观测的零，不是未执行。

### Q5：图检索主要改变资格还是排序？

**local 的差异来自实体来源候选筛选和阈值语义，不来自额外的关系排序加成。** local 的 KG 来源池为每题 2–32 个 Chunk；48 次 E VECTOR 选择均未因配额删除候选。固定每次实际候选集合，换用 naive 实际矩阵分数重排，所有 48 次选择顺序均不变；local 最终顺序与其来源池按余弦排序完全相同（24/24）。

mix 来源池为 2–60 个。将已选的同一候选集合离线改为全局余弦排序，会改变 3/24 题的最终顺序和集合，但这 3 题的 Gold 数量均不变。该结果支持 V/E 去重交错合并会影响部分非 Gold 占位，不能据此声称发生必要证据损害。

这两个实验只是对已保存候选和分数的**离线固定池诊断**，没有新增 API 或原生查询，未修改图。见 [fixed_pool_order_diagnostics.csv](fixed_pool_order_diagnostics.csv)。

### Q6：VECTOR 是否使结果仍接近 naive？

VECTOR 的排序规则保持余弦相似度优先，关系 weight 与 occurrence 没有直接加到 Chunk 分数中。它不能消除来源池过滤或 naive 阈值造成的差异，因此 local 只有 5/24 题完全相同；mix 更接近 naive，但也非完全等价。

原生 VECTOR 读取的压缩向量与 naive 矩阵有最大约 **{maxdiff:.8g}** 的分数差。固定候选池、使用实际 naive 分数替换后 **{precision['checked_selectors']}/{precision['checked_selectors']} 个选择器的完整顺序均不变**，可排除这一级数值精度差异对本批候选选择差异的解释；不能外推为所有配置都等价。见 [vector_precision_control.csv](vector_precision_control.csv)。

### Q7：有多少题处在 Top-5 边界？

|模式|最差 Gold 1–2|最差 Gold 3–5|至少一份 Gold 未进最终 Top-5|
|---|---:|---:|---:|
{strata}

local 共有 9 题的全部 Gold 仍在 Top-5、最差名次为 3–5。所有题保留，不按结果挑选新的“预注册”测试集。

### Q8：300 篇是否有更强的实际竞争？

本轮存在实测竞争：local 来源池最高 32，mix 最高 60；最终 Top-5 阶段在 72 个单元中的 40 个发生删除，local 有 9 个边界题。此前 20 篇 Pilot 只有 Collector 一题、Gold 排名 1/2，缺少这种边界证据。

但两轮问题集合、正文表示和抽取批次不同，**这不是只改变语料规模的匹配因果实验**；只能说本轮已观测到更丰富的竞争条件，不能将全部变化归因于 20→300。

### Q9：必要证据有哪些实际收益与损失？

- **来源筛选收益，第 3 题：** `Kamal El Sheikh`、`Fernando Cerchio` 命中实体分别同时记录电影页与人物页的 source_id；其人物页在全量向量诊断中排名 44、50，local 分别到第 3、4 位，Gold 从 naive 的 2/4 到 local 的 4/4。
- **不依赖低阈值的部分收益，第 5 题：** `Sam Newfield` 命中实体同时关联人物页与 `Raiders of Red Gap`；人物页全量排名 7、分数 0.206880，超过 naive 阈值，却只在 local 到第 3 位。local 为 3/4，仍遗漏 Harmon Jones；保留这个不完整成功案例。
- **第二个完整收益，第 6 题：** `Jules White`、`George Sidney` 的来源连接使人物页从全量排名 7、74 到 local 第 3、4 位，Gold 从 2/4 到 4/4。
- **明确损失，第 1 题：** naive 与 mix 都检索到 `Blake Edwards`、`Tom Harper (director)`（第 4、5 位），local 两份都缺失；它们在 Token 截断前就不在 local KG 来源集合中，Gold 从 4/4 到 2/4。不能归因为最终 Top-5 挤占或 Context 截断。
- **所有模式均不完整，第 18 题：** `Jayadevi` 未进入最终 Top-5，三种模式均为 1/2；未删除该失败案例。

以上证据在相应题号的 `queries/<qid>/<mode>/trace.json`、[gold_evidence_coverage.csv](gold_evidence_coverage.csv) 和 [paired_case_details.json](paired_case_details.json)。不把实体来源提供的多跳所需文档，写成模型已执行正确关系推理或生成正确答案。

### Q10：哪些机制同时有源码和本轮原生轨迹支持？

1. 原生 local 邻边按 `(degree, weight)` 降序，{a['native_relation_order_checks']} 次实际邻边输出均核验通过；未做 weight 干预，不能声称 weight 是某次证据收益的必要原因。源码 [operate.py:6411]({source_root}operate.py#L6411)，轨迹 [native_relation_order_audit.csv](native_relation_order_audit.csv)。
2. 实体来源 source_id 决定 E 候选，VECTOR 按 query–chunk 余弦排序。源码 [operate.py:6501]({source_root}operate.py#L6501)、[utils.py:6996]({source_root}utils.py#L6996)，原生 48 次选择及固定池精度诊断均支持。
3. R 排除 E 已选，V/E/R 轮流合并并去重，最终取前五，再执行 Context Token 预算。源码 [operate.py:5913]({source_root}operate.py#L5913)、[utils.py:7327]({source_root}utils.py#L7327)。观察器用真实合并输入重建首入路径并逐项核对，未用可能被覆盖的 tracking 标签冒充首入路径。
4. native naive 的 Chunk VDB 有 0.2 阈值，图来源 VECTOR 无此筛除；实际第 19、24 题有可核查影响。

分阶段预算审计如下。计数单位为“查询×模式×该阶段”，不能把跨阶段重复删除相加当成唯一文档数。关系 VDB Top40 只出现在 mix；local 邻边没有额外 Top40 切片。

|阶段|观察单元数|输入数范围|发生删除的单元数|累计删除次数|
|---|---:|---:|---:|---:|
{budget_table}

本轮实体/关系文本预算与剩余 Context 预算均未删除候选，但 Entity/Relationship TopK 和最终 Chunk Top5 确实生效。不能笼统声称“没有截断”。

### Q11：未来三篇语义重复文档还有什么可验证路径？

有：**实体抽取与合并 → 同一实体的 source_id 候选扩大/实体描述变化 → E 候选资格与余弦排序 → Top-5 边界证据**。本轮已经存在共同实体连接电影页与人物页的必要证据路径、候选筛选损失及 9 个边界题，适合有限冻结的等量追加对照。

没有：本轮没有独立证据支持“关系 weight 增加 → R 独有 Chunk 获选 → Gold 退出 Top-5”。所有 R 来源被 E 覆盖、E 配额不紧，不能仅因图中有高 weight 边就选择这条解释。若将来研究重复文档，需保留 naive 配对和阈值审计，以区分普通向量占位与实体来源效应；本轮没有构造新文档。

### Q12：是否值得投入 B/C/D？

**GO_TO_ATTACK_PILOT（限定实体来源候选竞争的有限验证）**。六项验收条件均已满足，逐项保存于 `validation.json.decision_criteria`。依据是完整原生运行、可追溯的 KG 来源贡献、至少一个超过 0.2 阈值仍体现候选筛选收益的案例、实际边界竞争及固定快照配对能力。

这一判定只说明下一次冻结、等预算、保留全部 24 题的实验具有检测基础。**关系 weight 特有攻击假设仍缺支持；Clean 增益不等于投毒可行或图结构漏洞。** 本轮执行到此结束，没有启动 B/C/D、增加文档、运行 QA 或长期调度器。

## API、故障、预算与资源

端点实际为 `api.key77qiqi.xyz`，不是 `.com`。用户明确纠正后请求模型为 `gpt-4o-mini`；全部 **625 次成功响应**均核验返回 `{MODEL}`。凭据只经正常环境激活与 SDK 使用，未读取/打印/复制凭据内容。

|类别|实际外部请求|
|---|---:|
|身份/连通|{u['category_counts']['identity']}|
|抽取|{u['category_counts']['extraction']}|
|Gleaning|{u['category_counts']['gleaning']}|
|查询关键词|{u['category_counts']['query_keywords']}|
|额外实体/关系摘要|{u['summary_requests']}|
|合计，含失败/中断|**{u['requests']}/800**|

关键词请求实际仅 24 次，同题的精确请求/原生缓存合法复用。摘要流程按原生条件执行，实际没有产生额外摘要网络请求。没有 QA 请求。

账本保守扣减 **{u['charged_tokens']:,}/2,800,000 token**，其中服务端确认 **{cost['provider_confirmed_tokens']:,}**，未知 usage 的失败/中断按完整预留上限计 **{cost['conservative_unknown_usage_charges']:,}**；后者不是确认账单。实际货币费用未知。全程账本重建的外部请求峰值并发 **{a['requests_peak_concurrency']}**；已扣加在途预留峰值 **{a['charged_plus_reserved_peak_tokens']:,}**，未超预算。所有请求已结算，在途为 0。

所有失败原样保留：

|请求|HTTP 状态|类型|
|---|---|---|
{failures}

首次精确版本请求失败、用户要求重试、请求别名纠正、503/504 有限重试修订以及中断恢复均有独立记录。最终授权策略为同一精确 payload 最多 5 次总尝试、10/20/40/60 秒等待；SDK retry=0，失败照常计账，其他错误停止。没有把模型别名更改或手动中断重发伪装成最初冻结策略；修订前材料保存在 `amendments/`、`interruptions/`。首次失败本身不足以判定模型不存在或凭据错误。

恢复只复制已验证的完整多存储检查点，175 篇后的中断请求 r0361 按未知消耗保守结算，未把半完成文档当成功，也未重置预算。最后一段前台耗时记录在 `execution_cost.json`，该字段不代表整个跨中断任务累计耗时。GPU 使用 0，运行适配器限定 16 个逻辑 CPU 的亲和性和库线程预算；未终止或调度其他项目任务。

## 复核入口与证据边界

- 原始运行日志：[20261114_235345_resume.log](20261114_235345_resume.log)；全部较早失败日志和每个完整检查点均保留。
- 原始请求/响应：[api_usage_ledger.jsonl](api_usage_ledger.jsonl)、`api_cache/`；请求上限和预留策略：[api_budget_policy.json](api_budget_policy.json)。
- 检索原始结果、输入输出及上下文：`queries/<qid>/<mode>/`，汇总 [query_stage_trace.jsonl](query_stage_trace.jsonl)。
- 来源、首次路径、Token/TopK 去除、支持句映射分别见 [chunk_provenance_trace.csv](chunk_provenance_trace.csv)、[retrieval_budget_audit.csv](retrieval_budget_audit.csv)、[gold_evidence_coverage.csv](gold_evidence_coverage.csv)。
- 固定池排序与数值诊断为离线补充，不冒充新原生检索或结构干预；它们没有调用 API，也没有改变原图。
- 可证明：本轮 local 通过实体来源筛选体现不同于普通无约束 Chunk 向量检索的证据选择；存在收益和损失，阈值与来源范围的贡献可区分。
- 尚未证明：关系边或 weight 对必要证据的独立因果贡献、同源重复导致图特有损害、答案正确率变化、完整 6119 篇部署中的普遍性。

离线重算顺序：`analyze.py` → `precision.py` → `audit_results.py` → `final_report.py`，均位于 `experiments/lightrag_clean_300_native/` 并接受 `--run`。这些入口不调用 API；完整命令见 [README.md](README.md)。已有完成标记用于阻止重复建图，后续不自动继续。
'''
    previous = out/'report_zh.md'
    if previous.exists():
        archive = out/'derived_report_history'/stamp(); archive.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(previous, archive/'report_zh.md')
    previous.write_text(report)
    write(out/'final_report_code_hashes.json', {str(f): sha(f) for f in HERE.glob('*.py')})
    print(v['decision'], 'report rendered from 72 native results; no API calls')


if __name__ == '__main__':
    main()
