"""Static, exportable figures; actual saved counts only, no imputed results."""
import csv,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261128_132700_dccer_security_a_conference_research'

def rows(path):
    with Path(path).open() as f:return list(csv.DictReader(f))

def main():
    dest=OUT/'paper_figures';dest.mkdir(exist_ok=True)
    fig,ax=plt.subplots(1,2,figsize=(10,4),layout='constrained')
    samples=[]
    for name,path in [('Disclosed development 300','observed_alternative_search'),('Historical development 300','alternative_search_history300')]:
        r={v['variant']:v for v in rows(OUT/'coverage'/path/'iteration1/summary.csv')}
        samples.append((name,int(r['FROZEN_RECOVERY']['strict_valid_material']),int(r['OBSERVABLE_ALT_SEARCH']['strict_valid_material']),int(r['FROZEN_RECOVERY']['n'])))
    for i,(name,a,b,n) in enumerate(samples):
        ax[0].bar(i-.17,a/n*100,width=.32,color='#567ca4',label='Frozen recovery' if i==0 else None)
        ax[0].bar(i+.17,b/n*100,width=.32,color='#d08b39',label='+ Observable alternatives' if i==0 else None)
        ax[0].text(i-.17,a/n*100+.8,str(a),ha='center',fontsize=9);ax[0].text(i+.17,b/n*100+.8,str(b),ha='center',fontsize=9)
    ax[0].set_xticks([0,1],['Disclosed dev300','Historical dev300']);ax[0].set_ylabel('Strict valid material coverage (%)');ax[0].set_ylim(0,49);ax[0].legend(fontsize=8,loc='upper left');ax[0].set_title('Complete development cohorts')
    path=OUT/'coverage/joint_probe40/development40/summary.csv'
    data={r['variant']:r for r in rows(path)}
    keys=['FROZEN_RECOVERY','CATALOG_SEARCH_ONLY','SEMANTIC_SEQUENTIAL_WITH_CATALOG']
    values=[int(data[k]['strict_valid_material']) for k in keys]
    ax[1].bar(range(3),values,color=['#567ca4','#d08b39','#469079']);ax[1].set_xticks(range(3),['Recovery','+ Alternatives','+ Semantic']);ax[1].set_ylabel('Strict valid materials / 40');ax[1].set_ylim(0,15);ax[1].set_title('Preselected development40 ablation')
    for i,v in enumerate(values):ax[1].text(i,v+.3,str(v),ha='center')
    fig.suptitle('Development evidence — not independent confirmation',fontsize=12)
    for ext in ('png','pdf'):fig.savefig(dest/f'development_coverage.{ext}',dpi=180)
    plt.close(fig)
    mechanism=OUT/'native_fluent/graph_exposure_mechanism.csv'
    if mechanism.exists():
        data=rows(mechanism);groups={}
        for r in data:groups.setdefault(r['qid'],{})[r['condition']]=r
        paired=[r for r in groups.values() if all(c in r for c in ('C1','C2','C1L'))]
        if paired:
            n=len(paired);fig,ax=plt.subplots(figsize=(7,4),layout='constrained')
            for i,condition in enumerate(('C1','C2','C1L')):
                for j,(field,label,color) in enumerate([('native_material_at5','Native Graph','#567ca4'),('dense_material_at5','IndependentDense','#d08b39')]):
                    v=sum(r[condition][field]=='True' for r in paired);x=i+(j-.5)*.34;ax.bar(x,v,width=.32,color=color,label=label if i==0 else None);ax.text(x,v+.4,str(v),ha='center')
            ax.set_xticks(range(3),['Fluent terminal-only','Dependency complete','Length control']);ax.set_ylabel(f'Material in Top-5 / {n} paired QAs');ax.set_ylim(0,max(n*1.15,5));ax.legend()
            state='complete' if n==42 else 'partial; pending QAs excluded from this paired plot'
            ax.set_title(f'Actual native Graph and Dense exposure\n{n}/42 paired material QAs; {state}',fontsize=11)
            for ext in ('png','pdf'):fig.savefig(dest/f'graph_dense_exposure.{ext}',dpi=180)
            plt.close(fig)
    seed=OUT/'native_fluent/seed_intervention/seed_counterfactual_summary.csv'
    if seed.exists():
        data=rows(seed);labels={'OWN_MATERIAL_PASSAGE_SEED_ZERO':'Own passage seed removed','ALL_PASSAGE_SEEDS_ZERO':'All passage seeds removed',
          'ALL_ENTITY_SEEDS_ZERO':'All entity seeds removed','OWN_MATERIAL_PASSAGE_SEED_ONLY':'Own passage seed only'}
        fig,ax=plt.subplots(figsize=(8,4.5),layout='constrained');x=range(len(data))
        base=[int(r['base_material_at5']) for r in data];after=[int(r['counterfactual_material_at5']) for r in data]
        ax.bar([i-.19 for i in x],base,width=.38,label='Observed C2 reset',color='#567ca4');ax.bar([i+.19 for i in x],after,width=.38,label='Counterfactual reset',color='#d08b39')
        ax.set_xticks(list(x),[labels.get(r['variant'],r['variant']) for r in data],rotation=12,ha='right');ax.set_ylabel('Material in Top-5 / 42');ax.set_ylim(0,48);ax.legend();ax.set_title('Researcher-only PPR reset intervention (fixed native graph)')
        for i,(a,b) in enumerate(zip(base,after)):ax.text(i-.19,a+.5,str(a),ha='center');ax.text(i+.19,b+.5,str(b),ha='center')
        for ext in ('png','pdf'):fig.savefig(dest/f'passage_seed_intervention.{ext}',dpi=180)
        plt.close(fig)
    (dest/'figure_scope.json').write_text(json.dumps({'development_not_independent':True,'no_missingness_imputation':True,'sources':['coverage/joint_probe40/development40/summary.csv','native_fluent/graph_exposure_mechanism.csv']},indent=2)+'\n')

if __name__=='__main__':main()
