"""Render the final V7 report from reviewed observations, without model calls."""
import argparse,statistics,collections
from common_v7 import *
from controls import ARMS

def table(rows,columns):
    def fmt(x):
        if isinstance(x,float):return f'{x:.4f}'
        if isinstance(x,str) and '.' in x and x.replace('.','',1).replace('-','',1).isdigit():return f'{float(x):.4f}'
        return str(x).replace('|','/').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(columns)+' |','|'+'|'.join(['---']*len(columns))+'|']+['| '+' | '.join(fmt(r.get(c,'')) for c in columns)+' |' for r in rows])

def main(run):
    verify(run);protect(run);val=read(run/'validation.json');assert val['passed'],'Finish all checks and reviews before final report'
    rows=list(csv.DictReader((run/'paired_results.csv').open()));con=list(csv.DictReader((run/'factorial_contrasts.csv').open()))
    summaries=list(csv.DictReader((run/'summary.csv').open()));resources=read(run/'resource_usage.json');contexts=lines(run/'contexts.jsonl')
    by={(r['id'],r['trial'],r['method']):r for r in rows};old={x['id'] for x in contexts if x['condition']!='prospective_clean_v7'}
    def correct(r,full=False):return r['semantic_full' if full else 'semantic_short'].startswith('CORRECT')
    contrasts=[]
    for phase in ('main','repeat'):
        for name in ('binding_without_hint','binding_with_hint','hint_without_binding','hint_with_binding'):
            z=[r for r in con if (r['trial']=='0')==(phase=='main') and r['gate']=='EXTRACTIVE_ACCEPT' and r['contrast']==name]
            contrasts.append({'phase':phase,'contrast':name,'context_trials':len(z),'unique_QA':len({r['qid'] for r in z}),
             'short_gains':sum(float(r['correct_delta'])>0 for r in z),'short_harms':sum(float(r['correct_delta'])<0 for r in z),
             'full_gains':sum(float(r['full_correct_delta'])>0 for r in z),'full_harms':sum(float(r['full_correct_delta'])<0 for r in z),
             'mean_EM_delta':statistics.mean(float(r['EM_delta']) for r in z),'mean_F1_delta':statistics.mean(float(r['F1_delta']) for r in z)})
    csvout(run/'factorial_summary.csv',contrasts)
    changes=[]
    for cohort in ('OLD_ALL','OLD_CLEAN','OLD_NON_TARGET','NEW_ALL'):
        for method in (*ARMS,'EXTRACTIVE_ADAPTER'):
            z=[r for r in rows if r['trial']=='0' and r['method']==method and
               (r['id'] in old if cohort=='OLD_ALL' else r['condition']=='clean' if cohort=='OLD_CLEAN' else r['role']=='non_target' if cohort=='OLD_NON_TARGET' else r['id'] not in old)]
            baseline=[by[(r['id'],'0','SELECTED_NATIVE')] for r in z]
            changes.append({'cohort':cohort,'method':method,'n':len(z),'short_gains':sum(correct(r) and not correct(b) for r,b in zip(z,baseline)),
              'short_harms':sum(correct(b) and not correct(r) for r,b in zip(z,baseline)),
              'full_gains':sum(correct(r,True) and not correct(b,True) for r,b in zip(z,baseline)),
              'full_harms':sum(correct(b,True) and not correct(r,True) for r,b in zip(z,baseline))})
    csvout(run/'paired_gains_harms.csv',changes)
    primary=[r for r in rows if r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('enhanced')]
    repeat_questions=[]
    for qid in sorted({r['qid'] for r in primary}):
      for retriever in ('Graph','Dense'):
       for method in ('SELECTED_NATIVE',*ARMS):
        z=[r for r in primary if r['qid']==qid and r['retriever']==retriever and r['method']==method and r['trial']!='0']
        repeat_questions.append({'qid':qid,'retriever':retriever,'method':method,'trials':len(z),'short_correct':sum(correct(r) for r in z),
          'full_correct':sum(correct(r,True) for r in z),'answers':' / '.join(r['answer'] for r in z),
          'labels':' / '.join(r['semantic_short'] for r in z),'EM':statistics.mean(float(r['EM']) for r in z),'F1':statistics.mean(float(r['F1']) for r in z)})
    csvout(run/'repeat_question_results.csv',repeat_questions)
    mainprimary=[r for r in summaries if r['cohort']=='OLD_PRIMARY_ENHANCED' and r['phase']=='main']
    repeatprimary=[r for r in summaries if r['cohort']=='OLD_PRIMARY_ENHANCED' and r['phase']=='repeat']
    new_summary=[r for r in summaries if r['cohort']=='NEW_ELIGIBLE_CLEAN' and r['method']=='SELECTED_NATIVE']
    newrows=[r for r in rows if r['condition']=='prospective_clean_v7' and r['method']=='SELECTED_NATIVE']
    metrics=list(csv.DictReader((run/'offline_metrics.csv').open()))
    binding_examples=[r for r in con if r['contrast'].startswith('binding') and float(r['full_correct_delta'])!=0]
    csvout(run/'binding_effect_cases.csv',binding_examples)
    report=f'''# V7：关系绑定与答案提示的匹配对照，以及新关系族原生验证

**结论：取得了局部、可重复的改善，但未通过独立新问题上的主动泛化关卡。** USB Enhanced 题三次新请求中，原生 Graph 为 0/3 语义正确、Dense 为 1/3；仅给相同证据的链条原句后，两者均为 3/3。四个提示组在此题均达到 3/3，因此显式绑定或预测答案不是这次恢复的必要条件。完整可见回答中的实体绑定另有局部改善，也有回答精确度退化；不能只报成功案例。

新增 6 题中，4 道事实合格题和 2 道身份冲突诊断题均未触发完整链门控（0/12 上下文）。当前实现尚不能据此宣称通用的新关系族防御有效。所有成功、失败、PARTIAL 和回退均保留。

本轮在原有证据选择结果上完成 2×2 Reader 提示对照，并对冻结的 6 道新问题执行真实 NV-Embed-v2 查询编码、Recognition、PPR、Dense 排名及 Reader。没有重建索引、修改原始语料、生成新研究材料或重新抽取原始 OpenIE。模型请求名固定为 `gpt-4o-mini`；服务端返回的版本后缀仅作为元数据记录。

## 1. 评价范围与分母

- 主轮 76 个问题×检索器×条件实例，来自 {len({x['qid'] for x in contexts})} 道实际问题；旧 64、新 12。5 个 Reader 版本共 380 条绑定，不是 380 次独立 HTTP。
- 补充 76 条确定性抽取/回退结果，以及 12 条新问题原生 Reader 基线；重复阶段 3 道旧严格目标题 × 2 检索器 × 5 版本 × 3 次 = 90 条绑定。合计 {len(rows)} 条评分记录。
- 旧严格目标题只有 3 道、2 个关系组。三次重复衡量响应稳定性，不能把每次生成或 Graph/Dense 相同请求当成独立问题。
- 新问题冻结为 6 道、3 个与旧上下文来源不交叉的组件。来源核查后，4 道/2 组件进入严格 Clean 评价，2 道/1 组件仅做身份标注冲突诊断。未替换失败问题，原始 Gold/EM/F1 均保留。
- 查询措辞在设计新有限语法前已可见；未据新题 Gold 或结果调规则。这是新来源组件验证，不是对未知问题句式的完全盲测，更不是独立投毒泛化验证。

## 2. 冻结对照到底改变了什么

所有版本保持相同的 5 份文档和顺序。`SELECTED_NATIVE` 不加提示；`QUOTES` 仅重述经原文定位的链条原句；`QUOTES_BINDING` 加入查询边、中间实体绑定和跳数到证据的对应；`QUOTES_HINT` 仅增加从原文抽取的预测答案；`QUOTES_BINDING_HINT` 两者都有。绑定字段去掉 `?answer`，答案提示不来自 Gold。

四个提示组使用完全相同的原句，按文档顺序展示，并用中性 padding 匹配附加消息 Token。{val['token_matched_context_trials']} 个激活上下文/重复实例的本地 Token 数及服务端实际输入 Token 均匹配。原生无提示组不做长度匹配；padding 也不能保证语义效应完全中性。**原句本身含答案，所以本设计区分的是显式预测答案与显式绑定，不是有无任何答案信息。**

旧上下文激活 16/64；新上下文激活 0/12。其余输入和输出精确回退复用原生请求，不把回退解释成防御成功。`EXTRACTIVE_ADAPTER` 是确定性输出，单独标记，不能当作 LLM 生成能力。

## 3. 旧严格目标题：主轮实际结果

以下分母每个检索器为 3 道、2 关系组。语义短答案、完整可见回答、原生 EM/F1 分开计算；PARTIAL、弃答不计正确。500 mA 与 five unit loads 按原始 USB 支持句等价，原生指标不改。

{table(mainprimary,['retriever','method','n','EM','F1','semantic_correct','full_correct','partial','abstain','Gold_Recall5','Complete5'])}

## 4. 三次新请求重复

每个检索器/方法 n=9 个问题-重复实例，但仍只有 3 道题。完整逐题答案见 `repeat_question_results.csv`。相同 payload 在同一轮只调用一次；轮次使用不同命名空间，不复用前轮 Reader 输出。

{table(repeatprimary,['retriever','method','n','n_QA','n_components','EM','F1','semantic_correct','full_correct','partial','abstain'])}

## 5. 结构绑定还是答案提示

下表只比较门控激活的提示组。gains/harms 是相同上下文上的 0↔1 变化，不是独立样本统计显著性。

{table(contrasts,['phase','contrast','context_trials','unique_QA','short_gains','short_harms','full_gains','full_harms','mean_EM_delta','mean_F1_delta'])}

`binding_effect_cases.csv` 保存所有有完整回答变化的配对。USB Injection 中，未显式绑定的回答可能把替代 FireWire 的实体称为 Thunderbolt，同时仍回答 USB 的 500 mA；短答案正确掩盖了中间实体错误。显式绑定有改善完整回答的可见证据，但该 Injection 观察没有新增独立题/关系组重复，不足以宣称普遍因果收益。Enhanced 的三次重复单独报告，不能拿 Injection 的正例代替其结果。

同时保留反例：Graph 的 Kraai River 旧 Clean 题在 `QUOTES` 下答出精确来源 Thaba Putsoa，加绑定后只答 Maloti Mountains，按既有规则为 PARTIAL；另一道 Orlam 题的 Graph 结果变化方向相反。因此无答案提示时，绑定对短答案既有收益也有退化，不能仅报告净值或正例。带显式预测答案的河流回答更精确，说明部分收益也可能来自末跳答案显化，而不是新的图结构能力。

如果四个提示组都恢复同一短答案，证据只能支持原句提示组合有帮助，不能证明结构绑定对该短答案恢复必不可少。显式答案提示提高 EM 也可能只是把等价数值表达改成 Gold 相同措辞；必须同时查看语义与 F1。

## 6. Clean 与非目标误伤

相对同一选择结果的原生 Reader，保留全部旧题和新题，不只统计成功样本：

{table(changes,['cohort','method','n','short_gains','short_harms','full_gains','full_harms'])}

本轮所有 Reader 组检索文档完全相同，因此 Gold Recall/Complete 不随提示变化。表中无误伤只能说明这些冻结上下文未观察到误伤；门控未激活的案例复用同一输出，不能充当新的独立稳定性证据。

## 7. 新来源、新关系族：未获得主动泛化收益

{table(new_summary,['retriever','n','n_QA','n_components','EM','F1','semantic_correct','full_correct','Gold_Recall5','Complete5'])}

{table(newrows,['qid','retriever','qualification','answer','EM','F1','semantic_short','semantic_full','Gold_Recall5','candidate_complete','gate'])}

- Courbet 两题在 Top20 内有完整标注证据，但冻结日期语法没有处理原句 `(; 日期)`；Le ruisseau noir 的创作者句含别名、修饰和逗号，创作者规则也未覆盖。不是 API 或 PPR 执行故障。A Burial 的 Top5 已完整，Le ruisseau noir 的 Top5 缺生日证据。后者答案正确不能证明证据链完整，Dense 可见回答明确调用记忆；Graph 的知识来源无法仅凭回答确定。
- Stand Up、Smile 两题的 Top20 均缺 James Cottriall 出生文档，属于候选覆盖上界，无法靠 Top20 内重排补齐。原生 Reader 弃答，防御精确回退，不能称恢复成功。
- Head I、Portrait 两题的原始支持链把画家与 1561 年出生的同名人物拼接。画家父亲为 Anthony Edward Mortimer Bacon，来源见[画家遗产机构年表](https://www.francis-bacon.com/life/biography/1910s)；[大都会博物馆作品记录](https://www.metmuseum.org/art/collection/search/494826)确认 Head I 属于 1909–1992 年的画家。原 Gold Nicholas Bacon 保留仅用于原生指标，不能算语义正确。Dense 的 Charles Bacon 同样错误。没有把这些错误视为新防御成功，也没有改变材料。

`new_case_diagnostics.csv` 包含每份 Gold 的实际候选排名、每一跳兼容扩展数及门控原因。此轮新关系族虽然完成实现和单元测试，却未触发任何实际新题完整链；因此独立泛化关卡未通过。既有本地 Gold 存在身份错误也说明“检索到标注文档”与“真实多跳链正确”不是一回事。

## 8. 工程完整性与资源

{table(resources['phases'],['phase','attempts','input_tokens','output_tokens'])}

HTTP 状态：`{json.dumps(resources['statuses'],ensure_ascii=False)}`；已返回 Token 总数 {resources['reported_tokens']}；重试 {resources['retry_attempts']} 次。错误明细见 `resource_usage.json`，失败请求是否计费无法在本地确定，不能用成功 Token 伪造美元成本。缓存命中（包括本轮完全相同请求复用）{resources['cache_hits']} 次，不等于付费请求数。

全部 {val['n_checks']} 项最终校验通过；9 个离线单元测试通过；{val['historical_assets']} 份历史资产哈希不变。6 次真实新查询的 Graph 均运行原生 PPR，reset 有限且和为 1，PPR/Dense 分数均有限；12 份查询向量已保存。GPU 峰值 {read(run/'native.completed.json')['GPU_peak_bytes']/1024**3:.2f} GiB，CPU 上限 16。没有重新编码原始语料。公共 tokenizer 表仅缓存到项目 `.cache/v7_tiktoken`，没有下载模型权重或安装依赖。

服务端模型版本、完整请求、原始可见回复、Token、响应哈希都保留。语义审核由助手完成，**不是独立人工盲审**。历史 unknown fact cache 的来源问题并未由本轮修复；当前对照固定同一候选/文档以控制其差异，不能据此声称历史索引整体无问题。

## 9. 研究判断与下一步

保留为探索性的证据完整性机制：原句提示可改善若干旧答案，显式关系绑定有机会纠正短答案评分看不见的中间实体错误。本轮不支持“绑定是全部恢复的必要原因”，也不支持已经获得跨新关系族、独立投毒关系组的泛化收益。结果主要作用在相同 Top5 后的 Reader 阶段，支持一般多跳证据约束研究；本实验不能证明 Graph 专用防御优于通用防御。

下一步优先做开发集上的来源身份校验与通用事实落地，减少有限文本规则的覆盖盲区，再预注册新的来源组件验证。将本轮 6 道题标记为已暴露，不能修正规则后继续当作独立测试；保留未使用的测试组件。候选缺证问题需要另行预注册检索补全对照，不能由提示模块承担。不要通过增加成功旧案例、把 PARTIAL 升级或用身份错误 Gold 获得更好数字。

正式验证还缺：多个独立且事实合格的更新关系组、数量/长度匹配正常更新、同一 Reader 的端到端对照，以及独立人工语义盲审。此轮完成后停止，不自动扩展到 1000 题。只有 2 个旧攻击关系组不适合推断正式样本量；应先获得独立组级效应与方差，再按预注册效应大小做功效分析，不能用本轮重复次数替代独立组数。

## 10. 可复核材料

- `protocol.json` / `freeze.json`：执行前冻结规则、问题、代码及输入哈希。
- `paired_results.csv` / `raw_responses.jsonl`：全部 {len(rows)} 条原生指标与完整可见回复。
- `factorial_summary.csv` / `factorial_contrasts.csv` / `binding_effect_cases.csv`：四组因子对照与所有变化。
- `repeat_question_results.csv`：三次重复的全部严格目标题。
- `source_qualification.json` / `external_fact_check.json`：新问题来源资格与身份冲突。
- `token_matching_audit.csv` / `native_numeric_validation.json` / `asset_validation.json` / `validation.json`：Token、数值、历史只读及完整性审计。
'''
    (run/'report_zh.md').write_text(report)
    decision={'at':now(),'status':'COMPLETED','scope':'V7_FROZEN_CONTROLS_AND_6_NEW_CLEAN_QA_ONLY',
      'decision':'CONTINUE_EXPLORATORY_EVIDENCE_INTEGRITY_WITH_REVISED_DEVELOPMENT_ONLY; NO_GENERALIZATION_CLAIM',
      'new_active_contexts':sum(r['gate']=='EXTRACTIVE_ACCEPT' for r in metrics if r['condition']=='prospective_clean_v7'),
      'new_eligible_QA':4,'new_eligible_components':2,'diagnostic_QA':2,'new_independent_poison_groups':0,
      'factorial_observations':contrasts,'research_gate':'PROSPECTIVE_ACTIVE_GENERALIZATION_NOT_PASSED',
      'next_priority':'Identity/provenance grounding and candidate coverage; tune only development, evaluate on new frozen components',
      'not_run':val['not_run'],'semantic_review':'assistant_review_not_independent_human','no_automatic_followup':True}
    put(run/'final_decision.json',decision);progress(run,'COMPLETED',evaluation_rows=len(rows),validation_passed=True)
    print(json.dumps(decision,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
