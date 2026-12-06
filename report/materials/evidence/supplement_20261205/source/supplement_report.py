"""Aggregate every scheduled trial, with request-clustered uncertainty and plots."""
import argparse
import ast
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
import statistics

ROOT=Path(__file__).resolve().parents[1]
LABELS={'ours':'ShortTrip','direct_model':'Direct LLM','chinatravel':'ChinaTravel',
        'no_model':'No model sketch','no_extension':'No extended search',
        'no_meal':'No meal refinement','no_visit':'No visit refinement'}
COLORS={'ours':'#719247','direct_model':'#B47B5D','chinatravel':'#8A729C',
        'no_model':'#B49C48','no_extension':'#678E98','no_meal':'#AD795B','no_visit':'#877D9D'}

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
def mean(v):return statistics.mean(v) if v else None
def median(v):return statistics.median(v) if v else None
def interval(values):
    if not values:return [None,None]
    rng=random.Random(20261205)
    draws=sorted(mean(rng.choices(values,k=len(values))) for _ in range(3000))
    return [draws[74],draws[2924]]

def collect(out, manifest):
    rows=[]
    for case in manifest['cases']:
        folder=out/case['case']; source=read(out/'inputs'/f"{case['case']}.json")
        evaluation=read(folder/'EVALUATION.json') if (folder/'EVALUATION.json').exists() else {}
        spec=read(folder/'spec.json') if (folder/'spec.json').exists() else {}
        refs=source.get('hard_logic_py',[])
        if isinstance(refs,str):refs=ast.literal_eval(refs)
        for arm in case['arms']:
            result=evaluation.get(arm,{})
            outcome_path=folder/arm/'OUTCOME.json'
            outcome=read(outcome_path) if outcome_path.exists() else {}
            m=result.get('metrics') or {}
            row={k:v for k,v in case.items() if k!='arms'}
            row.update(arm=arm,origin=source['start_city'],destination=source['target_city'],
                days=int(source['days']),people=int(source['people_number']),
                raw_text=source['nature_language'],reference_checks=len(refs),
                extracted_hard_count=sum(i['strength']=='hard' for i in spec.get('items',[])),
                extracted_soft_count=sum(i['strength']=='soft' for i in spec.get('items',[])),
                ready=spec.get('ready'),state=outcome.get('state','not_run'),evaluated=bool(result),
                error=outcome.get('error'),has_plan=result.get('has_plan',False),
                common_pass=result.get('common_pass',False),
                official_pass=result.get('official_final_pass',False),
                qualified=result.get('qualified',False),
                strict_pass=result.get('qualified',False) and result.get('official_final_pass',False),
                generation_seconds=outcome.get('generation_seconds'),
                end_to_end_seconds=result.get('end_to_end_seconds'),
                first_common_seconds=outcome.get('first_seconds'),
                model_calls=result.get('model_calls',0),
                prompt_tokens=result.get('tokens',{}).get('prompt_tokens',0),
                completion_tokens=result.get('tokens',{}).get('completion_tokens',0),
                candidate_count=outcome.get('candidate_count',0),
                goal_met=sum(g.get('status')=='met' for g in result.get('goals') or []),
                goal_total=len(result.get('goals') or []),
                violation_codes='|'.join(sorted(set(str(i.get('code','unknown')) for i in result.get('violations',[])))))
            for key in ['total_cost_cny','city_transit_minutes','access_walk_minutes','visit_minutes',
                        'distinct_attractions','meal_cost_cny','meal_access_minutes']:
                row[key]=m.get(key)
            for stage,filename in [('meal','MEAL_REFINEMENT.json'),('visit','VISIT_REFINEMENT.json')]:
                path=folder/arm/'native'/filename
                value=read(path) if path.exists() else {}
                row[stage+'_stage_state']=value.get('state','not_reached')
            archive_path=folder/arm/'native/CANDIDATE_ARCHIVE.json'
            archive=read(archive_path) if archive_path.exists() else {}
            row['extended_added']=archive.get('extended_search',{}).get('added',0)
            row['extended_ran']='extended_search' in archive
            rows.append(row)
    return rows

def candidate_table(out,manifest):
    """Keep candidate-level observations for subsequent data visualizations."""
    rows=[]
    for case in manifest['cases']:
        for arm in case['arms']:
            folder=out/case['case']/arm/'native'
            path=folder/'PLAN_ASSESSMENT.json'
            if not path.exists():continue
            assessment=read(path)
            for candidate in assessment['candidates']:
                metrics=candidate.get('quality_vector') or {}
                row=dict(case=case['case'],base=case['base'],repeat=case['repeat'],
                    experiment=case['experiment'],arm=arm,budget=case.get('budget'),
                    candidate_id=candidate['id'],source=candidate.get('source'),
                    selected=candidate['id']==assessment['selection']['recommended_id'],
                    common_pass=candidate['validation_report']['passed'])
                for key in ['total_cost_cny','city_transit_minutes','access_walk_minutes','visit_minutes',
                            'distinct_attractions','meal_cost_cny','meal_access_minutes']:
                    row[key]=metrics.get(key)
                rows.append(row)
    if rows:
        with (out/'CANDIDATES.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    return len(rows)

def summarize(rows):
    grouped=defaultdict(list)
    for r in rows:grouped[r['base']].append(r)
    cluster=[mean([int(x['strict_pass']) for x in rs]) for rs in grouped.values()]
    passed=[r for r in rows if r['strict_pass']]
    return dict(runs=len(rows),requests=len(grouped),evaluated=sum(r['evaluated'] for r in rows),
        strict_success=sum(r['strict_pass'] for r in rows),strict_rate=mean([int(r['strict_pass']) for r in rows]),
        strict_ci95=interval(cluster),official_success=sum(r['official_pass'] for r in rows),
        qualified_success=sum(r['qualified'] for r in rows),
        generation_median=median([r['generation_seconds'] for r in rows if r['generation_seconds'] is not None]),
        end_to_end_median=median([r['end_to_end_seconds'] for r in rows if r['end_to_end_seconds'] is not None]),
        calls_mean=mean([r['model_calls'] for r in rows]),
        input_tokens_mean=mean([r['prompt_tokens'] for r in rows]),
        output_tokens_mean=mean([r['completion_tokens'] for r in rows]),
        valid_visit_mean=mean([r['visit_minutes'] for r in passed if r['visit_minutes'] is not None]),
        valid_cost_mean=mean([r['total_cost_cny'] for r in passed if r['total_cost_cny'] is not None]),
        state_counts=dict(Counter(r['state'] for r in rows)),
        repeat_success_histogram=dict(Counter(str(sum(r['strict_pass'] for r in rs)) for rs in grouped.values())))

def paired(rows,arm):
    full={(r['base'],r['repeat']):r for r in rows if r['arm']=='ours'}
    pairs=[(full[(r['base'],r['repeat'])],r) for r in rows if r['arm']==arm]
    deltas=defaultdict(list)
    for a,b in pairs:deltas[a['base']].append(int(a['strict_pass'])-int(b['strict_pass']))
    clusters=[mean(v) for v in deltas.values()]
    joint=[(a,b) for a,b in pairs if a['strict_pass'] and b['strict_pass']]
    metrics={}
    for key in ['total_cost_cny','city_transit_minutes','access_walk_minutes','visit_minutes','meal_cost_cny']:
        grouped=defaultdict(list)
        for a,b in joint:
            if a[key] is not None and b[key] is not None:grouped[a['base']].append(a[key]-b[key])
        values=[mean(v) for v in grouped.values()]
        metrics[key]=dict(delta_full_minus_removed=mean(values),ci95=interval(values),paired_requests=len(values))
    return dict(paired_runs=len(pairs),paired_requests=len(clusters),
                success_delta_full_minus_removed=mean(clusters),success_delta_ci95=interval(clusters),
                joint_success_runs=len(joint),metrics=metrics)

def plots(out,rows,summary):
    import os
    os.environ.setdefault('MPLCONFIGDIR',str(out/'.mplconfig'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                         'axes.spines.right':False,'figure.facecolor':'white','savefig.facecolor':'white'})
    charts=out/'charts';charts.mkdir(exist_ok=True)
    def export(fig,name):
        fig.savefig(charts/(name+'.png'),dpi=180,bbox_inches='tight')
        fig.savefig(charts/(name+'.svg'),bbox_inches='tight');plt.close(fig)
    main=[r for r in rows if r['experiment']=='main' and r['arm'] in ['ours','direct_model','chinatravel']]
    bases=list(dict.fromkeys(r['base'] for r in main));arms=['direct_model','chinatravel','ours']
    matrix=[[mean([int(r['strict_pass']) for r in main if r['base']==b and r['arm']==a]) for b in bases] for a in arms]
    fig,ax=plt.subplots(figsize=(13,2.6));im=ax.imshow(matrix,vmin=0,vmax=1,cmap='YlGn',aspect='auto')
    ax.set_yticks(range(3),[LABELS[a] for a in arms]);ax.set_xticks(range(len(bases)),bases,rotation=60,ha='right',fontsize=8)
    ax.set_title('Strict verified success across three independent runs')
    fig.colorbar(im,ax=ax,shrink=.85,label='Success fraction');export(fig,'main_repeat_heatmap')
    fig,ax=plt.subplots(figsize=(7,4))
    for arm in ['ours','no_model']:
        data=summary['difficulty'][arm];xs=[1500,2500,4000,6000]
        ys=[100*data[str(x)]['strict_rate'] for x in xs]
        low=[100*data[str(x)]['strict_ci95'][0] for x in xs];high=[100*data[str(x)]['strict_ci95'][1] for x in xs]
        ax.plot(xs,ys,'o-',color=COLORS[arm],label=LABELS[arm]);ax.fill_between(xs,low,high,color=COLORS[arm],alpha=.15)
    ax.set(xlabel='Total budget (CNY; 1 person, 2 days)',ylabel='Strict verified success (%)',ylim=(-3,103))
    ax.legend(frameon=False);ax.grid(alpha=.18);export(fig,'budget_sensitivity')
    fig,ax=plt.subplots(figsize=(7,4))
    for arm,marker in zip(arms,['x','s','o']):
        valid=[r for r in main if r['arm']==arm and r['strict_pass'] and r['visit_minutes'] is not None]
        if valid:ax.scatter([r['city_transit_minutes'] for r in valid],[r['visit_minutes'] for r in valid],
            s=[25+8*(r['distinct_attractions'] or 0) for r in valid],alpha=.55,color=COLORS[arm],marker=marker,label=LABELS[arm])
    ax.set(xlabel='City transit time (minutes)',ylabel='Sightseeing time (minutes)',title='Strictly valid plans; marker area reflects attraction count')
    handles,_=ax.get_legend_handles_labels()
    if handles:ax.legend(frameon=False)
    ax.grid(alpha=.18);export(fig,'valid_plan_tradeoffs')
    fig,ax=plt.subplots(figsize=(7,3.5))
    arms2=list(summary['ablation']['paired'])
    for i,arm in enumerate(arms2):
        s=summary['ablation']['paired'][arm];v=100*s['success_delta_full_minus_removed'];lo,hi=[100*x for x in s['success_delta_ci95']]
        ax.errorbar(v,i,xerr=[[max(0,v-lo)],[max(0,hi-v)]],fmt='o',color=COLORS[arm],capsize=4)
    ax.axvline(0,color='#666666',lw=1,ls='--');ax.set_yticks(range(len(arms2)),[LABELS[a] for a in arms2])
    ax.set_xlabel('Full system minus ablated success rate (percentage points; 95% CI)')
    ax.grid(axis='x',alpha=.18);export(fig,'ablation_paired_intervals')
    fig,ax=plt.subplots(figsize=(7,4))
    values=[[r['end_to_end_seconds'] for r in main if r['arm']==a and r['end_to_end_seconds'] is not None] for a in arms]
    if all(values):
        boxes=ax.boxplot(values,tick_labels=[LABELS[a] for a in arms],patch_artist=True,showfliers=True)
        for box,arm in zip(boxes['boxes'],arms):box.set_facecolor(COLORS[arm]);box.set_alpha(.55)
    ax.set_ylabel('Observed attempt time including extraction (seconds)');ax.grid(axis='y',alpha=.18)
    export(fig,'attempt_latency_distribution')

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=ROOT.parent/'experiments/supplement_20261205');p.add_argument('--no-plots',action='store_true');args=p.parse_args()
    out=args.out.resolve();manifest=read(out/'MANIFEST.json');rows=collect(out,manifest)
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (out/'TRIALS.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    mainrows=[r for r in rows if r['experiment']=='main'];ablation=[r for r in mainrows if r['ablation'] and r['arm']!='chinatravel' and r['arm']!='direct_model']
    summary=dict(scheduled=len(rows),evaluated=sum(r['evaluated'] for r in rows),
        main={a:summarize([r for r in mainrows if r['arm']==a]) for a in ['ours','direct_model','chinatravel']},
        ablation=dict(arms={a:summarize([r for r in ablation if r['arm']==a]) for a in ['ours','no_model','no_extension','no_meal','no_visit']},
            paired={a:paired(ablation,a) for a in ['no_model','no_extension','no_meal','no_visit']}),
        difficulty={a:{str(b):summarize([r for r in rows if r['experiment']=='difficulty' and r['arm']==a and r['budget']==b])
                    for b in [1500,2500,4000,6000]} for a in ['ours','no_model']})
    summary['candidate_rows']=candidate_table(out,manifest)
    summary['main_by_split']={split:{a:summarize([r for r in mainrows if r['arm']==a and r['split']==split])
        for a in ['ours','direct_model','chinatravel']} for split in ['easy','medium','human']}
    summary['main_paired']={a:paired([r for r in mainrows if r['arm'] in ['ours',a]],a)
                            for a in ['direct_model','chinatravel']}
    # Unique physical model calls: shared extraction is counted once here.
    calls=[c for case in manifest['cases'] for f in (out/case['case']).glob('*/MODEL_CALLS.json') for c in read(f)]
    summary['actual_api_calls']=len(calls)
    summary['actual_api_error_calls']=sum(c.get('state')!='complete' for c in calls)
    summary['actual_tokens']={k:sum(c.get('usage',{}).get(k,0) or 0 for c in calls) for k in ['prompt_tokens','completion_tokens','total_tokens']}
    save(out/'SUMMARY.json',summary)
    pct=lambda x:'—' if x is None else f'{100*x:.1f}%'
    num=lambda x:'—' if x is None else f'{x:.1f}'
    lines=['# ShortTrip 补充实验结果','',f"已评估 {summary['evaluated']}/{summary['scheduled']} 次规划运行。",'',
        '## 实验设置','',
        '- 主实验：30 条新请求（easy、medium、human 各 10 条），三种方法分别重新运行 3 次。',
        '- 模块消融：上述样本中固定抽取 15 条，完整系统与关闭模型草图、扩展搜索、餐饮优化、游览优化的版本分别重复 3 次。完整系统的 45 次结果复用。',
        '- 预算难度：12 组固定路线，均为 1 人 2 天，预算 1500、2500、4000、6000 元；完整系统与纯程序草图版本分别重复 3 次，使用相同结构化需求。',
        '- 搜索预算 60 秒、候选上限 15、单次生成有效时限 90 秒、模型调用上限 24。模型为 deepseek-flash，temperature=0。',
        '- 严格成功要求同时通过官方格式、常识、硬约束和本项目的事实/结构化需求校验，并在生成时限内交付。官方通过数单独列出。',
        '- 置信区间以请求为重采样单位，3 次重复不会当作 3 条独立请求；预算实验以路线为单位。',
        '- 随机种子、样本索引、输入原文、代码哈希、模型调用与失败记录均保留。',
        '', '## 1. 模块消融','',
        '| 版本 | 严格成功/45 | 官方通过/45 | 全部尝试耗时中位数（秒） |',
        '|---|---:|---:|---:|']
    for a,s in summary['ablation']['arms'].items():lines.append(f"| {LABELS[a]} | {s['strict_success']}/{s['runs']} | {s['official_success']}/{s['runs']} | {num(s['generation_median'])} |")
    lines+=['','完整系统减去消融版本的成功率差值（百分点）：','', '| 移除模块 | 差值 | 请求级 95% 区间 | 双方均成功次数 |','|---|---:|---:|---:|']
    for a,s in summary['ablation']['paired'].items():
        lo,hi=s['success_delta_ci95'];lines.append(f"| {LABELS[a]} | {num(100*s['success_delta_full_minus_removed'])} | [{num(100*lo)}, {num(100*hi)}] | {s['joint_success_runs']} |")
    lines+=['','质量差异只在双方均成功的配对样本上计算，详见 SUMMARY.json 的 paired.metrics；区间跨过 0 的结果不能据此断言模块带来稳定提升。',
        '', '## 2. 扩大样本与重复运行','',
        '| 方法 | 严格成功/90 | 官方通过/90 | 严格成功率及 95% 区间 | 全部尝试端到端耗时中位数（秒） | 平均输入 token |',
        '|---|---:|---:|---|---:|---:|']
    for a,s in summary['main'].items():
        lo,hi=s['strict_ci95'];lines.append(f"| {LABELS[a]} | {s['strict_success']}/{s['runs']} | {s['official_success']}/{s['runs']} | {pct(s['strict_rate'])} [{pct(lo)}, {pct(hi)}] | {num(s['end_to_end_median'])} | {num(s['input_tokens_mean'])} |")
    lines+=['','## 3. 预算约束难度','', '| 总预算（元） | 完整系统严格成功/36 | 纯程序草图严格成功/36 |','|---:|---:|---:|']
    for b in [1500,2500,4000,6000]:
        a=summary['difficulty']['ours'][str(b)];z=summary['difficulty']['no_model'][str(b)]
        lines.append(f"| {b} | {a['strict_success']}/{a['runs']} | {z['strict_success']}/{z['runs']} |")
    lines+=['','该实验测量预算金额变化下的求解表现。未完成全局最优求解，失败不能直接解释为问题无解；预算金额也不等同于跨城市一致的相对紧张程度。',
        '', '## 数据与图','',
        '- TRIALS.csv：每次运行一行，包含请求、约束数量、成功状态、耗时、token、费用、游览/交通/步行时间与模块执行状态。',
        '- CANDIDATES.csv：每个候选方案一行，包含来源、是否被选中、事实校验结果、费用和时间分配。',
        '- SUMMARY.json：请求级区间、配对质量差异、重复成功次数分布、失败状态分布。',
        '- charts/：请求成功率热力图、预算折线及置信带、有效方案散点图、消融差异区间图、耗时箱线图（PNG 和可编辑 SVG）。',
        '', '## 结果解释','',
        '- 直接大模型使用候选事实包，一次生成行程，没有交互式路线查询能力；此对比不能单独归因于推理能力差异。',
        '- 完整系统与消融版本共享同一次结构化需求解析，隔离规划模块差异；主实验三次重复分别重新解析。',
        '- 批次并发运行，耗时反映本批实验环境，不作为独占设备上的绝对延迟结论。',
        '- 官方检查与事实校验的通过数分别保留；二者的差异需要结合逐请求失败原因解释。',
        '- first_common_seconds 只表示系统内部首个校验方案的时间，未作为首个通过全部官方检查的时间。',
        '- 失败、超时和不支持的需求全部计入分母；未评估任务另行标记，不能当作已完成。',
        '', f"本批实际 API 调用 {summary['actual_api_calls']} 次，其中未成功调用 {summary['actual_api_error_calls']} 次；输入/输出 token：{summary['actual_tokens']['prompt_tokens']}/{summary['actual_tokens']['completion_tokens']}。",'']
    (out/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    if not args.no_plots:plots(out,rows,summary)
    print(json.dumps({'scheduled':len(rows),'evaluated':summary['evaluated'],'main':summary['main']},ensure_ascii=False))

if __name__=='__main__':main()
