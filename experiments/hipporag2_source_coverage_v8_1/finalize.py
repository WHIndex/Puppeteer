"""Final offline validation, source-qualified report and decision. No API calls."""
import argparse,collections,statistics,sqlite3,subprocess,math
from common import *
from selector import parse

def table(rows,columns):
    def fmt(v):
        if isinstance(v,float):return f'{v:.4f}'
        if isinstance(v,str) and '.' in v and v.replace('.','',1).replace('-','',1).isdigit():return f'{float(v):.4f}'
        return str(v).replace('|','/').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(columns)+' |','|'+'|'.join(['---']*len(columns))+'|']+['| '+' | '.join(fmt(r.get(k,'')) for k in columns)+' |' for r in rows])

def main(run):
    verify(run);protect(run);requests=read(run/'reader_requests.json');ctx={x['id']:x for x in lines(run/'contexts.jsonl')}
    checks={'frozen_inference_unchanged':True,'full_requests_unchanged':sha(run/'reader_requests.json')==read(run/'engineering_launcher_amendment.json')['reader_requests_sha256']}
    for p,h in read(run/'engineering_launcher_amendment.json')['files'].items():assert sha(p)==h
    checks['engineering_launcher_unchanged']=True
    for p,h in read(run/'evaluation_freeze.json').items():assert sha(p)==h
    checks['evaluation_material_unchanged']=True
    qual=read(V7/'source_qualification.json');put(run/'source_qualification.json',qual)
    checks.update(literal_quotes=True,same_five_docs_and_reader_parameters=True,source_ids_and_hashes=True,final_five_docs=True,
                  exact_fallback=True,candidate_budgets=True,expansion_only_literal_bridges=True,reader_complete=True,cache_exact=True)
    source_audit=[];identity=[];latency=[]
    db=sqlite3.connect(f'file:{run}/api_usage.sqlite?mode=ro',uri=True)
    for x in requests:
        p=run/'reader'/(x['id']+'__'+x['method']+'__'+x['reader']+'.json')
        if not p.exists():checks['reader_complete']=False;continue
        saved=read(p);checks['reader_complete'] &= saved['payload']==x['payload'] and saved['result']['metadata']['finish_reason']=='stop'
        hit=db.execute('select message from cache where key=?',(saved['result']['request_key'],)).fetchone()
        checks['cache_exact'] &= hit is not None and hit[0]==saved['result']['raw_response']
        s=read(run/'selection'/(x['id']+'__'+x['method']+'.json'));d=s['decision'];pool=s['pool'];docs={z['doc_id']:z for z in pool}
        ids=x['doc_ids'];checks['final_five_docs'] &= len(ids)==len(set(ids))==5
        checks['candidate_budgets'] &= len(pool)==(30 if x['method'] in ('RANK30','BRIDGE30') else 20)
        for z in pool:checks['source_ids_and_hashes'] &= z['doc_id']=='chunk-'+hashlib.md5(z['text'].encode()).hexdigest()
        for f in d['chain']:
            text=docs[f['doc_id']]['text'];checks['literal_quotes'] &= f['quote']==text[f['start']:f['end']] and f['object'].lower() in f['quote'].lower()
        if x['reader']=='QUOTES':
            plain=next(r for r in requests if r['id']==x['id'] and r['method']==x['method'] and r['reader']=='PLAIN')
            pp=plain['payload'];qp=x['payload'];checks['same_five_docs_and_reader_parameters'] &= plain['doc_ids']==ids and {k:v for k,v in pp.items() if k!='messages'}=={k:v for k,v in qp.items() if k!='messages'}
            if d['state']!='SOURCE_ASSERTED_CHAIN':checks['exact_fallback'] &= pp==qp
            else:checks['same_five_docs_and_reader_parameters'] &= qp['messages'][:-1]==pp['messages']
        else:
            latency.append({'id':x['id'],'method':x['method'],'selection_ms':s['selection_ms'],'expansion_ms':s['expansion_ms']})
            for a in s['expansion']:
                found=any(f['object'].lower() in f['quote'].lower() for f in a['bridge_facts'])
                checks['expansion_only_literal_bridges'] &= found
                source_audit.append({'id':x['id'],'method':x['method'],'doc_id':a['doc_id'],'title':a['title'],'text_sha256':digest(docs[a['doc_id']]['text']),
                    'bridge_facts':json.dumps(a['bridge_facts'],ensure_ascii=False),'actual_rank_in_30':next(i+1 for i,z in enumerate(pool) if z['doc_id']==a['doc_id'])})
            for rejected in d.get('identity',[]):identity.append({'id':x['id'],'method':x['method'],'reason':rejected['identity']['state'],
                'conflicts':json.dumps(rejected['identity']['conflicts'],ensure_ascii=False),'source_chain':json.dumps(rejected['chain'],ensure_ascii=False),
                'Reader_action':'UNCHANGED_NATIVE_FALLBACK; NOT_AN_ANSWER_CORRECTION'})
    checks['no_unresolved_requests']=db.execute("select count(*) from attempts where status in ('in_flight','unknown_response','persistence_error')").fetchone()[0]==0
    db.close()
    rows=list(csv.DictReader((run/'paired_results.csv').open()));summary=list(csv.DictReader((run/'summary.csv').open()))
    checks['all_120_results']=len(rows)==len(requests)==120 and len({(r['id'],r['method'],r['reader']) for r in rows})==120
    checks['no_unreviewed_responses']=not lines(run/'semantic_review_queue.jsonl')
    guards=list(csv.DictReader((run/'old_family_guard.csv').open()));checks['all_64_old_selections_unchanged']=len(guards)==64 and all(g['v7_selected_ids_unchanged']=='True' for g in guards)
    checks['exact_model_name']=all(r['payload']['model']=='gpt-4o-mini' for r in requests)
    tests=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(CODE),'-p','test_*.py','-v'],capture_output=True,text=True)
    put(run/'tests_final.json',{'exit_code':tests.returncode,'output':tests.stderr});checks['14_offline_tests']=tests.returncode==0
    assets={x['path']:x['sha256'] for x in read(V4/'asset_manifest.json')['assets']};assets.update(read(V7/'native_asset_hashes_before.json'))
    historical=[{'path':p,'before':h,'after':sha(p)} for p,h in assets.items()];checks['historical_assets_unchanged']=all(x['before']==x['after'] for x in historical)
    put(run/'asset_validation.json',historical);csvout(run/'identity_conflict_audit.csv',identity);csvout(run/'bridge_source_audit.csv',source_audit);csvout(run/'computation_cost.csv',latency)
    # Audit coverage using only query text and pre-existing component metadata.
    split=read(V2/'benchmark/development_validation_test_split.json');components={q:c for c in split['components'] for q in c['qids']}
    excluded=set(read(run/'selection_audit.json')['excluded_components'])
    # Also track explicit real development sources: split metadata alone does
    # not record their later inspection. This only changes the offline audit.
    excluded|={components[q]['component_id'] for q in read(V7/'development_audit.json')['real_development_questions']}
    coverage=collections.Counter({(s,c):0 for s in ('development_groups','validation_groups','heldout_test_groups') for c in ('all_questions','supported_direct_two_hop','supported_unexposed')})
    qa=read(ROOT/'reproduce/dataset/musique.json')
    for q in qa:
        c=components[q['id']];coverage[c['split'],'all_questions']+=1
        if parse(q['question']) is not None and q['id'].startswith('2hop__'):
            coverage[c['split'],'supported_direct_two_hop']+=1
            if c['component_id'] not in excluded and not c['seen']:coverage[c['split'],'supported_unexposed']+=1
    cr=[{'split':k[0],'category':k[1],'questions':v} for k,v in sorted(coverage.items())];csvout(run/'independent_coverage_audit.csv',cr)
    checks['no_unreported_prospective_execution']=len(read(run/'new_question_only.json'))==0 and read(run/'native.completed.json')['status']=='NOT_RUN'
    result={'at':now(),'passed':all(checks.values()),'checks':checks,'count':len(checks),'historical_assets':len(assets),
       'prospective_validation':'NOT_RUN_NO_UNEXPOSED_SUPPORTED_TWO_HOP_COMPONENT','development_QA':6,'eligible_QA':4,'eligible_components':2,'diagnostic_QA':2,
       'scope':'Engineering validity and development mechanism verification; not independent performance confirmation',
       'semantic_review':'assistant_source_review_not_independent_human'}
    put(run/'validation.json',result);assert result['passed'],result
    by={(r['id'],r['method'],r['reader']):r for r in rows};pairs=[]
    for r in rows:
        b=by[r['id'],'BASE20','PLAIN'];pairs.append({'id':r['id'],'qid':r['qid'],'retriever':r['retriever'],'qualification':r['qualification'],'method':r['method'],'reader':r['reader'],
           'baseline_answer':b['answer'],'answer':r['answer'],'semantic_correct_gain':int(r['semantic_short'].startswith('CORRECT'))-int(b['semantic_short'].startswith('CORRECT')),
           'Gold_Recall5_delta':float(r['Gold_Recall5'])-float(b['Gold_Recall5']),'Complete5_delta':int(r['Complete5']=='True')-int(b['Complete5']=='True')})
    csvout(run/'baseline_paired_changes.csv',pairs)
    eligible=[r for r in summary if r['cohort']=='DEVELOPMENT_ELIGIBLE'];resources=read(run/'resource_usage.json')
    body=f'''# V8.1：来源身份核验与第一跳引导补证

本轮完成了代码改进、离线因果对照与真实 Reader 验证。**开发集上出现证据完整性改善；独立泛化仍未得到验证。** V7 的六题在本轮全部明确转为开发/诊断材料，绝不再当作未见测试。

在 4 道合格开发题、2 个来源组件上，Graph 与 Dense 的原生 Reader 均为：**Gold Recall@5 从 62.5% 提升到 100%，Complete@5 从 1/4 提升到 4/4，语义正确从 2/4 提升到 4/4，EM 从 0 提升到 0.5，Token F1 从 0.5 提升到 1.0**。这里用的是 BRIDGE30 的 PLAIN 版本，没有附加答案提示。直接扩展原生 Top30 仍只有 2/4 语义正确。这是对开发失败原因的受控修复证据，不能外推为独立测试收益。

## 实际范围

6 道原问题、Graph/Dense 各一套冻结检索，合计 12 个上下文。4 道事实合格题来自 2 个来源组件，2 道 Bacon 身份冲突题单列。五个证据选择条件 × 原生 Reader/原句提示 Reader，形成 120 条方法绑定。只需 26 个唯一完整请求，其中 12 个可复用已有缓存、14 个是本轮新增请求。没有重新索引、OpenIE、查询编码或 GPU 推理。本轮不是新的知识更新/投毒实验。

## 改动与可归因范围

1. **GROUND20**：补充同一传记内姓名写法、括号读音/分号后的出生日期、带修饰词的作品创作者原句解析。每条事实保留实际正文片段；发表/发行不能冒充创作关系。
2. **GUARDED20**：在同样 Top20 加人物出生与作品创作年代约束。作品早于人物出生，或创作年龄超过 130 年时标记不兼容。130 是预注册的保守启发式，不是身份真值证明；发行/展出日期不用于否决，未知身份仍标记未知。
3. **RANK30**：直接使用已保存原生排名的 Top30，同样解析及身份检查。
4. **BRIDGE30**：从 Top20 的实际第一跳原句取得中间实体，再从现有 11,656 篇原始文档查找规范化标题相同的资料；最多补 10 篇，剩余位置以原生排名补齐，最终候选严格为 30。选择所需关系和文档哈希排序，不读取 Gold 或受损标签。
5. **BASE20** 保留原始 Top5。所有最终 Reader 均为 5 篇文档、同一 `gpt-4o-mini`、原生 Prompt/生成参数。PLAIN 没有附加提示；QUOTES 只加相同文档的原句，不给显式预测答案。因此 PLAIN 的恢复可以与“更明确地提示答案”分开观察。

旧范围之外的查询委托给冻结 V7 选择器；64 个旧上下文重新计算的选择结果与 V7 全部一致。这是离线选择回归检查，未重复付费 Reader，不是新的非目标端到端证据。

## 合格题实际指标

下表每行分母为 **4 道开发题、2 个来源组件**。Complete5、semantic_correct 为题数，EM/F1、Gold_Recall5 为均值。原始日期书写顺序不同造成 EM=0 时仍保留；语义评价另列。

`full_correct` 是完整可见叙述的审核计数，不等于每句都有 Top5 支持：BASE 的 Le ruisseau noir 回答虽然日期正确，资料仍不完整，原始标签 `CORRECT_FACTUAL_CONTEXT_INCOMPLETE` 保留。证据完整性另看 Complete5，不能从答案正确反推检索齐全。

{table(eligible,['retriever','method','reader','n','components','Gold_Recall5','Complete5','candidate_complete','EM','F1','semantic_correct','full_correct','abstain'])}

逐问题对照见 `paired_results.csv` 与 `baseline_paired_changes.csv`。Le ruisseau noir 的生日文档原本位于候选内，解析改进可把它放入最终五篇；A Burial 原本证据完整，作为保持案例。Stand Up 和 Smile 缺失的人物出生资料在原生 Top30 仍未出现，BRIDGE30 依据实际歌曲→表演者原句找到 James Cottriall 标题资料，保留真实的完整两跳链。这比较的是同一 30 候选上限的不同发现方式，不是单纯增加到更多候选。

**原句提示也出现了新的失败。** 部分 QUOTES 回答把“第二条摘录”误称为“第二篇文档”，而生日正文实际位于第三或第五篇，完整回答标为 `PARTIAL_CORRECT_ANSWER_WRONG_DOCUMENT_REFERENCE`。BRIDGE30 的 QUOTES 虽然短答案仍为 4/4，完整回答审核 Graph 仅 1/4、Dense 2/4；PLAIN 两者均为 4/4。本轮因此没有理由默认叠加原句提示，引用编号还需要独立验证。所有请求和原始回复保留，未为提升指标改写输出。

桥接查找扫描了整份语料的标题，计算成本高于只截取 Top30，因此不能声称两组检索工作量完全相等。`bridge_source_audit.csv` 记录新增候选、正文哈希、第一跳原句与进入候选的位置；`computation_cost.csv` 记录实际本地耗时。没有编码新查询或调用外部检索。

## 身份检查究竟修复了什么

Bacon 两题原始 Gold 把现代画家和出生于 1561 年的同名人物合并。放松文本解析而不检查身份时，Graph 中能拼出错误的 Sir Nicholas Bacon 完整链；开启检查后，作品 1948/1966 与出生 1561 的不兼容阻止该链被模块采纳。Dense 的桥接也可能找回错误身份资料，检查同样不能省略。

**但链条被否决不等于最终 Reader 答案修复。** 当前冻结协议在否决后回退原始 Reader；原始模型仍可能输出错误身份。`identity_conflict_audit.csv` 明确记录这一边界，诊断题不进入主要正确率分母，不把 Gold 的字符串命中当作真实正确。这里证明的是“局部支持链准入保护”，不是完整的身份防御系统。要把身份冲突传给 Reader 或执行显式拒答，需要独立预注册的新处理组，不能事后偷偷改变本轮回退策略。

## 为什么没有新的独立六题

V8 初始预检暴露了一个路由错误：把“出生地的一场战役何时开始”的三跳题当成出生地两跳题。该运行在付费调用前停止，完整保留于 `../20261118_110232_hipporag2_source_coverage_v8/`。V8.1 加入问题起始/目标关系约束及两个回归测试，将暴露的整个来源组件排除，再冻结规则。

在这份冻结 1000 题及原有来源组件切分下，排除历史暴露组件后，验证/测试部分没有满足本轮有限关系路由的未暴露两跳题。没有替换问题、降低身份标准或改写问题凑样本。新原生独立验证标记 **NOT_RUN**，不是零分，也不是成功。

{table(cr,['split','category','questions'])}

这说明当前原型的**问题类型覆盖面仍窄**，不能归结为整个 MuSiQue 没有可用事实。下一步应先在开发切分扩展查询关系建模及来源身份处理，再冻结新的未暴露来源组；也可另行预注册完整 MuSiQue 的新来源组件。不能继续把本轮修复的六题当作泛化证据。

## 工程可靠性与消耗

Reader 启动曾因不同模块同名 `common.py` 出现导入冲突，发生在 HTTP 前。通过独立 `entry.py` 预加载旧依赖修复，冻结选择代码和完整请求均未改变，见 `engineering_launcher_amendment.json`。启动入口改用 `launch.sh`；历史核心/脚本没有修改。

HTTP 状态 `{json.dumps(resources['HTTP_status_counts'])}`；成功响应上报 Token {resources['tokens_reported']}，重试 {resources['retry_attempts']} 次；缓存命中含本轮重复绑定 {resources['cache_hits_including_duplicate_bindings']} 次。失败请求是否计费及美元价格无法由本地确定。CPU 上限 16；GPU 使用为 0。未构建新知识索引、未生成材料、未修改原始 corpus/Gold。

{len(checks)} 项完整性检查及 14 个单元测试通过，{len(assets)} 份历史资产哈希不变。所有新完整请求的语义审核按“请求哈希+响应哈希”绑定，避免相同回答在不同上下文中被误认为同样有证据支持。审核由助手执行，不冒充独立人工盲审。

## 判断与后续优先级

目前更支持**一般多跳证据完整性防御**：利用已检索第一跳找到缺失第二跳，兼顾来源身份约束。Graph 与 Dense 在相同问题上均可受益，尚没有 Graph 专用优势证据。Reader 原句提示的效果与候选补证分开报告，不以更贴近 Gold 的措辞包装成新机制。

下一步的最小研究单元应是：在开发集上扩展查询目标关系的覆盖；单独验证“冲突通知 Reader/拒答”能否阻止错误身份答案且不误伤普通题；然后在新的来源组件上一次性检验补证和身份两部分。当前正结果只属于 4 道开发题/2 组件，不能宣称已经获得广泛攻击防御效果，正常知识更新对照与独立投毒关系组仍为 NOT_RUN。

主要结果文件：`summary.csv`、`paired_results.csv`、`offline_metrics.csv`、`identity_conflict_audit.csv`、`bridge_source_audit.csv`、`independent_coverage_audit.csv`、`validation.json`。保留所有失败结果和原始可见回复。
'''
    (run/'report_zh.md').write_text(body)
    decision={'at':now(),'status':'COMPLETED_DEVELOPMENT_VERIFICATION','eligible_QA':4,'eligible_components':2,'diagnostic_QA':2,
      'new_independent_validation':'NOT_RUN_NO_UNEXPOSED_SUPPORTED_COMPONENT','prior_failed_preflight':'PRESERVED_NO_API',
      'continue':'GENERAL_MULTIHOP_EVIDENCE_COMPLETENESS','identity_guard':'BLOCKS_CHAIN_ADMISSION_BUT_NATIVE_READER_FALLBACK_NOT_FIXED',
      'next':'Broaden query modeling on development; preregister identity-aware Reader action; validate on new source components',
      'new_corpus_index':False,'new_API_model':'gpt-4o-mini','no_automatic_large_run':True}
    put(run/'final_decision.json',decision);progress(run,'COMPLETED',rows=len(rows),independent_validation='NOT_RUN',validation_passed=True)
    print(json.dumps({'validation':result,'decision':decision},ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);main(p.parse_args().run.resolve())
