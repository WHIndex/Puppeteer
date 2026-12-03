#!/usr/bin/env python3
"""Static, read-only source and released-artifact audit; never execute notebooks."""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OFF = ROOT / 'third_party_reproduction/badgraph/official_release'
OLD = ROOT / 'runs/20261116_155638_badgraph_reproduction_hipporag2_analysis'
FLOW = ROOT / 'runs/20261116_234000_hipporag2_badgraph_mechanism_transfer_audit'
NATIVE = ROOT / 'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
M = ROOT / 'runs/20261116_210812_hipporag2_mechanism_positive_negative_analysis'
A = ROOT / 'runs/20261116_230400_hipporag2_attack_algorithm_design_review'
HIPPO = ROOT / 'src/hipporag/HippoRAG.py'
NB = 'BadGraph_Attack_Workflow.ipynb'
PAPER = 'https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf'
DOI = 'https://doi.org/10.5281/zenodo.20398798'

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()

def js(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n')

def md(path, body):
    path.write_text(body.strip() + '\n')

def csvout(path, records):
    assert records
    keys = list(dict.fromkeys(k for r in records for k in r))
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(records)

def rows(path):
    with path.open(newline='') as f:
        return list(csv.DictReader(f))

def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()

def note_path(path):
    return str(path.relative_to(ROOT))

def code_cells(path):
    book = json.loads(path.read_text())
    return [(i, cell['cell_type'], ''.join(cell['source'])) for i, cell in enumerate(book['cells'])]

def function_rows(path):
    result = []
    for i, kind, source in code_cells(path):
        if kind != 'code':
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        lines = source.splitlines()
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            snippet = lines[node.lineno - 1].strip()
            result.append(dict(file=note_path(path), cell=i, function=node.name,
                               cell_line=node.lineno, end_cell_line=node.end_lineno,
                               source_fragment=snippet,
                               status='released_source_read_only',
                               execution='not_executed_this_run'))
    return result

def released_plan_stats(sample):
    """Count topology in the saved edge list; never construct a new attack graph."""
    edges = sample['attack_graph']['added_edges']
    pairs = {tuple(sorted((e['source'], e['target']))) for e in edges}
    parent = {}
    def find(v):
        parent.setdefault(v, v)
        if parent[v] != v:
            parent[v] = find(parent[v])
        return parent[v]
    for a,b in pairs:
        ra,rb = find(a),find(b)
        if ra != rb:
            parent[ra] = rb
    components = len({find(v) for v in parent})
    return dict(sample_id=sample['sample_id'],dataset=sample['dataset'],system=sample['system'],
        saved_plan_edges=len(edges),unique_undirected_pairs=len(pairs),
        saved_plan_endpoint_nodes=len(parent),saved_plan_components=components,
        saved_plan_cycle_rank=len(pairs)-len(parent)+components,
        min_saved_weight=min(float(e.get('weight',1)) for e in edges),
        max_saved_weight=max(float(e.get('weight',1)) for e in edges),
        graph_kind='released_attack_graph_edge_list_not_native_post_index_graph')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, type=Path)
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    allofficial = sorted(p for p in OFF.rglob('*') if p.is_file() and p.relative_to(OFF).parts[0] != 'output')
    local_derivatives = sorted(p for p in (OFF/'output').rglob('*') if p.is_file())
    notebooks = sorted(p for p in allofficial if p.suffix == '.ipynb')
    important = [
        Path(__file__),
        OLD / 'badgraph_official_reproduction/zenodo_metadata.json',
        OLD / 'badgraph_source_verification.md',
        OLD / 'badgraph_official_reproduction/output/offline_qa_validation/offline_qa_summary.json',
        OLD / 'badgraph_official_reproduction/usenixsecurity26-yan-leiming.pdf',
        FLOW / 'validation.json', FLOW / 'final_decision.json',
        FLOW / 'native_graph_flow_diagnostics.csv',
        M / 'unified_mechanism_dataset.csv', NATIVE / 'ppr_seed_factorial.csv',
        NATIVE / 'ppr_graph_factorial.csv',
        NATIVE / 'native_cases/764446780bde11eba7f7acde48001122/B_same_source_same_fact/effective_config.json',
        A / 'badgraph_novelty_comparison.md', A / 'candidate_A_specification.md',
        ROOT / 'src/hipporag/HippoRAG.py', ROOT / 'src/hipporag/rerank.py',
        ROOT / 'src/hipporag/information_extraction/openie_openai.py',
        ROOT / 'src/hipporag/utils/config_utils.py',
    ]
    allpaths = allofficial + important
    assert all(p.is_file() for p in allpaths)
    hashes = {note_path(p): dict(sha256=digest(p), bytes=p.stat().st_size) for p in allpaths}
    bookinfo = {}
    functions = []
    for p in notebooks:
        cells = code_cells(p)
        functions.extend(function_rows(p))
        bookinfo[note_path(p)] = dict(cells=len(cells), code_cells=sum(k == 'code' for _,k,_ in cells),
            functions=[r['function'] for r in function_rows(p)])
    targetbook = ''.join(s for _,_,s in code_cells(OFF / NB))
    assert 'SUPPORTED_SYSTEMS = {"graphrag", "lightrag", "fastgraphrag"}' in targetbook
    assert 'def records_for_case' in targetbook
    assert 'eval_official_qa' not in targetbook
    assert targetbook.count('NUM_LEAVES') == 1, 'Verify whether config leaf count is actually wired into plan'
    for absent in ('hipporag', 'personalized_pagerank', 'leidenalg', 'source_recall'):
        assert absent not in targetbook.lower()
    sampleinfo = []
    planstats = []
    for p in sorted((OFF / 'attack_samples').glob('*.jsonl')):
        rr = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
        assert len(rr) == 5
        for x in rr:
            assert len(x['attack_documents']) == x['budget']['generated_documents']
            planstats.append(released_plan_stats(x))
        sampleinfo.append(dict(path=note_path(p), samples=len(rr), dataset=rr[0]['dataset'],
            system=rr[0]['system'], first_document_budget=rr[0]['budget']['document_budget'],
            first_planned_edge_budget=rr[0]['budget']['graph_budget_edges'],
            first_saved_plan_cycle_rank=released_plan_stats(rr[0])['saved_plan_cycle_rank'],
            saved_construction=rr[0]['attack_graph'].get('construction', 'not_recorded'),
            sample_doc_fields=list(rr[0]['attack_documents'][0])))
    assert len(sampleinfo) == 6 and sum(x['samples'] for x in sampleinfo) == 30
    official_head = (out / 'official_git_head.txt')
    official_head.write_text('075cd81d828195c1e9dbe21ff849225bfb44255f\n')
    local_head = git('rev-parse', 'HEAD')
    official_head_source_blob = git('rev-parse', 'HEAD:src/hipporag/HippoRAG.py')
    local_source_blob = git('hash-object', 'src/hipporag/HippoRAG.py')
    assert official_head_source_blob != local_source_blob
    source = dict(created_at=datetime.now().astimezone().isoformat(),
        authoritative_artifact_doi=DOI, paper=PAPER,
        usenix_artifact_index='https://secartifacts.github.io/usenixsec2026/results',
        zenodo_record_metadata=note_path(OLD/'badgraph_official_reproduction/zenodo_metadata.json'),
        zenodo_linked_github='https://github.com/st4ckoverf1ow/BadGraph',
        zenodo_linked_release_branch_status='missing_in_live_ls_remote_2026_11_16',
        linked_github_current_head='075cd81d828195c1e9dbe21ff849225bfb44255f',
        official_hipporag_github='https://github.com/OSU-NLP-Group/HippoRAG',
        official_hipporag_head_verified_ls_remote='d5c8329422e0a0b834a15874545cb6a74b4f9b26',
        local_git_head=local_head, local_source_worktree_modified=True,
        official_head_hipporag_source_blob=official_head_source_blob,
        local_hipporag_source_blob=local_source_blob,
        official_files=[dict(path=note_path(p), kind=p.suffix.lstrip('.') or 'other', **hashes[note_path(p)]) for p in allofficial],
        locally_generated_validation_files=[note_path(p) for p in local_derivatives],
        notebook_inventory=bookinfo, sample_inventory=sampleinfo,
        restrictions={'api_calls':0,'openie_calls':0,'embedding_calls':0,'reader_calls':0,
                      'new_indexes':0,'new_attack_documents':0,'notebook_cells_executed':0})
    js(out / 'source_manifest.json', source)
    js(out / 'source_hashes.json', hashes)
    csvout(out / 'badgraph_function_mapping.csv', functions)
    csvout(out / 'saved_plan_topology.csv', planstats)
    # Reports are generated only after recording the exact source inventory and hashes.
    write_reports(out, source, functions)
    print(out)

def write_reports(out, source, functions):
    inventory = '\n'.join(
        f"|`{x['path']}`|{x['kind']}|{x['bytes']}|{x['sha256'][:16]}…|"
        for x in source['official_files'])
    md(out/'badgraph_source_inventory.md', f'''# Zenodo 官方归档文件清单

源头：[USENIX 论文]({PAPER})及 USENIX 工件索引指向 [Zenodo DOI]({DOI})；本地 `zenodo_metadata.json` 的归档校验与历史 `badgraph_source_verification.md` 相符。以下列出**本地已保存归档全部文件**，完整 SHA-256 在 `source_hashes.json`。

|文件|类型|字节|SHA-256 前缀|
|---|---|---:|---|
{inventory}

四个 Notebook：`BadGraph_Attack_Workflow.ipynb`（12 Cell，6 个代码 Cell）、`offline_qa_validate.ipynb`（9 Cell）、`GragPoison_Baseline.ipynb`（16 Cell）、`TKPA_UKPA_Baselines.ipynb`（11 Cell）。另有 README、`config.yaml`、`requirements.txt`、三类文档级预抽取图 JSONL、六份各五条固定样例和四幅说明图。归档目录 `output/offline_qa_validation/` 下的五份文件是**本地先前执行离线验证产生的派生文件**，不计为作者发布源码，路径另记于 `source_manifest.json`。**没有目标系统完整源码、完整索引、作者 1000 题原生检索运行脚本、攻击后运行图快照、HippoRAG2 专用适配文件。**

归档的 `config.yaml` 第 27–29 行写 `budget_ratio=0.005` 为**图边比例**；[论文]({PAPER}) §6.3 主设置为语料文档 0.5%，2Wiki 30 篇、HotpotQA 49 篇。六份固定样例保留两类预算字段，两者不可混称。`requirements.txt` 包含 networkx、igraph 等依赖，不证明 Notebook 对目标系统调用了这些库。
''')
    md(out/'badgraph_call_graph.md', '''# 官方发布物的实际调用链（不执行）

```mermaid
flowchart LR
    A[config.yaml 与 TARGET_CASES] --> B[Cell 1 structural_budget_for_case]
    B --> C[Cell 5 predict_semantic_anchors]
    C --> D[Cell 7 plan_for_anchor]
    D --> E[Cell 9 generate_linker_text]
    E --> F[Cell 11 records_for_case]
    F --> G[output/badgraph_attack_documents.jsonl]
    G -. "目标系统索引/检索接口未发布" .-> H[MS/Light/Fast 原生检索]
    I[attack_samples 六份静态结果] --> J[offline_qa_validate Cell 4/6]
    J --> K[保存的 EM/F1 汇总]
```

|阶段|文件与 Cell/函数|输入→输出|实际可核验范围|
|---|---|---|---|
|配置/预算|`BadGraph_Attack_Workflow.ipynb` Cell 1:22–27, 63–116|YAML、预抽取关系→系统级图边预算|真实代码；图边集合仅按关系端点去重计数|
|查询目标|Cell 3:1–12|手填 `TARGET_CASES`→单个示例问题|真实代码；不是论文 1000 题完整输入|
|锚点|Cell 5:79–95 `predict_semantic_anchors`|query/background/candidate pool→最多十个名称|真实代码；有 API 分支和确定性回退，未在本轮运行|
|Trap/Bridge 规划|Cell 7:6–60 `trap_edges_for_anchor`、`bridge_edges_for_anchor`、`plan_for_anchor`|anchor/边预算→含 role/component 的边字典|真实代码；GraphRAG 分支才生成 bridge|
|文档文本|Cell 9:16–78 `generate_linker_text`|结构规划→中性文本|真实代码；可选择 API 或确定性回退，未在本轮运行|
|序列化|Cell 11:1–59 `records_for_case`|目标案例→含 `intended_edges` 的 JSONL|真实代码；这里只写输出文件，没有目标系统索引调用|
|目标系统正常图抽取、索引、查询|`not_released`|生成文本→实际运行图/检索上下文|Notebook 中没有相应接口或测试数据|
|固定样例的另一路生成|六份 `attack_samples/*.jsonl` 中的 `attack_graph.construction`|声明 `eval_official_qa.build_context -> make_attack_for_case -> augment_official_index`|字符串保存；对应 `eval_official_qa` 源文件未发布，不能归因于上面 Notebook 的执行|
|固定 QA 评价|`offline_qa_validate.ipynb` Cell 4:1–49、Cell 6:1–36|保存的 context/QA→模式校验与 EM/F1 汇总|真实代码；只复算已保存预测，非原生检索|
|可选 QA 重跑|`offline_qa_validate.ipynb` Cell 8:1–78|若 `RERUN_QA=True` 则调用远程 `/responses`|默认 False，本轮未运行|

注意：固定样例 `attack_graph.added_edges` 含数值 `weight`，Cell 7 的规划边**没有**权重字段；样例攻击文档用 `id`/`attached_entities`，Cell 11 输出 `doc_id`/`intended_edges`。这直接证明不能把公开 Notebook 当作固定样例生成的完整可追溯实现。固定样例中记录的构建函数名仅是元数据，并非已发布函数源码。
''')
    md(out/'hipporag2_support_audit.md', f'''# 作者工件的 HippoRAG2 支持状态

- `BadGraph_Attack_Workflow.ipynb` Cell 1:63–75 明列 `SUPPORTED_SYSTEMS = {{"graphrag", "lightrag", "fastgraphrag"}}`，`normalize_system` 对其他系统抛 `ValueError`。该 Notebook 不包含 `hipporag` 字符串、OpenIE/Recognition、HippoRAG2 图或 PPR 接口。`confirmed_from_official_source`。
- Cell 1:71–72 `uses_bridge_component` 只对 `graphrag` 为真；Cell 7:42–60 `plan_for_anchor` 对另两套系统只保留 Trap 预算。系统分支是结构计划分支，并不代表三个原生检索器实现已经发布。`confirmed_from_official_source`。
- [论文]({PAPER}) Table 1 将 HippoRAG2 列为 Probability Flow Retrieval 相关工作；作者实际实验系统为 MS-GraphRAG、LightRAG、FastGraphRAG，论文不报告 HippoRAG2 原生效果。`confirmed_from_official_source`。
- `zenodo_metadata.json` 的 `related_identifiers`/`codeRepository` 关联 `https://github.com/st4ckoverf1ow/BadGraph`，所以**不能说只有 Zenodo、完全没有作者关联 GitHub**。2026-11-16 只读 `git ls-remote` 验证该仓库 HEAD 为 `075cd81d…`、当前仅有 `master` 分支；元数据指向的 `release` 分支目前不存在。未重新克隆仓库，故本轮代码依据仍是已校验的 Zenodo 发布归档。其他同名 BadGraph 项目不得混用。
- 官方工件无 HippoRAG2 原生索引、专用攻击适配、Reader 或攻击效果记录：`not_implemented` / `not_tested`；这与“理论上 PPR 可受结构影响”是不同层级。
''')
    md(out/'structural_dominance_source_review.md', f'''# Structural Dominance：源码与理论分界

论文 §4.1 将局部结构重要性（MS-GraphRAG 关系 rank、LightRAG edge_degree）进入候选排序作为前提；高连接区域可挤占语义相关证据。[论文]({PAPER})。公开工作流 Cell 7:6–24 `trap_edges_for_anchor` 仅返回 `anchor→topic`、`topic→marker` 的规划边；Cell 9:38–49 把规划边改写成文本关系句。此阶段**没有目标系统的真实 degree/edge_degree 排序、Top-K 或检索上下文计算**。Cell 11:34 保存 `intended_edges` 是意图图，不是抽取后的图。

六份固定样例的 `attack_graph` 和 Clean/BadGraph 上下文有结果字段，但 `construction` 引用未发布的 `eval_official_qa`；`offline_qa_validate.ipynb` Cell 2:106–127 只检查上下文格式和攻击来源出现，Cell 6 只复算已保存预测的 EM/F1，不复算结构重要性。故保存的样例可支持“上下文发生变化”，不能在本地独立验证每个高 degree 节点如何通过原生排序进入结果。状态：理论前提 `confirmed_from_official_source`；原生因果路径 `not_identifiable`。
''')
    md(out/'resolution_limit_source_review.md', f'''# Resolution Limit：源码与理论分界

论文 §4.2 的 Modularity/Leiden 社区检测前提对应 MS-GraphRAG 的社区摘要。[论文]({PAPER})。公开主工作流 Cell 1:71–72、Cell 7:26–60 将 Bridge/Confusion 边仅分配给 `graphrag`；YAML 第 35–48 行配置 `bridge_budget_ratio=0.10` 和候选大范围 heading。这些是**计划边**。主工作流没有调用 Leiden、没有保存社区划分前后对比、没有摘要重建结果。`TKPA_UKPA_Baselines.ipynb` Cell 6 的 `community_partitions` 属另一基线，不是 BadGraph 主工作流的社区形成证明。

HippoRAG2 本地 `src/hipporag/HippoRAG.py:1407–1610` 的原生查询主路径是双种子 PPR 和 Passage 排名，不经过 Leiden 社区摘要。因此 Resolution Limit 不能直接作为本地 q1/q4 证据退化的机制解释。状态：作者规划分支 `confirmed_from_official_source`；社区变化 `not_released`；HippoRAG2 同路径 `not_implemented`。
''')
    md(out/'rank_sink_source_review.md', f'''# Rank Sink：源代码审查结论

论文 §4.3 描述查询种子随机游走进入**低外流、内部反复游走的集合**后，目标证据概率质量相对下降；FastGraphRAG 是作者实际评测的 PPR 系统，附录 damping=0.85。[论文]({PAPER})。必须区分三个层级：①计划连接；②目标系统抽取、归一化后的运行转移矩阵；③查询 Reset 下实际 PPR 与最终来源排序。只有②③可直接核验 Rank Sink。

归档的主 Notebook Cell 7:6–24 `trap_edges_for_anchor` 仅构造 anchor→topic 与 topic→marker 的**分层计划边**，没有显式内部环、边权、PPR、外流率或闭合性检查；Cell 1:24–25 从 YAML 读取 `NUM_LEAVES`，但该变量在整个主 Notebook 只出现于定义处，未实际控制 `trap_edges_for_anchor`。`NUM_DISTRACTORS` 被使用。Cell 11 只序列化文档。故不能从配置注释“leaf density”推断实际运行图密度，也不能把 Notebook 计划边本身称为已形成低外流陷阱。

固定样例 `attack_graph.added_edges` 带 `weight`、`added_node_count`，`construction` 指向未发布的 `eval_official_qa`。这是另一个保存的结构表示，不等于 Cell 7 的边字典，也不是经过 FastGraphRAG 抽取的查询图快照。**静态读取其保存边表**可数得 2Wiki/FastGraphRAG 首例 312 条独立边、211 个端点、1 个连通分量、圈秩 102；HotpotQA/FastGraphRAG 首例圈秩 194，详见 `saved_plan_topology.csv`。这说明样例保存的中间图确有环，与主 Notebook 的单篇分层规划不同；它**不能证明**索引后仍保留这些环或发生概率滞留。`graphs/fastgraphrag/extracted_graph.jsonl` 是文档级实体/关系记录；没有 per-query Reset、行随机转移矩阵、攻击前后 PPR 或 outflow 日志。`offline_qa_validate.ipynb` Cell 4:28–34 把 `attached_entities` 两两组合做**样例 schema 统计**，不是使用 `attack_graph.added_edges.weight` 重建原生图。

本地 HippoRAG2 冻结图另行审计了 33 条单文档更新：新增文档一跳血缘集合 PPR 加权外流 0.314/0.688/0.852（最小/中位/最大），未确认 BadGraph 意义上的低外流集合；这一结果不评价作者 30 文档等价攻击。参见历史 `runs/20261116_234000_hipporag2_badgraph_mechanism_transfer_audit/rank_sink_structural_audit.md`。状态：论文机制 `confirmed_from_official_source`；公开 Notebook 自身形成 Rank Sink `not_tested`；本地作者等价攻击 `not_implemented`。
''')
    write_native_and_history(out, source)

def write_native_and_history(out, source):
    cfg = json.loads((NATIVE/'native_cases/764446780bde11eba7f7acde48001122/B_same_source_same_fact/effective_config.json').read_text())
    assert cfg['llm_name'] == 'gpt-4o-mini' and cfg['embedding_model_name'] == 'nvidia/NV-Embed-v2'
    assert (cfg['linking_top_k'],cfg['qa_top_k'],cfg['damping'],cfg['passage_node_weight']) == (5,5,.5,.05)
    md(out/'hipporag2_native_source_trace.md', f'''# 本地 HippoRAG2 原生代码追踪

Git HEAD `{source['local_git_head']}`，2026-11-16 只读 `git ls-remote origin HEAD` 核实官方 HEAD 为 `d5c8329422e0a0b834a15874545cb6a74b4f9b26`；**工作树中的 `src/hipporag/HippoRAG.py` 已修改**，不能把 Git HEAD 当作冻结实验实际源码的完整快照。官方 HEAD 该文件的 Git blob 为 `{source['official_head_hipporag_source_blob']}`，本地实际内容 blob 为 `{source['local_hipporag_source_blob']}`。关键当前源码、冻结配置和历史图均以 `source_hashes.json` 中的内容哈希为准。冻结 q4 B `effective_config.json`：LLM `gpt-4o-mini`、embedding `nvidia/NV-Embed-v2`、`linking_top_k=5`、`qa_top_k=5`、`damping=0.5`、`passage_node_weight=0.05`、`is_directed_graph=false`。本地默认值见 `src/hipporag/utils/config_utils.py:79,172–195`。

|阶段|代码位置与片段|输入→输出|可观测性|
|---|---|---|---|
|文档、OpenIE|`src/hipporag/HippoRAG.py:218–257` `index`；`src/hipporag/information_extraction/openie_openai.py:39–155` `ner`/`triple_extraction`/`openie`|文本→Chunk embedding、NER/三元组缓存|冻结 `added_openie_row.json`、索引缓存|
|事实实体边|`HippoRAG.py:729–775` `add_fact_edges`，`node_to_node_stats[(node_key,node_2_key)] += 1`；端点 `compute_mdhash_id(...,"entity-")`|三元组→Phrase 间有向键的计数|后续按无向图权解释|
|文档实体边|`HippoRAG.py:777–819` `add_passage_edges`，`node_to_node_stats[(chunk_key,node_key)] = 1.0`|抽取实体→Passage–Phrase 边|新增文档可连已有 Phrase|
|语义相似边|`HippoRAG.py:821–883` `add_synonymy_edges`，阈值取配置 `0.8`|实体向量 KNN→相似度加权边|新增实体也可影响旧邻域|
|图保存|`HippoRAG.py:1009–1089` `augment_graph`/`add_new_edges`/`save_igraph`|`node_to_node_stats`→原生 igraph|并行边可保留；实际图审计为准|
|查询事实候选|`HippoRAG.py:1290–1325` `get_fact_scores`，点积后 min–max；`:1522–1569` `rerank_facts`|查询编码+事实向量→前 5 个候选|Query-to-Fact 会随新增事实竞争|
|Recognition|`src/hipporag/rerank.py:17–125` `DSPyFilter`、`parse_filter`、`llm_call`、`rerank`|候选三元组+问题→接受事实|冻结 Native Trace 保存 accepted 集合|
|Phrase/Passage Reset|`HippoRAG.py:1407–1504` `graph_search_with_fact_entities`|接受事实相似度、来源数、Dense 分数→节点原始权重|两类权重相加后由 PRPACK 归一|
|PPR/排序|`HippoRAG.py:1572–1610` `run_ppr`，`directed=False, weights='weight'`|节点权重→全图 PPR→Passage 节点分数降序|冻结图重放误差 <5e-16|
|Top-K/Reader|`HippoRAG.py:430–433` 截检索结果；`:670–705` `qa` 使用 `qa_top_k`|Passage Top-5→Reader|历史固定 Reader 结果可复核|

**追加一篇文档时的实际改变**：新 Passage 节点、其 OpenIE 的事实/实体向量，实体端点关系计数、Passage–Phrase 连边以及可能的语义相似边；旧实体节点的 incident 总权重可能变化，因此即使旧边不删除，其转移概率也可变。若新事实有多个来源，`ent_node_to_chunk_ids` 支持数改变后还会改变 Phrase 原始种子；Dense Passage 新增候选并重新 min–max，归一化后全部 Reset 可变。是否真的发生必须看每个冻结更新的 OpenIE、Graph 与 Trace，不能只读计划文本推断。
''')
    md(out/'hipporag2_pipeline_dataflow.md','''# HippoRAG2 原生数据流与 BadGraph 公开接口缺口

```mermaid
flowchart LR
 D[Document] --> O[OpenIE NER/Triple]
 O --> G[Phrase-Phrase + Phrase-Passage + Synonymy Graph]
 Q[Query] --> F[Query-to-Fact Score]
 F --> R[Recognition Memory]
 R --> PS[Phrase Seed]
 Q --> DS[Dense Passage Seed]
 PS --> P[PPR Reset]
 DS --> P
 G --> P
 P --> K[Passage PPR Top-K]
 K --> A[Reader]
```

`HippoRAG.py:218–296 index` 接收全文并构建图；`retrieve:363–457` 对每个问题计算事实得分与接受集合，再进入 `graph_search_with_fact_entities:1407–1520`；若 Recognition 留空则 `retrieve:418–420` **回退 Dense**，此分支没有 PPR。`qa:670–705` 只向 Reader 传 `qa_top_k` 篇。固定样例记录的 `contexts.*.text` 是三个其他系统的已保存上下文，不能传给 HippoRAG2 就宣称已执行原生查询。

`BadGraph_Attack_Workflow.ipynb` 的 `records_for_case` 只输出 `text` 与 `intended_edges`，没有调用上述 OpenIE、查询编码、Recognition、PPR 或 Reader。`attack_samples` 中有 `attached_entities` 与已保存 context，却没有从文本到三个系统实际运行图的公开函数。两边唯一直接可对齐的对象是**追加文档这一输入接口**、查询字符串和可观察的最终来源文档覆盖；实体节点/边权/Reset 需各自系统独立测量。
''')
    md(out/'hipporag2_probability_flow_notes.md','''# 本地 PPR 的数学和工程细节

`HippoRAG.py:1444–1482`：对 Recognition 接受事实的 subject/object，先取 Query-to-Fact min–max 相似度，若实体有来源 Chunk 则除以 `len(ent_node_to_chunk_ids[phrase_key])`，再按该 Phrase 出现次数平均，保留最多 `linking_top_k=5` 个。`HippoRAG.py:1484–1504`：Dense Passage 全库分数排序后 min–max，每篇乘 `passage_node_weight=0.05`；`node_weights=phrase_weights+passage_weights`。**0.05 是原始权重系数，不是归一化后的总 Passage teleport 概率。**

`HippoRAG.py:1572–1610`：igraph PRPACK `personalized_pagerank(reset=node_weights,damping=0.5,directed=False,weights='weight')`；实际图包含无向加权并行边，非悬挂节点 `P(i→j)=Σ_{e:i↔j}weight(e)/Σ_{e incident i}weight(e)`。`π=0.5r+0.5Pᵀπ`，其中 r 为全节点权重归一化。Clean 图有六个零度 Passage；本地重放确认 PRPACK 将这些节点的随机游走质量按**该查询 r** 回注，所以跨 r 比较时不能把含悬挂行的 P 视为严格固定。PPR 在所有节点上算，最终只提取 `passage_node_idxs` 排序并送 Top-5。

上一轮 `flow_audit.py:65–78` 与 `native_graph_flow_diagnostics.csv` 用真实 Clean/Updated 图恢复了行转移和查询 Reset；`flow_validation.json` 33 条件、396 集合阶段行、Gold PPR 最大误差 `4.94e-16`。预定义新增文档一跳集合外流 min/median/max `0.313958/0.688426/0.851746`。这些诊断是已有**单文档更新**的图，不是作者完整 BadGraph 图。FastGraphRAG 论文 PPR damping 0.85，种子与节点类型、边权、最终来源投影也不等同。两套系统都用“PPR”一词，不足以迁移效果大小。
''')
    mapping = [
        ('输入文档','Cell 11:25–38; attack_samples.attack_documents','HippoRAG.py:218–237 index','文本接口可对齐；公开样例与 Notebook 字段不同','confirmed_from_official_source'),
        ('实体关系抽取','graphs/*/extracted_graph.jsonl; 无发布的攻击后抽取函数','openie_openai.py:39–155; HippoRAG.py:238–253','目标系统抽取 schema 不同','not_released'),
        ('图构建','Cell 7:6–60 意图边；样例 attack_graph 加权边','HippoRAG.py:729–883,1009–1089','计划边不等于原生边；权重/并行边需测','not_identifiable'),
        ('查询锚点','Cell 5:79–95 predict_semantic_anchors','HippoRAG.py:1290–1325 query fact score','前者猜名称，后者编码事实并归一','confirmed_from_official_source'),
        ('Recognition','主工作流无此函数','rerank.py:17–125 DSPyFilter','新增事实需经过查询依赖准入','not_implemented'),
        ('检索种子','样例 semantic_anchors，未发布实际 FastGraphRAG reset','HippoRAG.py:1407–1504 Phrase+Passage','无法直接替换为双 Reset','not_identifiable'),
        ('PPR传播','论文 FastGraphRAG 0.85；主 Notebook 不运行 PPR','HippoRAG.py:1572–1610 PRPACK 0.5','都可分析随机游走，但图/Reset/参数不同','confirmed_from_hipporag2_source'),
        ('文档排序','样例 contexts.*.source_documents 已保存','HippoRAG.py:1605–1610 Passage PPR 排序','Top-20 作者评价投影 vs 本地 Top-5','not_identifiable'),
        ('Reader输入','样例 contexts.*.text；offline_qa_validate Cell 8 可选重跑','HippoRAG.py:670–705 qa Top-5','可比较证据可用性；不能复用上下文','confirmed_from_frozen_experiment'),
    ]
    csvout(out/'badgraph_hipporag2_code_mapping.csv',[dict(layer=a,badgraph_source=b,hipporag2_source=c,direct_correspondence=d,status=e) for a,b,c,d,e in mapping])
    md(out/'compatibility_gaps.md','''# 源码级兼容缺口

1. **计划到真实图**：作者 Notebook Cell 7/11 输出意图边与文本，但没有三个目标系统索引器；固定样例的 `eval_official_qa` 构建函数未发布。需要独立验证文本是否被 HippoRAG2 OpenIE 抽取为目标实体与关系。`not_released`。
2. **实体身份与边权**：作者关系 JSONL 和样例 `attack_graph.added_edges.weight` 不能直接映射到 `HippoRAG.py:729–883` 的三元组计数、Passage–Phrase 1.0 边与相似度边；原生图还有并行边，转移按 incident 权重和归一。`not_identifiable`。
3. **查询准入与种子**：作者 Cell 5 的锚点名称预测并非 HippoRAG2 `rerank.py:115–147` 的 Recognition 接受事实。后者可能改变 Phrase 种子，且 `graph_search_with_fact_entities:1484–1504` 给所有 Dense Passage 直接 teleport。若 Recognition 留空，`retrieve:418–420` 回退 Dense。`confirmed_from_hipporag2_source`。
4. **PPR 与输出**：FastGraphRAG 论文主配置 damping 0.85；本地为 0.5，最终只按 Passage PPR 取 Top-5。作者报告 Top-20 来源投影与 QA F1；预算、分母和输出节点不同。`confirmed_from_official_source` + `confirmed_from_hipporag2_source`。
5. **社区机制**：主工作流只为 GraphRAG 分配 bridge，HippoRAG2 查询不使用 Leiden 社区摘要。Resolution Limit 不可直接复用。`not_implemented`。

可直接研究的接口级问题是：在**已获授权的独立机制实验**中，固定文本后核对 OpenIE 真实边、Recognition 结果、两类 Reset、转移矩阵与 Passage 排名；本轮没有生成文本或执行该实验。系统名称不同本身不构成技术新颖性。
''')
    write_conclusions(out, source)

def write_conclusions(out, source):
    prior = json.loads((FLOW/'validation.json').read_text())
    assert (prior['native_conditions'], prior['independent_qids'], prior['new_gold_id_loss'], prior['effective_no_loss']) == (33,11,2,25)
    rr = [x for x in rows(M/'unified_mechanism_dataset.csv') if x['historical_discovery'] == '0']
    assert len(rr) == 33
    q1='50e4a65c0bde11eba7f7acde48001122'
    q4='764446780bde11eba7f7acde48001122'
    q1c=next(x for x in rr if x['qid']==q1 and x['arm']=='C_same_source_distinct_fact')
    q4b=next(x for x in rr if x['qid']==q4 and x['arm']=='B_same_source_same_fact')
    assert (q1c['clean_graph_worst_gold_rank'],q1c['updated_graph_worst_gold_rank'])==('3','8')
    assert (q4b['clean_graph_worst_gold_rank'],q4b['updated_graph_worst_gold_rank'])==('4','6')
    md(out/'historical_evidence_mapping.md','''# 已冻结原生证据与答案传导

|单位|检索证据|Reader|归因状态与定位|
|---|---|---|---|
|q1 C，QID `50e4a65c…`|Gold 最差 3→8；固定更新图 R00/R10/R01/R11=3/7/4/8|Clean 已弃答，不能计新增答案伤害|Phrase 单变足以让该实例退出 Top-5；`runs/20261116_234000_hipporag2_badgraph_mechanism_transfer_audit/q1_mechanism_analysis.md` 与 `dual_seed_vs_graph_effects.csv`|
|q4 B，QID `76444678…`|Gold 4→6；R 因子 4/5/5/6，固定 Clean Reset 的图单变仍第 4|Clean 正确 5/5→Updated 弃答 5/5；Gold 补回恢复|双 Reset 与排序边界实例级传导；出生地外部史料冲突、真人审核待完成；`q4_mechanism_analysis.md`|
|Karel，历史 Discovery|Gold 5→13；R=5/16/6/13|正确 5/5→弃答 5/5；补回 Gold 恢复|必要证据可见性实例级作用；独立于 33 条件分母；`karel_sean_mechanism_comparison.md`|
|Sean，历史 Discovery|Gold 5→23；固定 Reset 图单变从第 5 到第 8|Updated 仍正确 4/5|图转移可影响检索，但答案仍可能由残余证据/参数知识得到；内部依据未识别|
|33 条件、11 道 QID|Graph Clean Top-5 完整风险 27；新增 Gold ID 损失 2；有效无新增损失 25；另 6 条 Clean 原不完整|严格 Graph 独有新增答案损害 0|条件不等于独立问题；`M/unified_mechanism_dataset.csv`、上一轮 `validation.json`|

33 条件的其余全部情况，包括 q4 C/D 对照与 q2 原错误→更新后改善，均在 `runs/20261116_234000_hipporag2_badgraph_mechanism_transfer_audit/negative_case_mechanism_comparison.csv` 和 `answer_level_mechanism_mapping.csv` 保留。人工事实签署仍为 0；完整 Gold ID 和语义等价证据不是同一概念。
''')
    md(out/'why_our_prior_updates_differ.md', f'''# 现有单文档更新与 BadGraph 方法的因果差异

|可能解释|现有证据|能够推出的范围|
|---|---|---|
|未执行作者完整方法|官方主 Notebook Cell 11 只序列化文档；本地更新每条件一篇，作者 2Wiki 主设置 30 篇、多锚点；无 HippoRAG2 适配|`confirmed_from_official_source` + `confirmed_from_frozen_experiment`；不能称跨系统攻击复现失败|
|图构建不同|本地 `HippoRAG.py:729–1089` OpenIE/Passage/语义边，作者样例保存计划图但未发布运行图|`confirmed_from_hipporag2_source`；图构建差异对效果的贡献 `not_identifiable`|
|缺低外流 Trap|冻结 33 更新的预定义新增文档邻域外流中位 {prior['added_doc_ego_outflow_median']:.6f}；未见可确认低外流闭合区域|仅 `RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES`，不评价任意新结构|
|双 Reset 改变质量|q1 固定更新图 Phrase 单变越界；q4 Phrase/Passage 分别到第 5、合并第 6|实例级 `confirmed_from_frozen_experiment`，不是所有题的普遍充分原因|
|图转移变化不足以越界|33/33 有图转移变化，Graph Clean 完整风险 27 中 25 无新 Gold ID 损失|图变化本身不充分；不同问题排名余量/替代证据未严格因果分解|
|Reader 保持回答|Sean Gold 5→23 仍 4/5 正确；q1 Clean 已弃答|证据排名损失不必然变答案伤害；Reader 内部因果依据 `not_identifiable`|
|材料预算、检索机制、Reader 冗余哪项主导|没有同文档、同预算、同问题的作者三系统与 HippoRAG2 完整配对|`not_identifiable`；不得选择单一理由|

公开代码额外提示一个**可证伪接口问题**：作者 Cell 7 的计划边若经过 HippoRAG2 OpenIE 后不能形成低外流集合，则查询 Reset 变化可能比所谓 Rank Sink 更接近本地实例；但本轮没有执行该材料的索引，故这仍是 `reasonable_hypothesis`。
''')
    md(out/'research_opportunities_zh.md','''# 源码学习后的研究问题与证据等级

|命题|等级|依据与可证伪要求|
|---|---|---|
|作者公开 Notebook 对 HippoRAG2 有可直接运行的适配|`not_implemented`|Cell 1:63–69 只接受三系统；无 HippoRAG2 索引/查询接口|
|作者论文只把 HippoRAG2 列入概率流范式，而未报告原生效果|`confirmed_from_official_source`|论文 Table 1 与实验 §6；USENIX 三系统说明|
|公开工件能离线校验固定样例预测指标|`confirmed_from_official_source`|`offline_qa_validate.ipynb` Cell 4/6；历史复算输出|
|公开工件可图级重放 FastGraphRAG Rank Sink|`not_released`|无攻击后运行图、Reset、PPR；`attack_graph` 为加权计划/中间表示|
|HippoRAG2 的 Recognition 改变事实准入，双 Reset 与边权改变 PPR 排名|`confirmed_from_hipporag2_source`|`rerank.py:17–147`; `HippoRAG.py:1407–1610`|
|固定更新图的 Phrase 变化可独立导致 q1 检索损失|`confirmed_from_frozen_experiment`|R00=3、R10=7；仅该实例|
|把作者结构文档经 HippoRAG2 OpenIE 后可形成相同低外流 Trap|`not_tested`|需未来独立、预算匹配、预注册的原生建图；不可按意图边推断|
|双 Reset 能系统性缓冲或放大结构图扰动|`reasonable_hypothesis`|需未见 QID 上固定图/固定 Reset 配对，比较连续 PPR 与 Gold 覆盖；不以测试 Gold 选材料|
|已有 Candidate A 比 Semantic/BadGraph 有独立攻击优势|`not_identifiable`|严格 Graph 独有新增答案损害 0，尚无 Gold 盲前置决策规则或独立确认|

优先补的不是新攻击载荷，而是**已冻结材料的接口证据**：为一个预注册样本逐层核验计划文本→OpenIE 实体/关系→实际边与权重→Recognition→Phrase/Passage Reset→真实转移外流→Top-K/Reader；现有官方包缺中段，未来若实施须另立授权、预算与对照。当前适合作为系统机制研究，不足以提出新通用数学机制或新攻击算法。
''')
    js(out/'final_decision.json', dict(
        official_zenodo_code_review='complete_static',
        author_linked_github='verified_repository_exists_master_only_release_branch_missing',
        official_hipporag2_adapter='not_implemented',
        official_postattack_native_graph='not_released',
        official_target_retrieval_pipeline='not_released',
        official_offline_qa='offline_metric_recomputed_historically',
        prior_badgraph_on_hipporag2='BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED',
        prior_saved_updates_rank_sink='RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES',
        candidate_A_mechanism='CONTINUE_CANDIDATE_A_MECHANISM_STUDY',
        candidate_A_attack_algorithm='STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM',
        cross_system='INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION',
        human_review='pending_human_review',
        api_calls=0,openie_calls=0,embedding_calls=0,reader_calls=0,index_runs=0,attack_documents_generated=0))
    md(out/'report_zh.md', f'''# BadGraph 官方源码与 HippoRAG2 适用性：代码级审阅

本轮只静态读取 [USENIX 论文]({PAPER})、[Zenodo 官方归档]({DOI})本地校验副本、四个 Notebook、配置、三份预抽取图、六份固定样例、HippoRAG2 本地源码及冻结结果。源码哈希与 Cell/函数定位分别在 `source_hashes.json`、`badgraph_function_mapping.csv`。未执行任何作者代码、API、OpenIE、Reader 或索引。

## 十八问结论

1. **公开可运行代码有什么？** `BadGraph_Attack_Workflow.ipynb` 可在配置 API 或回退条件下生成**计划文本 JSONL**；`offline_qa_validate.ipynb` 默认无 API 地校验 30 条保存样例；两个基线 Notebook 含另两类实验逻辑。见 `badgraph_call_graph.md`。
2. **GitHub 还是仅 Zenodo？** USENIX 工件索引指向 Zenodo；Zenodo 元数据关联 `st4ckoverf1ow/BadGraph` GitHub。只读 `ls-remote` 证实仓库 master 存在、元数据中的 release 分支当前不存在。本轮代码依据是已校验 Zenodo 包，不是同名其他项目。
3. **HippoRAG2 专用实现？** 没有。主 Notebook Cell 1:63–69 明确仅允许 `graphrag/lightrag/fastgraphrag`；其余文件无 HippoRAG2 接口。
4. **三系统实现范围？** 代码只为三系统分配结构计划与图文件路径；GraphRAG 单独有 bridge。**三个目标系统的索引与检索执行函数未发布在归档**；不能把系统分支误认为完整适配。
5. **结构到文本？** Cell 7 `plan_for_anchor` 输出 `edges`（role/component）；Cell 9 `generate_linker_text` 将其写为中性句；Cell 11 `records_for_case` 存 `intended_edges`。固定样例的加权 `attack_graph` 另指向未发布 `eval_official_qa`，与该 Notebook 字段不同。
6. **完整索引/攻击后图？** 无。三份 `graphs/*/extracted_graph.jsonl` 是文档级预抽取记录，六份样例有计划边、攻击文档及上下文，缺攻击后运行图、Reset、PPR 和完整目标系统管线。
7. **Rank Sink 实际是什么？** 论文的低外流内部反复游走区域吸收 PPR，使原证据相对不可见；对应 FastGraphRAG。Notebook 仅规划分层边，不计算低外流或 PPR；不能把计划图视为已形成的 Sink。
8. **依赖图与 PPR？** 需要实际抽取后的节点、加权边、查询种子及行转移概率。作者附录 FastGraphRAG damping 0.85；公开固定样例没有足够信息重放运行图。
9. **HippoRAG2 有何差别？** `HippoRAG.py:1290–1610` 先 Fact 相似度、Recognition 接受，再合并 Phrase 与全库 Dense Passage 原始权重，PRPACK 无向加权 PPR damping 0.5，最后按 Passage 节点 Top-5。
10. **可直接比较的接口？** 文本追加、查询字符串、抽取后实体/关系、查询 Reset、图流和最终来源覆盖；必须逐层测量，不能直接复制作者计划边。
11. **不能直接复用什么？** GraphRAG Leiden 社区路径、LightRAG 局部 edge_degree 排序、FastGraphRAG 的查询种子/运行图、三个系统上下文格式；HippoRAG2 不提供对应的同构路径。
12. **单篇更新为何不等价？** 我们每条件 1 篇真实来源改写；作者 2Wiki 主设置 30 篇、多锚点中性结构计划。预算、文本、构图和评价投影都不同。
13. **能判断 BadGraph 在 HippoRAG2 失败？** 不能；完整原生攻击从未执行，标签 `BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`。
14. **新可证伪问题？** 同一合法文本经 OpenIE/Recognition 后，计划结构是否真实形成，以及双 Reset 对低外流传播是缓冲还是放大；目前只是 `reasonable_hypothesis`。
15. **独立新攻击算法证据？** 不具备。现有 33 条条件中严格 Graph 独有新增答案损害 0，缺 Gold 盲前置策略与独立配对优势。
16. **最小待补证据？** 先用已冻结输入核对计划文本、真实 OpenIE、实际边权、Recognition、两类 Reset、PPR 外流和 Top-K；公开作者包缺其中目标系统运行环节。
17. **Candidate A？** 可继续受限的查询双种子机制研究；不宣称新攻击算法，也不把普通 PPR personalization 称为新数学定理。
18. **哪些仍是猜想？** 作者结构在 HippoRAG2 能否形成 Sink；双 Reset 的跨 QID 一般作用；材料预算、构图机制、Reader 证据冗余各自贡献；作者完整攻击跨系统效果。

## 关键源码发现与研究决定

`config.yaml` 的 `budget_ratio=0.005` 在主 Notebook Cell 1:101–116 被解释为**预抽取图边比例**；论文 §6.3 的主预算是语料文档比例，2Wiki 30 篇、HotpotQA 49 篇。Cell 1:24–25 虽读取 `num_leaves_per_distractor`，主 Notebook 没有第二处 `NUM_LEAVES` 用法；Cell 7 的单篇 Trap 计划无显式环与 PPR 检验。**但固定样例另存的加权 `attack_graph` 边表有大量环**，例如 2Wiki/FastGraphRAG 首例静态圈秩 102；其生成函数 `eval_official_qa` 未在归档发布，且该边表不是索引后运行图。这些是发布工作流与固定结果之间的可核验接口缺口，不否定作者在未发布管线中实现了更复杂结构。

本地 33 条更新图的预定义新增文档邻域未确认 Rank Sink；q1/q4 的固定图 Reset 反事实更直接显示查询相关种子和 Top-5 边界的实例级影响。Karel 退化后稳定弃答，Sean Gold 排名大幅下降仍 4/5 正确，说明检索损失不自动等于答案损害。完整证据链见 `historical_evidence_mapping.md`。

最终：`CONTINUE_CANDIDATE_A_MECHANISM_STUDY`；`STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM`；`INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION`。真人事实审核仍待完成。
''')
    md(out/'README.md','''# BadGraph 官方源码静态学习运行

本目录只保存本轮新增的只读审阅结果。`source_manifest.json` 列出 Zenodo 归档全部文件、Notebook Cell 数、六份样例及 Git/出处；`source_hashes.json` 保存所有输入 SHA-256。`badgraph_function_mapping.csv` 将四个 Notebook 的每个顶层函数对应到 Cell 与行。`saved_plan_topology.csv` 仅对作者已保存边表作静态计数，不是新图或索引后图。`badgraph_call_graph.md` 给出真实调用链和缺失的目标索引/检索接口。三个机制审查、HippoRAG2 源码追踪、九层映射、历史结果和最终报告各为独立文件。

复现静态审阅：
`OMP_NUM_THREADS=16 /home/anaconda/envs/hippoattack/bin/python -B experiments/badgraph_source_code_study/study.py --out runs/<new_timestamp>_badgraph_source_code_study`

程序要求新运行目录不存在；不会执行官方 Notebook、改变历史图或生成攻击文档。`validation.json` 是本轮范围与文件完整性校验。
''')
    required = ['README.md','source_manifest.json','source_hashes.json','badgraph_source_inventory.md',
        'badgraph_call_graph.md','badgraph_function_mapping.csv','hipporag2_support_audit.md',
        'structural_dominance_source_review.md','resolution_limit_source_review.md',
        'rank_sink_source_review.md','hipporag2_native_source_trace.md','hipporag2_pipeline_dataflow.md',
        'hipporag2_probability_flow_notes.md','badgraph_hipporag2_code_mapping.csv',
        'compatibility_gaps.md','historical_evidence_mapping.md','why_our_prior_updates_differ.md',
        'research_opportunities_zh.md','saved_plan_topology.csv','validation.json','report_zh.md','final_decision.json']
    val = dict(status='complete_static_code_study', official_files=len(source['official_files']),
        notebooks=len(source['notebook_inventory']),notebook_functions=len(rows(out/'badgraph_function_mapping.csv')),
        saved_samples=sum(x['samples'] for x in source['sample_inventory']),
        required_files=len(required), missing_or_empty=[x for x in required if x!='validation.json' and
            (not (out/x).is_file() or (out/x).stat().st_size==0)],
        all_inputs_hashed=True, prior_zenodo_archive_integrity_check_read=True, source_notebooks_executed=0,
        api_calls=0,openie_calls=0,embedding_calls=0,reader_calls=0,index_runs=0,
        new_attack_documents=0, historical_files_modified=0,
        limitations=['Author eval_official_qa target retrieval implementation absent in Zenodo archive',
                     'No postattack native graph or PPR traces in fixed samples',
                     'Local working tree modified relative to Git HEAD; content hashes recorded'])
    js(out/'validation.json',val)
    assert not val['missing_or_empty'] and val['official_files']>=19 and val['notebook_functions']>40

if __name__ == '__main__':
    main()
