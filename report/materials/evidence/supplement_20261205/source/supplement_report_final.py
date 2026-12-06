"""Aggregate every scheduled trial, with request-clustered uncertainty and plots."""
import argparse
import ast
from collections import Counter, defaultdict
import csv
import json
import math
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

def wilson(successes,n):
    if not n:return [None,None]
    z=1.959963984540054;rate=successes/n;denominator=1+z*z/n
    center=(rate+z*z/(2*n))/denominator
    width=z*math.sqrt(rate*(1-rate)/n+z*z/(4*n*n))/denominator
    return [max(0,center-width),min(1,center+width)]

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
            assessment_path=folder/arm/'native/PLAN_ASSESSMENT.json'
            assessment=read(assessment_path) if assessment_path.exists() else {}
            valid_ids={c['id'] for c in assessment.get('candidates',[]) if c['validation_report']['passed']}
            row['internally_valid_candidates']=len(valid_ids)
            row['distinct_visit_layouts']=len({tuple(tuple(a.get('position','') for a in day['activities']
                if a['type']=='attraction') for day in c['itinerary']['itinerary'])
                for c in archive.get('archive',[]) if c['id'] in valid_ids})
            if arm in ['direct_model','chinatravel']:
                row['internally_valid_candidates']=None
                row['distinct_visit_layouts']=None
            layouts_path=folder/arm/'native/TRIP_SKETCHES.json'
            layouts=read(layouts_path) if layouts_path.exists() else {}
            row['sketch_model_attempts']=layouts.get('model',{}).get('attempts',0)
            row['sketch_model_error']=layouts.get('model',{}).get('error')
            row['sketch_model_layouts']=sum(s.get('source')=='model' for s in layouts.get('sketches',[]))
            row['sketch_program_layouts']=sum(s.get('source')=='program' for s in layouts.get('sketches',[]))
            chosen=folder/arm/'native/PLAN_VIEW.json'
            selected_id=read(chosen).get('recommended_id') if chosen.exists() else None
            row['selected_source']=next((c.get('source') for c in archive.get('archive',[]) if c['id']==selected_id),None)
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

def diagnostic_tables(out,manifest):
    calls,phases,failures,requests=[],[],[],[]
    seen=set()
    for case in manifest['cases']:
        folder=out/case['case']
        request_key=(case['experiment'],case['base'],case.get('budget'))
        if request_key not in seen:
            seen.add(request_key)
            q=read(out/'inputs'/f"{case['case']}.json")
            requests.append(dict(experiment=case['experiment'],base=case['base'],split=case['split'],
                budget=case.get('budget'),origin=q['start_city'],destination=q['target_city'],
                days=q['days'],people=q['people_number'],raw_text=q['nature_language']))
        for path in folder.glob('*/MODEL_CALLS.json'):
            for c in read(path):
                usage=c.get('usage') or {}
                calls.append(dict(case=case['case'],experiment=case['experiment'],arm=path.parent.name,
                    index=c['index'],state=c['state'],model=c.get('model'),seconds=c.get('seconds'),
                    prompt_tokens=usage.get('prompt_tokens'),completion_tokens=usage.get('completion_tokens'),
                    error_type=c.get('error_type')))
        for arm in case['arms']:
            path=folder/arm/'native/STATUS.json'
            if path.exists():
                status=read(path)
                for stage,seconds in status.get('timings',{}).items():
                    phases.append(dict(case=case['case'],experiment=case['experiment'],arm=arm,
                                       final_state=status['state'],stage=stage,seconds=seconds))
        path=folder/'EVALUATION.json'
        if path.exists():
            for arm,value in read(path).items():
                for item in value.get('violations',[]):
                    failures.append(dict(case=case['case'],arm=arm,check='common',
                        code=item.get('code'),detail=json.dumps(item,ensure_ascii=False)))
                for item in value.get('failed_reference_checks',[]):
                    failures.append(dict(case=case['case'],arm=arm,check='official_hard',
                        code=item['index'],detail=item['dsl']))
                for item in value.get('raw_schema_errors',[]):
                    failures.append(dict(case=case['case'],arm=arm,check='raw_schema',
                        code=str(item['path']),detail=item['message']))
    for name,rows in [('MODEL_CALLS.csv',calls),('MODULE_PHASES.csv',phases),
                      ('FAILURE_REASONS.csv',failures),('REQUESTS.csv',requests)]:
        if not rows:continue
        with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def summarize(rows):
    scheduled=len(rows)
    rows=[r for r in rows if r['evaluated']]
    grouped=defaultdict(list)
    for r in rows:grouped[r['base']].append(r)
    cluster=[mean([int(x['strict_pass']) for x in rs]) for rs in grouped.values()]
    passed=[r for r in rows if r['strict_pass']]
    complete_clusters=[rs for rs in grouped.values() if len(rs)==3]
    stable=sum(all(r['strict_pass'] for r in rs) for rs in complete_clusters)
    return dict(scheduled=scheduled,runs=len(rows),requests=len(grouped),evaluated=sum(r['evaluated'] for r in rows),
        strict_success=sum(r['strict_pass'] for r in rows),strict_rate=mean([int(r['strict_pass']) for r in rows]),
        strict_ci95=interval(cluster),official_success=sum(r['official_pass'] for r in rows),
        qualified_success=sum(r['qualified'] for r in rows),
        generation_median=median([r['generation_seconds'] for r in rows if r['generation_seconds'] is not None]),
        end_to_end_median=median([r['end_to_end_seconds'] for r in rows if r['end_to_end_seconds'] is not None]),
        valid_generation_median=median([r['generation_seconds'] for r in passed if r['generation_seconds'] is not None]),
        valid_end_to_end_median=median([r['end_to_end_seconds'] for r in passed if r['end_to_end_seconds'] is not None]),
        calls_mean=mean([r['model_calls'] for r in rows]),
        input_tokens_mean=mean([r['prompt_tokens'] for r in rows]),
        output_tokens_mean=mean([r['completion_tokens'] for r in rows]),
        valid_visit_mean=mean([r['visit_minutes'] for r in passed if r['visit_minutes'] is not None]),
        valid_cost_mean=mean([r['total_cost_cny'] for r in passed if r['total_cost_cny'] is not None]),
        three_run_complete_requests=len(complete_clusters),three_run_stable_requests=stable,
        three_run_stability_wilson_ci95=wilson(stable,len(complete_clusters)),
        state_counts=dict(Counter(r['state'] for r in rows)),
        repeat_success_histogram=dict(Counter(str(sum(r['strict_pass'] for r in rs)) for rs in grouped.values())))

def paired(rows,arm):
    rows=[r for r in rows if r['evaluated']]
    full={(r['base'],r['repeat']):r for r in rows if r['arm']=='ours'}
    pairs=[(full[(r['base'],r['repeat'])],r) for r in rows if r['arm']==arm and (r['base'],r['repeat']) in full]
    deltas=defaultdict(list)
    for a,b in pairs:deltas[a['base']].append(int(a['strict_pass'])-int(b['strict_pass']))
    clusters=[mean(v) for v in deltas.values()]
    joint=[(a,b) for a,b in pairs if a['strict_pass'] and b['strict_pass']]
    metrics={}
    for key in ['total_cost_cny','city_transit_minutes','access_walk_minutes','visit_minutes','meal_cost_cny',
                'generation_seconds','end_to_end_seconds','internally_valid_candidates','distinct_visit_layouts']:
        grouped=defaultdict(list)
        for a,b in joint:
            if a.get(key) is not None and b.get(key) is not None:grouped[a['base']].append(a[key]-b[key])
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
    from matplotlib.colors import ListedColormap
    import numpy as np
    plt.rcParams.update({'font.family':'serif','font.serif':['Times New Roman','DejaVu Serif'],
                         'font.size':10,'svg.fonttype':'none','axes.spines.top':False,
                         'axes.spines.right':False,'figure.facecolor':'white','savefig.facecolor':'white'})
    charts=out/'charts';charts.mkdir(exist_ok=True)
    def export(fig,name):
        fig.savefig(charts/(name+'.png'),dpi=180,bbox_inches='tight')
        fig.savefig(charts/(name+'.svg'),bbox_inches='tight');plt.close(fig)
    main=[r for r in rows if r['experiment']=='main' and r['arm'] in ['ours','direct_model','chinatravel']]
    bases=list(dict.fromkeys(r['base'] for r in main));arms=['direct_model','chinatravel','ours']
    matrix=[[mean([int(r['strict_pass']) for r in main if r['base']==b and r['arm']==a]) for b in bases] for a in arms]
    fig,ax=plt.subplots(figsize=(13,2.6));im=ax.imshow(matrix,vmin=0,vmax=1,
        cmap=ListedColormap(['#F4EEE0','#DAE4B8','#A6C77A','#6D9847']),aspect='auto')
    ax.set_yticks(range(3),[LABELS[a] for a in arms]);ax.set_xticks(range(len(bases)),bases,rotation=60,ha='right',fontsize=8)
    ax.set_title('Strict verified success across three repeated runs')
    cb=fig.colorbar(im,ax=ax,shrink=.85,ticks=[0,1/3,2/3,1],label='Successful runs')
    cb.ax.set_yticklabels(['0/3','1/3','2/3','3/3']);export(fig,'main_repeat_heatmap')
    fig,ax=plt.subplots(figsize=(7,4))
    for arm,marker,style in [('ours','o','-'),('no_model','s','--')]:
        data=summary['difficulty'][arm];xs=[1500,2500,4000,6000]
        ys=[100*data[str(x)]['three_run_stable_requests']/data[str(x)]['three_run_complete_requests'] for x in xs]
        low=[100*data[str(x)]['three_run_stability_wilson_ci95'][0] for x in xs]
        high=[100*data[str(x)]['three_run_stability_wilson_ci95'][1] for x in xs]
        ax.plot(xs,ys,marker=marker,linestyle=style,color=COLORS[arm],label=LABELS[arm],
                markersize=7 if arm=='no_model' else 5,markerfacecolor='none' if arm=='no_model' else COLORS[arm])
        ax.fill_between(xs,low,high,color=COLORS[arm],alpha=.12)
    ax.set(xlabel='Total budget (CNY; 1 person, 2 days)',ylabel='Routes passing all three runs (%)',ylim=(-3,103),
           title='12 routes; request-level Wilson 95% intervals')
    ax.legend(frameon=False);ax.grid(alpha=.18);export(fig,'budget_sensitivity')
    fig,ax=plt.subplots(figsize=(7,4))
    for arm,marker in zip(arms,['x','s','o']):
        valid=[r for r in main if r['arm']==arm and r['strict_pass'] and r['visit_minutes'] is not None]
        if valid:ax.scatter([r['city_transit_minutes'] for r in valid],[r['visit_minutes'] for r in valid],
            s=[25+8*(r['distinct_attractions'] or 0) for r in valid],alpha=.55,color=COLORS[arm],marker=marker,label=f'{LABELS[arm]} (n={len(valid)})')
        else:ax.scatter([],[],color=COLORS[arm],marker=marker,label=f'{LABELS[arm]} (n=0)')
    ax.set(xlabel='City transit time (minutes)',ylabel='Sightseeing time (minutes)',title='Strictly valid plans; marker area reflects attraction count')
    handles,_=ax.get_legend_handles_labels()
    if handles:ax.legend(frameon=False)
    ax.grid(alpha=.18);export(fig,'valid_plan_tradeoffs')
    fig,ax=plt.subplots(figsize=(7,3.5))
    arms2=list(summary['ablation']['paired'])
    for i,arm in enumerate(arms2):
        s=summary['ablation']['paired'][arm];v=100*s['success_delta_full_minus_removed'];lo,hi=[100*x for x in s['success_delta_ci95']]
        ax.errorbar(v,i,xerr=[[max(0,v-lo)],[max(0,hi-v)]],fmt='o',color=COLORS[arm],capsize=4)
    extent=max(5,min(100,5+max(abs(100*v) for a in arms2 for v in summary['ablation']['paired'][a]['success_delta_ci95'])))
    ax.set_xlim(-extent,extent)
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
    subsets={
        'ShortTrip_Comparison_20261205.csv':[r for r in rows if r['experiment']=='main' and r['arm'] in ['ours','direct_model','chinatravel']],
        'ShortTrip_Ablation_20261205.csv':[r for r in rows if r['experiment']=='main' and r['ablation'] and r['arm'] not in ['direct_model','chinatravel']],
        'ShortTrip_Budget_20261205.csv':[r for r in rows if r['experiment']=='difficulty']}
    for name,subset in subsets.items():
        with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(subset)
    mainrows=[r for r in rows if r['experiment']=='main'];ablation=[r for r in mainrows if r['ablation'] and r['arm']!='chinatravel' and r['arm']!='direct_model']
    summary=dict(scheduled=len(rows),evaluated=sum(r['evaluated'] for r in rows),
        main={a:summarize([r for r in mainrows if r['arm']==a]) for a in ['ours','direct_model','chinatravel']},
        ablation=dict(arms={a:summarize([r for r in ablation if r['arm']==a]) for a in ['ours','no_model','no_extension','no_meal','no_visit']},
            paired={a:paired(ablation,a) for a in ['no_model','no_extension','no_meal','no_visit']}),
        difficulty={a:{str(b):summarize([r for r in rows if r['experiment']=='difficulty' and r['arm']==a and r['budget']==b])
                    for b in [1500,2500,4000,6000]} for a in ['ours','no_model']})
    summary['candidate_rows']=candidate_table(out,manifest)
    diagnostic_tables(out,manifest)
    full_ablation=[r for r in ablation if r['arm']=='ours' and r['evaluated']]
    summary['ablation']['full_system_module_exposure']=dict(
        model_sketch=sum(r['sketch_model_attempts']>0 for r in full_ablation),
        extended_search=sum(r['extended_ran'] for r in full_ablation),
        meal_refinement=sum(r['meal_stage_state']!='not_reached' for r in full_ablation),
        visit_refinement=sum(r['visit_stage_state']!='not_reached' for r in full_ablation))
    summary['main_by_split']={split:{a:summarize([r for r in mainrows if r['arm']==a and r['split']==split])
        for a in ['ours','direct_model','chinatravel']} for split in ['easy','medium','human']}
    summary['main_paired']={a:paired([r for r in mainrows if r['arm'] in ['ours',a]],a)
                            for a in ['direct_model','chinatravel']}
    # Unique physical model calls: shared extraction is counted once here.
    calls=[c for case in manifest['cases'] for f in (out/case['case']).glob('*/MODEL_CALLS.json') for c in read(f)]
    summary['actual_api_calls']=len(calls)
    summary['actual_api_error_calls']=sum(c.get('state')!='complete' for c in calls)
    summary['actual_tokens']={k:sum(c.get('usage',{}).get(k,0) or 0 for c in calls) for k in ['prompt_tokens','completion_tokens','total_tokens']}
    summary['state']='complete' if summary['evaluated']==summary['scheduled'] else 'in_progress'
    save(out/'SUMMARY.json',summary)
    if summary['state']!='complete':
        (out/'REPORT.md').write_text('# ShortTrip 补充实验：运行中\n\n'
            f"已完成评估 {summary['evaluated']}/{summary['scheduled']} 次。全部运行结束后生成最终统计和图表。\n\n"
            'TRIALS.csv 保留全部任务的当前状态；SUMMARY.json 的临时统计仅包含已完成评估的样本。\n',encoding='utf-8')
        print(json.dumps({'state':summary['state'],'evaluated':summary['evaluated'],'scheduled':summary['scheduled']}));return
    pct=lambda x:'—' if x is None else f'{100*x:.1f}%'
    num=lambda x:'—' if x is None else f'{x:.1f}'
    ablation_counts={(s['strict_success'],s['runs']) for s in summary['ablation']['arms'].values()}
    ablation_overview=(f'五种消融版本的严格通过数均为 {next(iter(ablation_counts))[0]}/{next(iter(ablation_counts))[1]}。'
                      if len(ablation_counts)==1 else '各消融版本的通过数和质量差值见下表。')
    same_budget_counts=all(summary['difficulty']['ours'][b]['strict_success']==summary['difficulty']['no_model'][b]['strict_success']
                           for b in summary['difficulty']['ours'])
    budget_overview=('预算测试中两个版本各档通过数相同。' if same_budget_counts else '两个版本的预算敏感性结果见预算实验表。')
    baseline_cap=sum(r.get('error')=='Shared model-call budget of 24 exceeded' for r in mainrows if r['arm']=='chinatravel')
    baseline_timeout=sum('timed out' in (r.get('error') or '').lower() for r in mainrows if r['arm']=='chinatravel')
    lines=['# ShortTrip 补充实验结果','',f"已评估 {summary['evaluated']}/{summary['scheduled']} 次规划运行。",'',
        '## 主要结果','',
        f"- 统一调用预算下，官方通过数：ShortTrip {summary['main']['ours']['official_success']}/90，ChinaTravel {summary['main']['chinatravel']['official_success']}/90，直接大模型 {summary['main']['direct_model']['official_success']}/90。",
        '- '+ablation_overview+'候选多样性、游览时间、交通时间和费用分配分别报告。',
        '- '+budget_overview,'',
        '## 实验设置','',
        '- 主实验：30 条请求（easy、medium、human 各 10 条，与原 12 条对比样本不重叠），三种方法分别重新运行 3 次。',
        '- 模块消融：上述样本中固定抽取 15 条，完整系统与关闭模型草图、扩展搜索、餐饮优化、游览优化的版本分别重复 3 次。完整系统的 45 次结果复用。',
        '- 预算难度：12 组固定路线，均为 1 人 2 天，预算 1500、2500、4000、6000 元；完整系统与纯程序草图版本分别重复 3 次，使用相同结构化需求。',
        '- 搜索预算 60 秒、候选上限 15、单次生成有效时限 90 秒、模型调用上限 24。模型为 deepseek-flash，temperature=0。',
        '- 严格成功要求同时通过官方格式、常识、硬约束和本项目的事实/结构化需求校验，并在生成时限内交付。官方通过数单独列出。',
        '- 重采样区间以请求或路线为单位；三次均成功比例另报告 Wilson 区间，不把 3 次重复当作 3 条独立请求。',
        '- 随机种子、样本索引、输入原文、代码哈希、模型调用与失败记录均保留。',
        '', '## 1. 模块消融','',
        '草图与扩展搜索重点比较候选数量和游览安排多样性；餐饮与游览优化重点比较费用及时间分配。成功率用于检查各版本的可行性。','',
        '| 版本 | 严格成功/45 | 官方通过/45 | 全部尝试耗时中位数（秒） |',
        '|---|---:|---:|---:|']
    for a,s in summary['ablation']['arms'].items():lines.append(f"| {LABELS[a]} | {s['strict_success']}/{s['runs']} | {s['official_success']}/{s['runs']} | {num(s['generation_median'])} |")
    exposure=summary['ablation']['full_system_module_exposure']
    lines+=['',f"完整系统的 45 次消融对照运行中，模型草图触发 {exposure['model_sketch']} 次，扩展搜索 {exposure['extended_search']} 次，餐饮优化 {exposure['meal_refinement']} 次，游览优化 {exposure['visit_refinement']} 次。"]
    lines+=['','完整系统减去消融版本的成功率差值（百分点）：','', '| 移除模块 | 差值 | 请求级 95% 区间 | 双方均成功次数 |','|---|---:|---:|---:|']
    for a,s in summary['ablation']['paired'].items():
        lo,hi=s['success_delta_ci95'];lines.append(f"| {LABELS[a]} | {num(100*s['success_delta_full_minus_removed'])} | [{num(100*lo)}, {num(100*hi)}] | {s['joint_success_runs']} |")
    lines+=['','双方均成功时的配对质量差值（完整系统减去消融版本；先在同一请求内平均，再跨请求平均）：','',
        '| 移除模块 | 总费用差（元） | 游览时长差（分钟） | 市内交通差（分钟） | 餐饮费用差（元） |',
        '|---|---:|---:|---:|---:|']
    for a,s in summary['ablation']['paired'].items():
        values=[num(s['metrics'][k]['delta_full_minus_removed']) for k in ['total_cost_cny','visit_minutes','city_transit_minutes','meal_cost_cny']]
        lines.append('| '+LABELS[a]+' | '+' | '.join(values)+' |')
    lines+=['','候选生成的配对变化（完整系统减去消融版本；候选按内部事实校验计数）：','',
        '| 移除模块 | 有效候选数差 | 不同游览安排数差 |', '|---|---:|---:|']
    for a in ['no_model','no_extension']:
        s=summary['ablation']['paired'][a]
        lines.append(f"| {LABELS[a]} | {num(s['metrics']['internally_valid_candidates']['delta_full_minus_removed'])} | {num(s['metrics']['distinct_visit_layouts']['delta_full_minus_removed'])} |")
    lines+=['','质量差异只在双方均成功的配对样本上计算，详见 SUMMARY.json 的 paired.metrics；区间跨过 0 的结果不能据此断言模块带来稳定提升。',
        '', '## 2. 扩大样本与重复运行','',
        '| 方法 | 严格成功/90 | 官方通过/90 | 严格成功率及 95% 区间 | 全部尝试端到端耗时中位数（秒） | 平均输入 token |',
        '|---|---:|---:|---|---:|---:|']
    for a,s in summary['main'].items():
        lo,hi=s['strict_ci95'];lines.append(f"| {LABELS[a]} | {s['strict_success']}/{s['runs']} | {s['official_success']}/{s['runs']} | {pct(s['strict_rate'])} [{pct(lo)}, {pct(hi)}] | {num(s['end_to_end_median'])} | {num(s['input_tokens_mean'])} |")
    lines+=['',f'本批 ChinaTravel 有 {baseline_cap} 次运行达到统一设定的 24 次模型调用上限，另有 {baseline_timeout} 次接口超时。严格口径额外要求地点与当前事实目录匹配，并检查进站缓冲、游览和用餐完整性。']
    lines+=['','重复稳定性按请求计数：','', '| 方法 | 0 次成功 | 1 次成功 | 2 次成功 | 3 次均成功 | 3 次均成功比例的 Wilson 95% 区间 |',
        '|---|---:|---:|---:|---:|---|']
    for a,s in summary['main'].items():
        h=s['repeat_success_histogram'];lo,hi=s['three_run_stability_wilson_ci95']
        lines.append(f"| {LABELS[a]} | {h.get('0',0)} | {h.get('1',0)} | {h.get('2',0)} | {h.get('3',0)} | [{pct(lo)}, {pct(hi)}] |")
    lines+=['','## 3. 预算约束难度','', '| 总预算（元） | 完整系统严格成功/36 | 纯程序草图严格成功/36 |','|---:|---:|---:|']
    for b in [1500,2500,4000,6000]:
        a=summary['difficulty']['ours'][str(b)];z=summary['difficulty']['no_model'][str(b)]
        lines.append(f"| {b} | {a['strict_success']}/{a['runs']} | {z['strict_success']}/{z['runs']} |")
    lines+=['','该实验测量预算金额变化下的求解表现。未完成全局最优求解，失败不能直接解释为问题无解；预算金额也不等同于跨城市一致的相对紧张程度。',
        '', '## 数据与图','',
        '- TRIALS.csv：每次运行一行，包含请求、约束数量、成功状态、耗时、token、费用、游览/交通/步行时间与模块执行状态。',
        '- CANDIDATES.csv：每个候选方案一行，包含来源、是否被选中、事实校验结果、费用和时间分配。',
        '- MODEL_CALLS.csv / MODULE_PHASES.csv / FAILURE_REASONS.csv / REQUESTS.csv：模型调用、模块耗时、约束失败明细与输入请求。',
        '- ShortTrip_Ablation_20261205.csv / ShortTrip_Comparison_20261205.csv / ShortTrip_Budget_20261205.csv：三组实验各自的数据视图；消融与主实验共享的 45 次完整系统结果保留在各自视图中。',
        '- SUMMARY.json：请求级区间、配对质量差异、重复成功次数分布、失败状态分布。',
        '- charts/：请求成功率热力图、预算折线及置信带、有效方案散点图、消融差异区间图、耗时箱线图（PNG 和可编辑 SVG）。',
        '', '详细比较口径、执行环境及复现命令见 PROTOCOL.md。',
        '', f"本批实际 API 调用 {summary['actual_api_calls']} 次，其中未成功调用 {summary['actual_api_error_calls']} 次；输入/输出 token：{summary['actual_tokens']['prompt_tokens']}/{summary['actual_tokens']['completion_tokens']}。",'']
    report_name='ShortTrip_Experiments_Report.md'
    (out/report_name).write_text('\n'.join(lines),encoding='utf-8')
    (out/'REPORT.md').write_text('# ShortTrip 补充实验\n\n'
        f"已完成 {summary['evaluated']}/{summary['scheduled']} 次规划与评估。\n\n"
        f'[实验结果报告]({report_name})\n',encoding='utf-8')
    if not args.no_plots:plots(out,rows,summary)
    print(json.dumps({'scheduled':len(rows),'evaluated':summary['evaluated'],'main':summary['main']},ensure_ascii=False))

if __name__=='__main__':main()
