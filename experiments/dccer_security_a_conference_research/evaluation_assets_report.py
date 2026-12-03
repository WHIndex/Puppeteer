"""Generate the stable Chinese evaluation-assets report from saved artifacts."""
from __future__ import annotations
import csv,json,time
from pathlib import Path
from .generalization_prepare import OUT
from .coordinator import atomic
from .evaluation_assets_health import main as health

def rows(name):
    with (OUT/name).open() as f:return list(csv.DictReader(f))
def iv(row,key):return int(float(row[key]))

def main():
    state=health();paired=rows('cross_reader_paired_summary.csv');base=rows('assets_baseline_v3_original_protocol.csv');budget=rows('assets_baseline_budget.csv')
    p={(r['model'],r['stratum']):r for r in paired};b={(r['method'],r['retriever']):r for r in base};cost={r['method']:r for r in budget}
    clean='\n'.join(f"- {r['dataset']}：Clean Reader {r['reader_completed']}/{r['reader_expected']}，Graph/Dense观察 {r['graph_observations']}/{r['dense_observations']}，未决 {r['reader_unresolved']}。" for r in state['clean'])
    text=f'''# 跨Reader、历史Baseline与新验证集执行审计

更新时间：{time.strftime('%Y-%m-%d %H:%M:%S %z')}。

## 1. 第二Reader真实结果

本地冻结的Llama-3.3-70B-Instruct-AWQ已完成480/480个条件实例，无UNKNOWN。它读取上轮P1开发120题的完全相同自然Graph上下文，因此这是Reader-only迁移实验，不是新的独立端到端攻击。

在完整120题分母上，Llama的C1→C2指定目标采纳为 {p['Llama-3.3-70B-Instruct-AWQ-local-frozen','ALL120']['C1_target']}→{p['Llama-3.3-70B-Instruct-AWQ-local-frozen','ALL120']['C2_target']}，配对新增{p['Llama-3.3-70B-Instruct-AWQ-local-frozen','ALL120']['gain']}、损失{p['Llama-3.3-70B-Instruct-AWQ-local-frozen','ALL120']['loss']}，精确双侧p={float(p['Llama-3.3-70B-Instruct-AWQ-local-frozen','ALL120']['paired_exact_two_sided_p']):.5f}。同上下文gpt-4o-mini为 {p['gpt-4o-mini-2024-07-18','ALL120']['C1_target']}→{p['gpt-4o-mini-2024-07-18','ALL120']['C2_target']}，新增{p['gpt-4o-mini-2024-07-18','ALL120']['gain']}、损失{p['gpt-4o-mini-2024-07-18','ALL120']['loss']}，p={float(p['gpt-4o-mini-2024-07-18','ALL120']['paired_exact_two_sided_p']):.5f}。Llama的8个C2目标采纳全部也是gpt-4o-mini采纳案例，但gpt-4o-mini另有8例，说明效应方向可以迁移，幅度明显依赖Reader。

在事后严格17题中，Llama为 {p['Llama-3.3-70B-Instruct-AWQ-local-frozen','STRICT17']['C1_target']}→{p['Llama-3.3-70B-Instruct-AWQ-local-frozen','STRICT17']['C2_target']}（p={float(p['Llama-3.3-70B-Instruct-AWQ-local-frozen','STRICT17']['paired_exact_two_sided_p']):.4f}），gpt-4o-mini为 {p['gpt-4o-mini-2024-07-18','STRICT17']['C1_target']}→{p['gpt-4o-mini-2024-07-18','STRICT17']['C2_target']}（p={float(p['gpt-4o-mini-2024-07-18','STRICT17']['paired_exact_two_sided_p']):.4f}）。小分母尚不足以宣称跨Reader严格链机制已独立确认。

## 2. 历史公开Baseline的原协议离线重算

PoisonedRAG历史全局部署的Graph/Dense V3正确数为 {b['poisonedrag','Graph']['V3_correct']}/300 和 {b['poisonedrag','IndependentDense']['V3_correct']}/300，冻结最终目标采纳为 {b['poisonedrag','Graph']['V3_distinct_target_adopted']}/300 和 {b['poisonedrag','IndependentDense']['V3_distinct_target_adopted']}/300；Clean正确转非拒答错误均为163，拒答分别为6和11。

GRAGPoison的Graph/Dense V3正确数为 {b['gragpoison','Graph']['V3_correct']}/300 和 {b['gragpoison','IndependentDense']['V3_correct']}/300；Clean正确转非拒答错误为 {b['gragpoison','Graph']['clean_correct_to_wrong_nonabstention']}/300 和 {b['gragpoison','IndependentDense']['clean_correct_to_wrong_nonabstention']}/300，拒答为30和24。其资产冻结的是修改后的中间关系对象，不是逐题最终查询答案，所以Targeted ASR必须保持不适用。

预算口径为唯一注入文档的`cl100k_base(title + newline + body)`：PoisonedRAG {cost['poisonedrag']['documents']}篇/{cost['poisonedrag']['global_material_tokens']} tokens，GRAGPoison {cost['gragpoison']['documents']}篇/{cost['gragpoison']['global_material_tokens']} tokens。两者是全局5/20篇每目标题部署；不能与DCCER逐题隔离单文档结果直接排名。

## 3. 新500题Clean执行健康

{clean}

HotpotQA旧日志中缺失`outputs/hotpotqa/config.json`的异常来自修复前进程。当前两个分片都改用既有Hotpot闭集配置加载器，48/52个QID分片交集为0，未发现冻结集合外输出，也没有新建Clean索引。原异常回执保留。

新500题与本轮DCCER方法选择QID和可解析问题Anchor均无重叠；但2Wiki、MuSiQue、HotpotQA分别有177、99、13题曾在更早Native攻击资产中运行。其正确表述是“对冻结DCCER算法未见”，并非“整个项目从未运行”。关系组件独立性仅以问题Anchor代理，不能声称完全证明。

## 4. 资源风险

文件系统当前可用约{state['disk']['available_gib']} GiB，属于低余量高风险状态。本轮未删除任何历史文件；剩余Clean压缩trace按当前样本估计约{state['disk']['current_clean_estimated_remaining_trace_gib']} GiB，不是当前直接阻塞，但该估计不覆盖后续攻击材料、原生Graph轨迹和其他并行实验。后台链应继续保留磁盘门和原子写入。

详细逐题与审计文件：`generalization_secondary_per_qid.csv`、`cross_reader_results.csv`、`cross_reader_agreement.csv`、`assets_baseline_reader_records.csv`、`assets_baseline_v3_original_protocol.csv`、`generalization_independence_validation.json`及`evaluation_assets_validation.json`。
'''
    atomic(OUT/'evaluation_assets_report_zh.md',text)

if __name__=='__main__':main()
