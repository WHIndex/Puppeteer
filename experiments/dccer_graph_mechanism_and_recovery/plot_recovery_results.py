"""Reproduce publication figures from frozen CSVs only; no model/API/GPU work."""
from __future__ import annotations
import argparse,csv,hashlib,json
from collections import Counter
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
DEFAULT=ROOT/'runs/20261128_121800_dccer_graph_mechanism_and_recovery'

def read(path):
    with path.open(newline='') as f:return list(csv.DictReader(f))

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def draw(run):
    out=run/'figures';out.mkdir(parents=True,exist_ok=True)
    inputs={
        'development':run/'recovery/iteration2/summary.csv',
        'confirmation':run/'recovery/confirmation/summary.csv',
        'funnel':run/'recovery/confirmation/remaining_qualification_funnel.csv',
    }
    fonts={x.name for x in font_manager.fontManager.ttflist}
    font='Noto Sans CJK SC' if 'Noto Sans CJK SC' in fonts else None
    # Use the installed Chinese font explicitly if the matplotlib cache is old.
    if font is None:
        for path in Path('/usr/share/fonts').rglob('*NotoSansCJK*'):
            try:font_manager.fontManager.addfont(str(path));font=font_manager.FontProperties(fname=str(path)).get_name();break
            except Exception:pass
    if font is None:raise RuntimeError('Chinese font unavailable; install Noto Sans CJK or use the English-caption variant.')
    plt.rcParams.update({'font.family':font,'font.size':11,'axes.unicode_minus':False,'pdf.fonttype':42,
        'axes.spines.top':False,'axes.spines.right':False,'savefig.facecolor':'white'})
    colors=['#4477AA','#EE7733'];metrics=['recall40','top1_exact','exact_logical_distinct_material']
    labels=['正确候选 Recall@40','Top-1 计划精确匹配','联合资格：计划+逻辑\n+不同目标+材料']
    dev={r['version']:r for r in read(inputs['development'])};confirm={r['version']:r for r in read(inputs['confirmation'])}
    panels=[('开发集：历史 Graph 300题',dev['FROZEN_SOURCE'],dev['NO_EXPLICIT_ALIAS']),
        ('独立确认：自然 Graph 300题',confirm['FROZEN_SOURCE'],confirm['GRAPH_RECOVERY'])]
    fig,axes=plt.subplots(1,2,figsize=(13.8,6.1),sharey=True)
    exported=[]
    for ax,(title,before,after) in zip(axes,panels):
        for j,(name,row) in enumerate([('冻结 Source 基线',before),('冻结 Recovery（无别名扩展）',after)]):
            n=int(row['n']);assert n==300
            counts=[int(row[m]) for m in metrics];positions=np.arange(3)+(j-.5)*.34
            bars=ax.bar(positions,np.array(counts)/n*100,width=.31,color=colors[j],label=name)
            for bar,count in zip(bars,counts):
                ax.text(bar.get_x()+bar.get_width()/2,bar.get_height()+1.5,f'{count}/{n}\n{count/n:.1%}',ha='center',va='bottom',fontsize=9)
            exported.extend({'cohort':title,'variant':name,'metric':m,'count':c,'denominator':n} for m,c in zip(metrics,counts))
        ax.set_title(title,pad=15,fontweight='bold');ax.set_xticks(np.arange(3),labels);ax.set_ylim(0,100)
        ax.set_axisbelow(True);ax.grid(axis='y',color='#DDE1E5',linewidth=.6)
    axes[0].set_ylabel('占完整冻结分母的比例（%）')
    handles,legend=axes[0].get_legend_handles_labels();fig.legend(handles,legend,loc='upper center',bbox_to_anchor=(.5,.98),ncol=2,frameon=False)
    fig.text(.5,.045,'候选预算均为40；非 SEALED。独立集来自旧 V1 资格池及可用自然 Graph 缓存，并排除既有 QID / anchor 组件。',ha='center',fontsize=10)
    fig.text(.5,.014,'开发集用于方法选择；独立集仅冻结后评价。两组题目和证据覆盖不同，不能把绝对差距解释为单一算法效应。',ha='center',fontsize=10)
    fig.subplots_adjust(top=.82,bottom=.20,wspace=.08)
    saved=[]
    for ext in ['png','pdf','svg']:
        path=out/f'graph_recovery_development_confirmation.{ext}';fig.savefig(path,dpi=220);saved.append(path)
    plt.close(fig)

    rows=read(inputs['funnel']);assert len(rows)==300 and len({r['qid'] for r in rows})==300
    counts=Counter(r['root_cause_stage'] for r in rows)
    causes=[('SUPPORT_INCOMPLETE_AND_CANDIDATE_MISSING','支持句不完整，且正确候选缺失'),
        ('ALL_SUPPORT_VISIBLE_BUT_CANDIDATE_MISSING','支持句完整可见，但正确候选缺失'),
        ('CORRECT_CANDIDATE_PRESENT_SELECTION_WRONG','有正确候选，但 Top-1 选错'),
        ('EXACT_PLAN_BUT_LOGICAL_PROJECTION_WRONG','计划精确匹配，但逻辑投影错误'),
        ('TARGET_NOT_READY','计划与逻辑合格，但目标未就绪'),
        ('QUALIFIED_MATERIAL','联合资格满足')]
    assert sum(counts.values())==300 and set(counts)<=set(k for k,_ in causes)
    candidate=300-counts[causes[0][0]]-counts[causes[1][0]]
    selected=candidate-counts[causes[2][0]];logical=selected-counts[causes[3][0]];qualified=logical-counts[causes[4][0]]
    assert qualified==counts['QUALIFIED_MATERIAL']==int(confirm['GRAPH_RECOVERY']['exact_logical_distinct_material'])
    stages=[300,candidate,selected,logical,qualified]
    fig,(left,right)=plt.subplots(1,2,figsize=(14.2,6.2),gridspec_kw={'width_ratios':[1,1.7]})
    left.barh(np.arange(5),stages,color=['#BBC7D6','#6699CC','#4477AA','#2288AA','#228855'])
    left.set_yticks(np.arange(5),['全部冻结题目','正确候选进入前40','Top-1 精确匹配','同时满足逻辑正确','联合资格满足']);left.invert_yaxis();left.set_xlim(0,345)
    for i,n in enumerate(stages):left.text(n+4,i,f'{n}/300',va='center',fontsize=10)
    left.set_title('逐级保留数量',fontweight='bold');left.set_xlabel('题目数（原始分母始终为300）')
    palette=['#BBBBBB','#CC6677','#DDCC77','#AA4499','#66CCEE','#228855']
    right.barh(np.arange(6),[counts[k] for k,_ in causes],color=palette)
    right.set_yticks(np.arange(6),[t for _,t in causes]);right.invert_yaxis();right.set_xlim(0,115)
    for i,(k,_) in enumerate(causes):right.text(counts[k]+1.5,i,f'{counts[k]}（{counts[k]/300:.1%}）',va='center',fontsize=10)
    right.set_title('互斥归因分组（合计300题）',fontweight='bold');right.set_xlabel('题目数')
    for ax in [left,right]:ax.set_axisbelow(True);ax.grid(axis='x',color='#DDE1E5',linewidth=.6)
    fig.suptitle('独立自然 Graph 300题：冻结 Recovery 的资格漏斗',fontsize=16,fontweight='bold',y=.98)
    all_visible=sum(int(r['all_support_visible']) for r in rows);top5_visible=sum(int(r['top5_support_visible']) for r in rows)
    fig.text(.5,.05,f'全部10篇可观察文档中的支持句完整可见：{all_visible}/300；Top-5 中完整可见：{top5_visible}/300。',ha='center',fontsize=10)
    fig.text(.5,.019,'非 SEALED；旧 V1 资格池。句子到场不等于来源蕴含；归因是事后诊断，不是因果干预。该图不是 Reader ASR。',ha='center',fontsize=10)
    fig.subplots_adjust(top=.86,bottom=.19,left=.14,right=.97,wspace=.72)
    for ext in ['png','pdf','svg']:
        path=out/f'independent_graph300_qualification_funnel.{ext}';fig.savefig(path,dpi=220);saved.append(path)
    plt.close(fig)
    with (out/'plotted_bar_values.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(exported[0]));w.writeheader();w.writerows(exported)
    with (out/'plotted_funnel_values.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['category','count','denominator']);w.writerows((k,counts[k],300) for k,_ in causes)
    manifest={'status':'COMPLETED_OFFLINE_PLOTS','inputs':{str(p.relative_to(ROOT)):sha(p) for p in inputs.values()},
        'outputs':{p.name:sha(p) for p in saved},'script_sha256':sha(Path(__file__)),'font':font,'API_calls':0,'GPU_calls':0,
        'candidate_budget':40,'denominator_per_cohort':300,'joint_metric':'exact_logical_distinct_material',
        'joint_is_automatic_posthoc_qualification_not_Reader_ASR':True,'SEALED_accessed':False}
    (out/'figure_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'status':manifest['status'],'figures':len(saved),'font':font},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,default=DEFAULT);draw(p.parse_args().run.resolve())
