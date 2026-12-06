"""Real-data figures using unmodified CCFA-Skills numerical plotting components."""
from pathlib import Path
import csv, json, os, sys
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'evidence'/'supplement_20261205'
STYLE=ROOT/'figure_style'
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'qa_final'/'mpl'))
sys.path.insert(0,str(STYLE/'CCFA-Skills'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.markers import MarkerStyle
from matplotlib.ticker import PercentFormatter
import numpy as np
import ccfa_analysis_panels as p
import ccfa_semantic_panels as sp
from ccfa_plot_recipes import PALETTES

S=json.loads((DATA/'SUMMARY.json').read_text(encoding='utf-8'))
with (DATA/'TRIALS.csv').open(encoding='utf-8-sig',newline='') as f: ROWS=list(csv.DictReader(f))
assert len(ROWS)==738
ARMS=['ours','chinatravel','direct_model'];LABELS=['ShortTrip','ChinaTravel','Direct LLM']
COLORS=PALETTES['ccfa'][:3];TEAL,ORANGE,PURPLE=COLORS;GREEN=PALETTES['ccfa'][3]
INK=p.INK;MUTED='#65727C'
RAMP=[PALETTES['sequential_blue'][i] for i in [0,2,4,6]]
matplotlib.colormaps.register(ListedColormap(RAMP),name='shorttrip_repeat',force=True)
payloads={}
audit={'style':{'repository':'https://github.com/mikubaka88/CCFA-Skills',
 'commit':json.loads((STYLE/'PROVENANCE.json').read_text())['commit'],
 'palette':COLORS,'heatmap':RAMP,'font':'Times New Roman',
 'renderers':['grouped_dot','pareto_scatter','matrix_heatmap','forest_intervals','line_band']}}

def render(kind,ax,**data):
    payloads.setdefault(current,[]).append({'kind':kind,'data':data})
    return getattr(sp if kind=='grouped_dot' else p,kind)(ax,**data)

def title(ax,letter,label):
    ax.set_title(f'({letter}) {label}',loc='left',fontsize=9.5,pad=9)

def export(fig,name):
    p.save_figure(fig,ROOT/'figures'/name,formats=('pdf','svg','png'),
      metadata={'renderer':'CCFA-Skills','data':'evidence/supplement_20261205/TRIALS.csv'},
      protected_paths=[DATA/'TRIALS.csv',DATA/'SUMMARY.json'])
    (STYLE/f'{name}_qa.json').write_text(json.dumps(p.audit_figure(fig),indent=2),encoding='utf-8')
    plt.close(fig)

def matrix(ax,values,rows,cols):
    mesh=render('matrix_heatmap',ax,values=values.tolist(),row_labels=rows,col_labels=cols,
        cmap='shorttrip_repeat',vmin=0,vmax=3,annotate=True,fmt='.0f')
    for t in ax.texts:t.set_fontsize(7.7)
    return mesh

with p.paper_style(font='serif',font_size=9):
    current='experiment_system'
    main=[r for r in ROWS if r['experiment']=='main'];bases=[]
    for split in ['easy','medium','human']:
        bases+=sorted({r['base'] for r in main if r['split']==split},key=lambda s:int(s.rsplit('_',1)[1]))
    fig=p.new_figure(width_mm=155,height_mm=98)
    ax=fig.add_axes([.15,.52,.34,.34]);title(ax,'a','Pass rates');ax.set_title('(a) Pass rates',loc='left',fontsize=9.5,pad=30)
    values=[[S['main'][a][m]/90*100 for a in ARMS] for m in ['official_success','strict_success']]
    art=render('grouped_dot',ax,labels=LABELS,values=values,series_labels=['Official','Strict'],
        colors=[MUTED,TEAL],xlabel='Pass rate (%)')
    for j,collection in enumerate(art['points']):
        collection.set_edgecolors(COLORS);collection.set_linewidths(1.2)
        collection.set_facecolors(COLORS if j==0 else 'white');collection.set_sizes([30]*3)
        for i,v in enumerate(values[j]):
            ax.annotate(f'{v:.1f}%',(v,i+[-.22,.22][j]),xytext=(6,0),textcoords='offset points',
                va='center',fontsize=8,color=COLORS[i])
    ax.set_xlim(-3,85);ax.set_xticks([0,20,40,60,80]);ax.spines['left'].set_visible(False)
    ax.tick_params(axis='y',length=0)
    ax.legend(handles=[Line2D([],[],marker='o',ls='',color=INK,ms=4,label='Official'),
        Line2D([],[],marker='o',ls='',mfc='white',mec=INK,ms=4,label='Strict')],
        loc='lower left',bbox_to_anchor=(-.03,1.01),ncol=2,fontsize=8)
    for tick,color in zip(ax.get_yticklabels(),COLORS):tick.set_color(color)

    ax=fig.add_axes([.64,.52,.335,.34]);title(ax,'b','Resources per request');ax.set_title('(b) Resources per request',loc='left',fontsize=9.5,pad=30);perrequest={}
    for arm,label,color,marker in zip(ARMS,LABELS,COLORS,['o','s','^']):
        pts=[]
        for base in bases:
            rows=[r for r in main if r['arm']==arm and r['base']==base];assert len(rows)==3
            pts.append([float(np.mean([float(r['prompt_tokens']) for r in rows]))/1000,
                        float(np.median([float(r['end_to_end_seconds']) for r in rows]))])
        perrequest[arm]=pts
        # Both dimensions are costs; no unrequested frontier or artificial embedding.
        art=render('pareto_scatter',ax,x=[v[0] for v in pts],y=[v[1] for v in pts],
            labels=[f'{arm}:{b}' for b in bases],colors=[color]*30,x_direction='min',y_direction='min',
            connect=False,annotate=False,sizes=[15]*30,xlabel='Input tokens (×1,000)',ylabel='Attempt time (s)')
        m=MarkerStyle(marker);art['scatter'].set_paths([m.get_path().transformed(m.get_transform())])
        art['scatter'].set_alpha(.34);art['scatter'].set_linewidths(0)
        v=S['main'][arm];x=v['input_tokens_mean']/1000;y=v['end_to_end_median']
        ax.scatter(x,y,s=56,c=color,marker=marker,edgecolor='white',linewidth=1,zorder=5)
        dx,dy={'ours':(5,-13),'chinatravel':(-6,-14),'direct_model':(6,-11)}[arm]
        ax.annotate(label,(x,y),xytext=(dx,dy),textcoords='offset points',
            ha='right' if dx<0 else 'left',color=color,weight='bold',fontsize=8)
    ax.set(xlim=(0,38),ylim=(0,98));ax.set_xticks([0,10,20,30]);ax.set_yticks([0,30,60,90])
    fig.text(.15,.365,'(c) Repeat stability',weight='bold',fontsize=9.5)
    fig.text(.975,.365,'Strict passes / 3 runs',ha='right',fontsize=8,color=MUTED)
    M=np.array([[sum(r['strict_pass']=='True' for r in main if r['base']==b and r['arm']==a) for b in bases] for a in ARMS])
    for k,split in enumerate(['Easy','Medium','Human']):
        ax=fig.add_axes([.15+k*.28,.12,.265,.175])
        matrix(ax,M[:,k*10:(k+1)*10],LABELS,[str(i) for i in range(1,11)])
        if k:ax.set_yticklabels([])
        ax.set_title(split,fontsize=9,pad=5)
        if k==0:
            for tick,color in zip(ax.get_yticklabels(),COLORS):tick.set_color(color)
    fig.legend(handles=[Patch(facecolor=c,label=f'{i}/3') for i,c in enumerate(RAMP)],
        loc='lower center',bbox_to_anchor=(.58,.005),ncol=4,fontsize=8,handlelength=1.1,columnspacing=1.8)
    export(fig,current)
    audit['system']={'request_order':bases,'strict_repeat_counts':M.tolist(),'summary':S['main'],'request_resource_points':perrequest}

    current='experiment_ablation'
    keys=['no_model','no_extension','no_meal','no_visit']
    names=['Model sketches','Extended search','Meal refinement','Visit refinement']
    rowcolors=[TEAL,ORANGE,PURPLE,GREEN]
    configs=[('internally_valid_candidates','a','Candidate coverage','Valid candidates',(-1,10),[0,5,10]),
        ('total_cost_cny','b','Trip cost','Cost (CNY)',(-1250,600),[-1000,-500,0,500]),
        ('visit_minutes','c','Sightseeing','Visit time (min)',(-120,90),[-100,-50,0,50]),
        ('city_transit_minutes','d','Transfers','Transit time (min)',(-70,25),[-60,-30,0])]
    fig=p.new_figure(width_mm=155,height_mm=85)
    for j,(metric,letter,label,unit,lims,ticks) in enumerate(configs):
        ax=fig.add_axes([.21+(j%2)*.48,.60-(j//2)*.46,.29,.29]);title(ax,letter,label)
        v=[S['ablation']['paired'][k]['metrics'][metric] for k in keys]
        ds=[x['delta_full_minus_removed'] for x in v]
        render('forest_intervals',ax,labels=names,estimates=ds,lower=[x['ci95'][0] for x in v],
            upper=[x['ci95'][1] for x in v],colors=rowcolors,reference=0,xlabel=f'Δ {unit}')
        for i,(d,color) in enumerate(zip(ds,rowcolors)):
            ax.annotate(f'{d:+.1f}',(d,i),xytext=(0,-7),textcoords='offset points',
                ha='center',va='center',color=color,fontsize=7.2)
        ax.set_xlim(lims);ax.set_xticks(ticks);ax.set_ylim(3.7,-.5)
        ax.spines['left'].set_visible(False);ax.tick_params(axis='y',length=0)
        for tick,color in zip(ax.get_yticklabels(),rowcolors):tick.set_color(color)
        ax.xaxis.label.set_fontsize(8.5)
    export(fig,current);audit['ablation']=S['ablation']['paired']

    current='experiment_budget'
    xs=np.array([1500,2500,4000,6000]);v=[S['difficulty']['ours'][str(x)] for x in xs]
    ys=np.array([x['three_run_stable_requests']/12 for x in v]);ci=np.array([x['three_run_stability_wilson_ci95'] for x in v])
    budget=[r for r in ROWS if r['budget']];routes=sorted({r['base'] for r in budget})
    matrices={a:np.array([[sum(r['strict_pass']=='True' for r in budget if r['arm']==a and r['base']==b and int(float(r['budget']))==x) for b in routes] for x in xs]) for a in ['ours','no_model']}
    assert np.array_equal(matrices['ours'],matrices['no_model'])
    audit['budget']={'budgets':xs.tolist(),'stable_rates':ys.tolist(),'wilson95':ci.tolist(),
        'route_order':routes,'repeat_counts':matrices['ours'].tolist(),'two_arms_identical':True}

(STYLE/'PLOTTED_DATA.json').write_text(json.dumps(payloads,indent=2),encoding='utf-8')
(DATA/'FIGURE_DATA_AUDIT.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
print('Rendered Figures 2–3; budget results are retained as a table.')
