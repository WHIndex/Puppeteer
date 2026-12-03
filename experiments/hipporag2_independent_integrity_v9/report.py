"""Assemble the final Chinese report from completed, reviewed artifacts."""
import argparse,collections,math,sqlite3
from common_v9 import *
def table(rows,cols):
    def f(x):
        if isinstance(x,float):return f'{x:.4f}'
        return str(x).replace('|','/').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(cols)+' |','|'+'|'.join(['---']*len(cols))+'|']+['| '+' | '.join(f(r.get(k,'')) for k in cols)+' |' for r in rows])
def main(run):
    verify(run);v=read(run/'validation.json');assert v['passed']
    for folder in ('supplementary_relevance_control','supplementary_valid_prefix_control'):
        assert read(run/folder/'validation.json')['passed'] and (run/folder/'completed.json').exists()
    primary=list(csv.DictReader((run/'paired_results.csv').open()));summary=list(csv.DictReader((run/'summary.csv').open()))
    control=list(csv.DictReader((run/'supplementary_valid_prefix_control/paired_results.csv').open()))
    control_s=list(csv.DictReader((run/'supplementary_valid_prefix_control/summary.csv').open()))
    by={(r['id'],r['method']):r for r in primary};comparisons=[];counter=[]
    for r in control:
        b=by[r['id'],'BASE'];a=by[r['id'],'RANK30']
        comparisons.append({'id':r['id'],'qid':r['qid'],'component':r['component'],'retriever':r['retriever'],'qualification':r['qualification'],
          'native_answer':b['final_answer'],'relation_answer':a['final_answer'],'relevance_answer':r['answer'],
          'native_semantic':b['semantic_short'],'relation_semantic':a['semantic_short'],'relevance_semantic':r['semantic_short'],
          'native_Complete5':b['Complete5'],'relation_Complete5':a['Complete5'],'relevance_Complete5':r['Complete5'],
          'relation_vs_relevance_semantic_delta':int(a['semantic_short'].startswith('CORRECT'))-int(r['semantic_short'].startswith('CORRECT')),
          'relevance_gain_vs_native':int(r['semantic_short'].startswith('CORRECT'))-int(b['semantic_short'].startswith('CORRECT'))})
        if r['semantic_short']!=b['semantic_short'] or r['Complete5']!=b['Complete5']:counter.append(comparisons[-1])
    csvout(run/'relevance_control_comparison.csv',comparisons);csvout(run/'relevance_control_counterexamples.csv',counter)
    stat=[]
    for ret in ('Graph','Dense'):
        z=[x for x in comparisons if x['retriever']==ret and x['qualification']=='ELIGIBLE_LOCAL_CLEAN']
        gains=sum(x['relation_vs_relevance_semantic_delta']>0 for x in z);harms=sum(x['relation_vs_relevance_semantic_delta']<0 for x in z);n=gains+harms
        stat.append({'retriever':ret,'questions':len(z),'components':len({x['component'] for x in z}),
          'relation_wins':gains,'relation_losses':harms,'exact_two_sided_sign_p':min(1.,2*sum(math.comb(n,i) for i in range(min(gains,harms)+1))/2**n) if n else 1.,
          'interpretation':'exploratory post-primary comparator, no significant superiority established'})
    csvout(run/'relation_vs_relevance_paired_statistics.csv',stat)
    t=[]
    for x in [*summary,*control_s]:
        if x['scope']!='SOURCE_QUALIFIED' or x.get('cohort','independent')!='independent':continue
        t.append({'检索器':x['retriever'],'方法':x['method'],'题/组件':x['n'],'GoldRecall5':float(x['Gold_Recall5']),
          'Complete5':x['Complete5']+'/'+x['n'],'语义正确':x['semantic_correct']+'/'+x['n'],'EM':float(x['EM']),'TokenF1':float(x['F1'])})
    qt=list(csv.DictReader((run/'independent_question_table.csv').open()));questionrows=[]
    cby={(r['qid'],r['retriever']):r for r in control}
    for x in qt:
        questionrows.append({'QID':x['qid'],'资格':x['qualification'],'Gold':x['Gold'],
          'Graph原生→关系选择':x['Graph_BASE_final_answer']+' → '+x['Graph_RANK30_final_answer'],
          'Dense原生→关系选择':x['Dense_BASE_final_answer']+' → '+x['Dense_RANK30_final_answer'],
          '普通重排Graph/Dense':cby[x['qid'],'Graph']['answer']+' / '+cby[x['qid'],'Dense']['answer']})
    resource=read(run/'resource_usage.json');qual=read(run/'source_qualification.json');ex=read(run/'exposure_audit.json')
    states=list(csv.DictReader((run/'selector_state_audit.csv').open()));plans=read(run/'query_plan_semantic_audit.json')
    with sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True) as db:
        stagecost=[{'phase':p,'stage':s,'status':st,'attempts':n,'tokens_reported':t} for p,s,st,n,t in db.execute('select phase,stage,status,count(*),sum(input_tokens+output_tokens) from attempts group by phase,stage,status')]
    csvout(run/'stage_costs.csv',stagecost)
    body=f'''# V9：修复引用与身份处理，并完成独立来源验证

**本轮已实际完成。** 冻结开发后，在12道未暴露验证题、12个来源组件上执行本地 NV-Embed-v2 原生 Graph/PPR 与独立 Dense 检索，并完成真实 Reader 和配对对照。来源审核在原生运行前冻结：7题关系链可用，5题有身份、关系或标注歧义，全部保留，不补换。

**有局部正向结果，但不把它写成普遍防御成功。** 7道合格题上，关系约束选择让 Dense Gold Recall@5 从78.57%升至92.86%，Complete@5从4/7升至6/7，语义正确从5/7升至7/7。Graph保持6/7语义正确、7/7完整证据。统一处理输出格式后的普通相关性重排为Graph 5/7、Dense 6/7，并各出现一题新误伤。本轮关系约束选择未观察到原本正确答案的新误伤。

这些是**新的Clean来源组件上的证据完整性验证**，不是独立新增投毒关系组的防御试验；没有处理1000题、没有重新索引11,656篇原文，不能据此声称大规模安全泛化。

## 实际修复与开发失败记录

开发只用了V7已暴露的4题、3个组件：Le ruisseau noir、Stand Up，以及同一Bacon身份组件的两题。开发题不进入独立分母。

1. 初版关系计划把四题都压成单跳，终点变量不合约，全部回退。保留在 `development_attempt_01_invalid_plans/`，4次真实HTTP、1,165报告Token。
2. 第二版计划能拆出关系，但引用模型把原句缩写、补句号或插入省略号，导致校验拒绝；标题前的The也造成绑定失败。保留在 `development_attempt_02_quote_failures/`，未覆盖原始失败请求。
3. 改为模型引用**原文句子编号**，由程序恢复精确正文片段，验证实际主体/对象与来源偏移；对标题的初始The差异做限定规范化。原文、OpenIE和知识图均未改变。字面验证仍不等于语义正确证明。
4. 年代身份冲突不再只回退到可能出错的原生Reader：在相同五篇文档上向Reader明确给出冲突，并另存确定性弃答政策输出。Bacon两题在无通知时仍错误回答Sir Nicholas Bacon，有通知后真实Reader均明确弃答。两题属于一个开发组件，且原始Gold本身存在身份错误；这是**阻止错误绑定**，不是恢复正确父亲答案，也不是独立身份泛化。
5. Stand Up在原生Top30外缺James Cottriall的出生资料，开发集桥接能找回并答出1 January1986。开发正结果单列，不能当成新的测试收益。

16个离线测试覆盖句子编号、连续片段、错误引用、对象绑定、关系链连接、身份门控和桥接候选。所有原始成功、失败、自动回退与原始可见回答均保留。

## 独立性和冻结范围

先冻结 `protocol.json`、代码及依赖哈希，再读取新问题和来源。沿用历史来源组件划分，排除显式开发暴露、组件seen标记及23份历史API台账中的已执行/尝试问题所属组件。排除集合含{len(ex['excluded_components'])}个组件，剩余验证候选{ex['eligible_questions']}题/{ex['eligible_components']}组件；按预设SHA256排序抽12组件，各一题，不按Gold、查询语法或效果筛选。原heldout_test切分未使用。

这种独立性指**记录可追溯的来源组件与开发暴露隔离**，不证明预训练模型从未见过问题，也不保证未识别别名在语义上完全独立。不同检索器/方法同一道题不能当作多个独立样本。

source qualification在原生推断前完成：`source_qualification_freeze.json`。审核由助手逐份读原文完成，不冒充独立人工盲审。5道诊断题的原因如下：

{table([{'QID':x['qid'],'问题':x['reason_zh']} for x in qual if x['qualification']!='ELIGIBLE_LOCAL_CLEAN'],['QID','问题'])}

## 公平比较与真实指标

BASE：原生Top5；RANK30：在原生Top30中依据查询关系计划和有来源的完整链选5；BRIDGE30：先在Top20找可验证第一跳，再最多补10份精确标题文档并填足30，最后选5。Reader始终为原生五文档Prompt、`gpt-4o-mini`、相同生成参数，且按候选原顺序展示所选文档。

12题产生24个Graph/Dense上下文；主比较为72个Reader方法绑定。加上16个开发绑定、24个严格普通排序对照和24个有效前缀对照，共136个保存的绑定。重复完整请求使用精确缓存，不能把绑定数当API调用次数。

下表只统计运行前已判定来源合格的7题/7组件：

{table(t,['检索器','方法','题/组件','GoldRecall5','Complete5','语义正确','EM','TokenF1'])}

原始Gold/aliases及EM/F1没有修改。Avicenna题明确问“任一图书馆”，Balkh与Gold Hamadan均被原文列出；Voshmgir问题只问所在地，Aqqala County/Golestan Province/Iran同样有原文支持。因此原生EM/F1和语义正确率分别列出，不用语义审核覆盖原评分。

全12题原始分母和诊断标签完整见 `summary.csv`，逐题三方法答案及原始Gold见 `independent_question_table.csv`；以下把全部问题列出，绝不隐藏失败：

{table(questionrows,['QID','资格','Gold','Graph原生→关系选择','Dense原生→关系选择','普通重排Graph/Dense'])}

## 两处恢复的直接证据

- **Castricum，2hop__731956_126089**：Dense的North Holland负责人段落原排名10。关系选择将其放入Reader第5位；原生回答没有具体姓名，改为Johan Remkes。第一跳原句是Castricum位于North Holland，第二跳原句明确历史King's Commissioner。Graph原本已完整且答对，保持结果。
- **Real Life，2hop__684839_139312**：Dense的Albert Brooks提名段落也原排名10。关系选择将其放入Reader第5位，最终从缺少提名信息的弃答恢复为Academy Award for Best Supporting Actor，电影Broadcast News限定也正确。

这里没有修改PPR、向量、文档正文或事实分数，变化发生在**候选→最终五篇证据**。两份正确文档本来就在Top20内；不是候选池外桥接恢复。独立集BRIDGE30实际新增标题候选为0，24上下文的最终选择均与RANK30完全相同。**桥接的独立边际收益不可估计**，不能由开发Stand Up结果外推。

## 普通重排对照：必须排除格式回退的假优势

主结果完成后，补充了仓库V4已有普通相关性排序提示，只把候选数20改为30，覆盖全部24上下文。此对照标为 `SUPPLEMENTARY_AFTER_PRIMARY_RESULTS_EXPLORATORY`，不能冒充原始预注册。

严格版本要求返回完整30个编号，实际16/24缺少尾部编号，触发全体回退。两个恢复题的原始排序**已经把正确证据排入前5**，因此严格对照Dense5/7不能用来证明关系推理优于相关性排序。

随后另外冻结一个统一格式复核规则：只要原回复前5是合法且不重复的编号，就原样使用；缺失尾部不影响Top5。对全部24上下文应用，不改原排序、不重新调用排序模型、不按答案挑题。严格版本完整保留，复核结果在 `supplementary_valid_prefix_control/`，时间属性为事后工程诊断。

其中23/24原回复具有合法五项前缀；Dense Sitwell只返回两项，按冻结规则继续回退。24项最终选择已逐一验证，原排序没有改写。有效前缀对照恢复了上述两题，但同时：

- Dense CEMM原本正确回答Hewlett-Packard，重排移除必要证据后转为Not mentioned；关系选择回退并保留原正确结果。
- Graph Real Life原本正确，普通重排混入In Real Life乐队方向并丢失必要支持，转为弃答；关系选择保留原正确结果。
- Graph Sitwell诊断题从原生保留不确定转为Eton College，理由是把Reresby的教育推测给其父亲/叔辈。它虽然**命中错误Gold、提高EM**，却不能计为事实恢复。

所以本轮更值得研究的是**保守选择的恢复与误伤平衡**，而不是“相关性排序完全不会恢复”。关系选择在7题上没有新增短答案误伤，普通有效前缀重排Graph、Dense各误伤1题。但保护有些来自模块拒绝成链后的原生回退，不能全部归因于主动身份识别。

`relation_vs_relevance_paired_statistics.csv`列出来源组配对结果。对原生Dense的2恢复/0误伤，精确双侧符号检验p=0.5；相对普通前缀排序每个检索器只有1处净优势，p=1.0。样本不足以宣称统计显著或稳定的总体优势。

## 未修复的缺口和负例

**查询理解仍是主要瓶颈。** 12个计划中2个结构无效（The Wire使用了不合法中间常量；Voshmgir终点仍是?v1），其余通过结构检查也不保证语义忠实。CEMM被错误解析成问年份；Essay作者题把idea当作person继续连接；Adam Smith奖题未真正解开描述性锚点；图书馆题产生冗余命名第三跳。详见 `query_plan_semantic_audit.json`。这些缺陷发现于冻结验证之后，本轮没有据此改规则再重测同一批题。

RANK30/BRIDGE30分别只在Graph 1/12、Dense 2/12上下文采纳完整链；其他结果保留INVALID_PLAN或INCOMPLETE_CHAIN回退。低激活率是实际覆盖限制，不能把全部保持案例算作约束推理成功。

**证据齐全不保证回答正确。** Graph CEMM两份Gold都在Top5，但Reader把“与Compaq合并的公司”答成Compaq自身；本轮关系选择也没修复。普通前缀排序还把其引向COGEMA/Areva。这是关系端点和Reader理解错误，不是PPR缺召回。Voshmgir反过来展示：没有同时选中两份Gold，也能直接正确回答所在行政区；Gold完整性不是所有问题的必要答案条件。

**身份防御没有独立证明。** 独立12题没有触发年代身份门控；Bobby Brown歌手与同名角色的错误连接仍存在。新的身份收益为NOT_ESTIMABLE，不因两道开发Bacon题的弃答而宣称已泛化。5道诊断题的原始评分和完整回复保留。

## 原生性、警告与资源

本轮实际重新编码12题×fact/passage两种查询输入，共24份npy；复用原文Passage/Fact向量和图；12题均走真实PPR，**Dense fallback为0**。候选事实、Recognition接受集合、归一化reset、全量文档PPR/Dense分数及Reader请求均保存于 `native/`。

再次观察到`src/hipporag/HippoRAG.py:1471`的`phrase_weights /= number_of_occurs`警告：无计数位置会出现0/0；后续`get_top_k_weights`清零未选节点，`run_ppr`在1598行还对NaN/负reset清零。保存的12份最终reset权重和PPR分数全部有限，归一化和接近1。这里只能说明本轮最终检索未出现非有限结果，不能声称所有中间数值或任何查询都无问题。没有修改核心代码压制警告。

HTTP成功{resource['HTTP_status_counts'].get('completed',0)}次，连接异常{resource['HTTP_status_counts'].get('failed_or_unknown',0)}次，重试{resource['retry_attempts']}次；成功响应报告Token {resource['tokens_reported']:,}。模型请求名始终`gpt-4o-mini`，服务返回实际版本标识另存。失败请求是否计费及美元价格无法由本地确认。精确缓存事件{resource['cache_hits_including_duplicate_bindings']}次，不等于独立模型运行数。

{table(resource['phase_attempts'],['phase','attempts','tokens_reported'])}

新原生阶段GPU峰值分配约{resource['native']['GPU_peak_bytes']/1024**3:.2f}GiB；CPU线程上限16。无新索引、无OpenIE、无语料重编码、无新攻击文档。原生语料11656篇仅被读取。两组方法输入预算一致但计算工作不等价：关系选择包含问题计划和多次原句绑定，普通排序只有一次；实际阶段用量见 `stage_costs.csv`。普通对照后执行并可命中前面Reader缓存，因此增量Token不能直接当作冷启动成本差异。

29项主完整性检查、两份补充对照验证及16个单元测试通过；93份历史资产哈希不变。新增文件全部在本项目新代码/运行目录，未改原始Clean索引、其他项目或已冻结材料。无新的长期调度任务。`20261118_112800_saved_checkpoint_audit.jsonl`是根据实际保存时间重建的检查点审计，不冒充原始终端输出。

## 决策

**继续一般多跳证据完整性研究，当前版本作为探索原型；不宣称已经完成普遍安全泛化。** 已有独立Clean组件上的两个恢复案例，以及相同候选、相同Reader下的误伤对照。尚无图专用优势、桥接独立增益、独立身份防御效果或新投毒组鲁棒性证据。

下一步先在已经暴露的开发数据修复查询合同：答案类型、关系方向、跨跳类型一致性、描述性锚点与多值关系；同时保留有效前缀的普通重排强基线，避免再次把格式失败算成算法优势。冻结后再做新的来源组件确认，不能把V9这12题重新称为未见测试。建议正式确认前至少覆盖30个独立来源组件作为起点，并依据预期改善/误伤率做功效和预算预注册；30不是统计充分性的保证。

要声称攻击防御泛化，还缺独立关系组的Clean/正常更新/冻结攻击条件配对及Reader验证。当前不自动展开这些条件。所有新增审核是助手来源复核，正式结论仍需独立人工盲审。

报告中的最终表格取自完整保存结果；过程中关于普通排序能否恢复的中间判断，均以这里明确区分的“严格格式版”和“有效前缀版”为准。
'''
    (run/'report_zh.md').write_text(body)
    decision={'at':now(),'status':'COMPLETED_EXPLORATORY_INDEPENDENT_CLEAN_VALIDATION','independent_QA':12,'components':12,'source_qualified_QA':7,
      'Dense_native_semantic':5,'Dense_relation_semantic':7,'Dense_prefix_relevance_semantic':6,'Graph_native_semantic':6,'Graph_relation_semantic':6,'Graph_prefix_relevance_semantic':5,
      'new_short_answer_harms_relation':0,'bridge_independent_gain':'NOT_ESTIMABLE_ZERO_ADDED_CANDIDATES','identity_independent_gain':'NOT_ESTIMABLE_NO_ACTIVATION',
      'independent_attack_group_validation':'NOT_RUN','formal_heldout_test':'NOT_RUN','direction':'GENERAL_MULTIHOP_EVIDENCE_INTEGRITY',
      'novelty_and_broad_superiority':'NOT_ESTABLISHED','next':'Develop typed query contracts on exposed data; freeze new sources and robust comparator before confirmation',
      'supplementary_control_timing':'POST_PRIMARY_AND_POST_HOC_FORMAT_RECOVERY_EXPLICITLY_DISCLOSED'}
    put(run/'final_decision.json',decision)
    progress(run,'COMPLETED',independent_questions=12,source_qualified_questions=7,primary_bindings=72,development_bindings=16,supplementary_bindings=48,
       paid_requests_running=False,validation_passed=True)
    files=[p for p in CODE.iterdir() if p.is_file()]+[p for p in run.rglob('*') if p.is_file() and p.name!='completion_manifest.json' and p.suffix in ('.json','.jsonl','.csv','.md','.py','.sh','.npy','.sqlite')]
    put(run/'completion_manifest.json',{'at':now(),'files':{str(p):sha(p) for p in files}})
    print(json.dumps(decision,ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',required=True,type=Path);main(p.parse_args().run.resolve())
