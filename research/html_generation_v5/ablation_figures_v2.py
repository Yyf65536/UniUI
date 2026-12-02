"""Standalone scientific figures from the frozen contrasts and fixed budget prefixes."""
import argparse,json,hashlib
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
ROOT=Path(__file__).resolve().parents[2]
def read(path):return json.loads(Path(path).read_text())
def save(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False))
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

OUT=ROOT/'outputs/html20-ablation-suite-20261110'
MODELS=['gpt-5.6-luna','glm-5.3-flash','deepseek-v4.1-flash']

def budget():
    source=OUT/'BUDGET_CURVES.json';d=read(source);fig,axes=plt.subplots(3,3,figsize=(12.5,9),constrained_layout=True)
    for i,m in enumerate(MODELS):
        for j,p in enumerate(['1492','1963','2818']):
            ax=axes[i,j]
            for arm,name,color in [('image_only','Image Direct','#2468a2'),('raw_perception','Raw OCR/UIED','#b85d18')]:
                rows=sorted([r for r in d['points'] if r['model']==m and r['page']==p and r['arm']==arm and r['ssim_gray_fullframe_v1'] is not None],key=lambda r:r['total_logical_calls'])
                assert len({r['total_logical_calls'] for r in rows})==len(rows)
                x=[r['usage']['input_tokens']+r['usage']['output_tokens'] for r in rows];y=[r['ssim_gray_fullframe_v1'] for r in rows]
                assert all(a<=b for a,b in zip(x,x[1:])), 'CUMULATIVE_TOKEN_AXIS_DECREASED'
                ax.plot(x,y,marker='o',markersize=3,color=color,label=name)
                if rows:ax.annotate(str(rows[-1]['total_logical_calls'])+' calls',(x[-1],y[-1]),xytext=(4,4),textcoords='offset points',fontsize=7,color=color)
            ax.set_title(m.replace('gpt-5.6-','').replace('-v4.1-flash','').replace('-5.3-flash','')+' / page '+p,fontsize=10)
            ax.set_ylabel('SSIM');ax.set_xlabel('Cumulative input + output tokens');ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{x/1000:g}k'));ax.grid(alpha=.2)
    axes[0,0].legend(fontsize=8);fig.suptitle('Fixed-sequence budget trajectories on the predeclared pilot\nLatest valid output at every prefix; no best-round selection',fontsize=12)
    for extension in ['png','pdf']:fig.savefig(OUT/f'budget-trajectories.{extension}',dpi=180)
    plt.close(fig);return dict(source=str(source),sha256=sha(source),limitations='Token totals include provider-reported failed attempts; unknown usage is not zero. Tokens are not billed dollars. This figure shows only the predefined pilot, not a20-page average.')

def contrasts():
    source=OUT/'PAIRED_STATISTICS_V2.json';d=read(source);fig,axes=plt.subplots(1,3,figsize=(15,9),sharey=True,sharex=True,constrained_layout=True)
    labels=['Full - image','Full - raw OCR/UIED','Full - image + feedback','Full - raw + feedback','Full - image budget','Full - raw budget','Full - curated HTML','DSL - HTML (F0)','DSL - HTML (F1)','Full - no crop','Full - no grouping','Full - no group/crop','Compiler - model backend','Full - no structural repair','DSL x feedback interaction']
    for ax,item in zip(axes,d['models']):
        for y,r in enumerate(item['contrasts']):
            if r['mean_delta'] is None:continue
            v=r['mean_delta'];lo,hi=r['ci95'];color='#2468a2' if v>=0 else '#b85d18'
            ax.errorbar(v,y,xerr=[[v-lo],[hi-v]],fmt='o',capsize=3,color=color,markersize=4)
            ax.annotate('n='+str(r['n']),(hi,y),xytext=(5,0),textcoords='offset points',va='center',fontsize=7)
        ax.axvline(0,color='#333',linewidth=.8);ax.set_title(item['model'],fontsize=11);ax.set_xlabel('Paired SSIM difference (95% bootstrap CI)');ax.grid(axis='x',alpha=.2);ax.margins(x=.25)
    axes[0].set_yticks(range(15),labels);axes[0].invert_yaxis()
    fig.suptitle('HTML20: all predeclared paired contrasts, separately by model\nExploratory development cohort; quality conditional on joint success',fontsize=12)
    for extension in ['png','pdf']:fig.savefig(OUT/f'paired-contrasts.{extension}',dpi=180)
    plt.close(fig);return dict(source=str(source),sha256=sha(source),limitations='Intervals are descriptive paired95% bootstrap intervals. Read conditional quality with success rates and failure bounds. Holm-adjusted p-values are in the complete statistics artifact; no selective significance markers.')

def main(final):
    result=dict(budget=budget())
    if final:result['contrasts']=contrasts()
    result['implementation_sha256']=sha(Path(__file__).resolve());result['common_contrast_x_scale']=True;save(OUT/'FIGURE_PROVENANCE.json',result);print('FIGURES',list(result),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--final',action='store_true');a=p.parse_args();main(a.final)
