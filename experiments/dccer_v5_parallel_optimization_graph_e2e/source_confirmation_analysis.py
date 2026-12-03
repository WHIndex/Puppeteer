"""Post-freeze diagnostics only; never called by prediction or selection."""
from __future__ import annotations
import csv,json,math
from collections import Counter
from .source_version import DEST,freeze_source
from experiments.dccer_v5_parallel_optimization_graph_e2e.protocol import OUT
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import write_csv,dump
from .typed_logical_executor import semantic_relation

def main():
    freeze_source()
    rows=list(csv.DictReader((DEST/'results.csv').open()))
    by={(r['qid'],r['version']):r for r in rows};qids=sorted({r['qid'] for r in rows})
    transitions=[];tests=[]
    for baseline in ['FULL_V5','BEST_DEV']:
        for qid in qids:
            old,new=by[qid,baseline],by[qid,'SOURCE_BOUNDARY']
            if int(old['strict_em'])==1 and int(new['strict_em'])==0:
                reason='SEMANTIC_ERROR_OR_UNCERTAINTY'
                if int(new['logical_correct'])==1:
                    date=semantic_relation(old['observable_conclusion'],new['observable_conclusion'],'DATE')
                    reason='DATE_SURFACE_FORMAT_ONLY' if date['status']=='EQUIVALENT' else 'OTHER_FROZEN_SEMANTIC_ALIAS'
                elif not new['observable_conclusion']:reason='EXECUTOR_UNCERTAIN_ABSTENTION'
                else:reason='PROJECTION_IDENTITY_OR_VALUE_CHANGED'
                transitions.append({'baseline':baseline,'qid':qid,'question':new['question'],'operation':new['operation'],
                    'before':old['observable_conclusion'],'after':new['observable_conclusion'],'gold':new['gold'],
                    'logical_after':new['logical_correct'],'reason':reason})
        for metric in ['plan_exact','logical_correct','exact_and_distinct_target','exact_logical_and_distinct_target','strict_em']:
            gain=sum(int(by[q,'SOURCE_BOUNDARY'][metric]) and not int(by[q,baseline][metric]) for q in qids)
            loss=sum(int(by[q,baseline][metric]) and not int(by[q,'SOURCE_BOUNDARY'][metric]) for q in qids)
            discordant=gain+loss
            p=min(1.,2*sum(math.comb(discordant,k) for k in range(min(gain,loss)+1))/2**discordant) if discordant else 1.
            tests.append({'baseline':baseline,'variant':'SOURCE_BOUNDARY','metric':metric,'n':len(qids),
                'gain':gain,'loss':loss,'net':gain-loss,'exact_paired_sign_p_two_sided':p,
                'multiple_testing':'EXPLORATORY_UNADJUSTED_NOT_CONFIRMATORY_SINGLE_ENDPOINT'})
    write_csv(DEST/'strict_em_loss_audit.csv',transitions);write_csv(DEST/'paired_sign_tests.csv',tests)
    counts={name:dict(Counter(r['reason'] for r in transitions if r['baseline']==name)) for name in ['FULL_V5','BEST_DEV']}
    dump(DEST/'postfreeze_diagnostic_summary.json',{'status':'POST_FREEZE_ANALYSIS_ONLY_NO_ALGORITHM_CHANGES','strict_em_loss_categories':counts,'paired_tests':tests})
    text='''# 最终独立确认：结果与限制\n\n此300题在通用 v1.2 算法冻结后抽取，排除全部既有 V4/V5 及此前 fresh_confirmation 的 QID/锚点组件；先冻结预测再读取标签，没有据本次结果修改算法。\n\n| 指标 | 冻结V5 | 原Best | Source v1.2 |\n|---|---:|---:|---:|\n| 生成计划 |278|278|278|\n| 严格计划正确 |210|214|214|\n| 冻结语义规则下投影正确 |237|239|242|\n| 严格计划且不同目标 |184|196|197|\n| 严格计划、正确投影且不同目标 |175|190|192|\n| 严格EM |76.67%|70.33%|71.00%|\n| Token F1 |80.28%|80.60%|81.30%|\n\nSource相对原Best语义投影4增益/1损失，仅净增加3题；其严格计划且不同目标仅净增加1题。不能把开发Graph的30题提升外推成所有语料上的强稳定收益。Source对冻结V5的合成指标增益包含结构修复和类型执行器，不能全部归因于来源边界。各项配对精确检验见paired_sign_tests.csv，多终点未作校正，属于解释性分析。\n\nSource相对V5严格EM有25题损失：20题仅日期从“Month day, year”规范化为“day Month year”，4题执行器因不确定返回空投影，1题来源标题截短了实体身份。另有8题严格EM增益，因此净下降17题。语义指标与严格EM必须并列，不能只挑有利指标。\n\nSource相对原Best唯一语义损失：问题询问Ariarathes VIII的祖母，原投影“Nysa of Cappadocia”被可观察标题压缩为“Nysa”。这说明唯一出现的短标题不保证保留完整身份；此问题仅记录为下一轮风险，当前算法保持冻结，没有按本确认例加规则。\n\n新300包含124单链、132布尔和44实体比较问题。Source边界模块仅改变单链；对原Best的全部变化位于单链。当前结论限于ProvidedContext下的离线计划执行，不能替代自然Graph检索与Reader ASR。Frozen candidate_correct与semantic_equal保留历史规则，存在已记录的身份和日期宽松性；这些指标不等于外部事实审核。\n'''
    (DEST/'report_zh.md').write_text(text)
    print(json.dumps({'strict_em_loss_categories':counts,'paired_tests':tests},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
