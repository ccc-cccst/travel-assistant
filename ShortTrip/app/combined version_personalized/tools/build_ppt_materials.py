"""Build traceable PPT figures from actual archived data; no invented measurements."""
import argparse
import csv
from datetime import datetime
from html import escape
import json
from pathlib import Path
from statistics import mean,median
import textwrap
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Patch
from matplotlib import image as mpimg
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
WORKSPACE=ROOT.parents[1]
OUT=WORKSPACE/'experiment/汇报材料'
E1=WORKSPACE/'experiment/ShortTrip_P073/Campaign'
E5=WORKSPACE/'experiment/ShortTrip_P075/E5'
E6=WORKSPACE/'experiment/ShortTrip_P075/E6_E1'
PRIMARY=('direct','nesy','shorttrip')
LABELS={'direct':'单轮大模型','nesy':'ChinaTravel LLMNeSy','shorttrip':'ShortTrip','react':'ChinaTravel ReAct',
        'program':'纯程序','batch_core':'批量推荐','step_core':'逐站推荐'}
COLORS={'direct':'#718096','nesy':'#d99139','shorttrip':'#0b877b','react':'#7860aa',
        'program':'#718096','batch_core':'#0b877b','step_core':'#4278b8'}
COMPONENTS={'T':'交通负担','R':'日程密度','D':'白天利用','H':'住宿稳定','U':'景点不重复'}
plt.rcParams.update({'font.family':['Microsoft YaHei','DejaVu Sans'],'font.size':12,'axes.unicode_minus':False,
    'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False,'figure.facecolor':'#ffffff','text.color':'#17362b'})

def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,v): p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def md(p,s): p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding='utf-8')
def csvout(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));writer.writeheader();writer.writerows(rows)
def figsave(fig,folder,name):
    folder.mkdir(parents=True,exist_ok=True)
    for extension in ('png','svg'): fig.savefig(folder/(name+'.'+extension),dpi=200,facecolor=fig.get_facecolor())
    plt.close(fig)
def heading(fig,title,subtitle):
    fig.text(.04,.95,title,size=24,weight='bold');fig.text(.04,.905,subtitle,size=12,color='#536a61')
def box(ax,x,y,w,h,title,body,color='#0b877b',body_size=12):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.012,rounding_size=.016',fc='#f5f8f7',ec='#cedbd5'))
    ax.text(x+.025,y+h-.065,title,size=16,weight='bold',color=color,va='top')
    ax.text(x+.025,y+h-.14,body,size=body_size,linespacing=1.65,va='top')

def flow():
    out=OUT/'A_需求流转';spec=read(out/'REQUEST.json');job=read(out/'JOB.json');plan=read(out/'PLAN.json')
    ids=read(out/'IDENTITY.json');version=next(v for v in job['group']['versions'] if v['id']==ids['candidate']);arc=version['archive']
    metrics=arc['metrics'];assert arc['validation']['passed'] and plan['people_number']==2 and len(plan['itinerary'])==4
    activities=[(d['day'],a) for d in plan['itinerary'] for a in d['activities']]
    appointment=next(a for d,a in activities if d==2 and a.get('_lock')=='reservation')
    assert appointment['start_time']=='15:00' and appointment['end_time']=='16:00'
    trains=[(d,a) for d,a in activities if a['type']=='train'];assert len(trains)==2 and all(a['TrainID'].startswith('G') for _,a in trains)
    goals={g['field']:g for g in arc['goals']};assert all(goals[g]['status']=='matched' for g in ('experience_theme','cuisine'))
    rows=[{'原话或表单':'两个人 / 玩四天','确认字段':'people=2; days=4','实际安排':'2人，4个日期','结果':'对应一致'},
          {'原话或表单':'总预算不超过8000元','确认字段':'budget≤8000 CNY/group','实际安排':f"整团快照参考 {metrics['total_cost_cny']:.2f} 元",'结果':'快照预算通过'},
          {'原话或表单':'高铁往返；第四天返回南京','确认字段':'intercity_mode=高铁 / round_trip','实际安排':'; '.join(f"第{d}天 {a['TrainID']} {a['start_time']}–{a['end_time']}" for d,a in trains),'结果':'班次和返程日对应'},
          {'原话或表单':'想逛博物馆','确认字段':'experience_theme=博物馆 / soft','实际安排':'、'.join(p['name'] for p in goals['experience_theme']['matched_places']),'结果':'快照标签命中'},
          {'原话或表单':'品尝本帮菜','确认字段':'cuisine=本帮菜 / soft','实际安排':'第3天午餐 人和馆(肇嘉浜路店)','结果':'快照菜系标签命中'},
          {'原话或表单':'第2天15:00–16:00 上海博物馆预约','确认字段':'appointment / hard','实际安排':'第2天15:00–16:00 上海博物馆，预约已锁定','结果':'时段保留'},
          {'原话或表单':'表单日期 2026-11-27','确认字段':'start_date=2026-11-27 / form','实际安排':'2026-11-27—11-30','结果':'日期来自表单，非模型推断'}]
    csvout(out/'需求落实对应表.csv',rows);save(out/'CASE_EVIDENCE.json',{'identity':ids,'snapshot':arc['snapshot'],'snapshot_id':arc['snapshotId'],
          'model_provider':arc['modelProvider'],'from_model_sketch':arc['fromModelSketch'],'metrics':metrics,'validation':arc['validation'],'goals':arc['goals'],'pending':arc['pending']})
    fig=plt.figure(figsize=(16,9));heading(fig,'一条需求，进入可查看、可核验的行程','真实归档回放 · 南京 → 上海 · 2 人 / 4 天 · 同一 request、job 与 candidate')
    panels=[(.04,.51,.44,.34,'01_用户原话.png',(40,215,700,420),'① 原话输入'),
            (.52,.51,.44,.34,'02_需求确认.png',(35,850,710,1155),'② 条件确认'),
            (.04,.12,.23,.32,'03_要求落实.png',(15,0,515,965),'③ 偏好落实'),
            (.52,.12,.44,.32,'04_地图与时间线.png',(610,490,2390,1420),'④ 时间线与地图')]
    for x,y,w,h,name,(left,top,right,bottom),title in panels:
        ax=fig.add_axes([x,y,w,h]);im=mpimg.imread(out/name);ax.imshow(im);ax.set_xlim(left,right);ax.set_ylim(bottom,top);ax.set_aspect('equal');ax.axis('off')
        fig.text(x,y+h+.015,title,size=16,weight='bold',color='#0b877b')
    fig.text(.29,.39,'同一条要求，在不同环节对应',weight='bold',size=13)
    for y,t,c in [( .34,'2人 · 4天','#3456b3'),(.29,'8000元上限 → 3856元参考','#0b877b'),(.24,'博物馆 + 本帮菜已命中','#996215'),(.19,'第2天 15:00 预约保留','#9d4965')]:fig.text(.29,y,t,color=c,size=12)
    fig.text(.04,.055,'结论：需求没有停留在对话里，人数、费用、偏好与预约都能找到具体安排和核验依据。',size=14,weight='bold')
    fig.text(.04,.022,'截图为原网页局部裁切；完整原图、字段对应表与 JSON 同目录。价格与时刻基于冻结快照，不代表已预订。',size=10,color='#536a61')
    figsave(fig,out,'01_完整需求流转')
    md(out/'案例说明.md','# A｜完整需求流转\n\n'+spec['raw_text']+'\n\n'+
       '**PPT 结论：**需求没有停留在对话里，人数、预算、兴趣、菜系和固定预约都有对应安排；地图与时间线展示同一份方案。\n\n'+
       f"四张截图来自当前 8795 的同一真实归档，截图时间见 IDENTITY.json。产品数据是 {arc['snapshot']['profile']}，与 E1 的上游原始数据实验分开。云端模型参与需求理解与候选建议，本案例首推来自程序补全，不把它写成模型直接排出的首推。\n\n"+
       '预约核验通过、预算为快照参考。实际班次/房型/余房、指定日期价格与营业、景区内部步行仍需核对。图中极短接驳属于快照估时，不能宣传为实时导航精度。\n\n'+
       '## 原话—字段—安排\n\n| 原话或表单 | 确认字段 | 实际安排 | 结果 |\n|---|---|---|---|\n'+''.join('| '+' | '.join(str(v) for v in r.values())+' |\n' for r in rows)+
       '\n原始证据：REQUEST.json、JOB.json、PLAN.json、CASE_EVIDENCE.json。四联图的裁切范围可在 build_ppt_materials.py 的 flow() 中修改；SVG 中标题和标注可编辑，网页截图是独立栅格素材。\n')

def mechanism():
    out=OUT/'B_E5规划算法';fig=plt.figure(figsize=(16,9));heading(fig,'只改模型决策粒度，固定后面的规划链','E5 · 12 条固定需求 × 3 组 · 每条总预算 120 秒，模型阶段最多 45 秒')
    ax=fig.add_axes([.04,.13,.92,.71]);ax.set_xlim(0,1);ax.set_ylim(0,1);ax.axis('off')
    box(ax,.01,.32,.18,.40,'相同确认输入','需求与候选范围\n营业窗、接驳参考\n预约与可用日期')
    for y,arm,title,desc in [(.69,'step_core','逐站推荐','模型选 A → 再选 B → …'),(.39,'batch_core','批量推荐','一次给出全部核心景点'),(.09,'program','纯程序参照','不请求模型推荐景点')]:
        box(ax,.27,y,.32,.22,title,desc,COLORS[arm])
        ax.add_patch(FancyArrowPatch((.20,.52),(.26,y+.11),arrowstyle='-|>',mutation_scale=15,color='#889e94'))
        ax.add_patch(FancyArrowPatch((.61,y+.11),(.69,.52),arrowstyle='-|>',mutation_scale=15,color='#889e94'))
    box(ax,.70,.20,.28,.64,'相同程序补全','班次、酒店、餐馆与时刻\n↓\n相同独立核验与选优\n↓\n首份合格 + 最终方案')
    fig.text(.04,.075,'同时追踪：模型调用与 token → 建议被接纳 → 形成合格候选 → 是否成为首推。',size=15,weight='bold')
    fig.text(.04,.035,'模型建议失效或未胜出时保留程序回退；不把回退产生的相同结果归功于模型建议。事实准备时间单列。',size=11,color='#536a61')
    figsave(fig,out,'02_决策粒度机制')
    md(out/'机制说明.md','# B｜决策粒度机制\n\n核心干预是相同空位上的推荐调用粒度。图为实验流程，不是已取得提速的结果。两种模型组共享相同营业窗和接驳参考，程序补全、核验与选优完全共用。\n\n保留纯程序候选，因此必须报告模型建议真正产生多少候选及首推；若未采用，结论只能是模型开销不同。\n\n脚本：tools/run_ppt_e5_v2.py；控制检查：experiment/ShortTrip_P075/E5_CONTROL_CHECK.json。\n')

def opening():
    out=OUT/'D_E1整体对照';uid='m20241028165022784704';base=E1/'deepseek'/uid
    plan=read(base/'direct/PLAN_RAW.json');row=read(base/'direct/ROW.json')
    train=plan['itinerary'][-1]['activities'][-1];arrival=train['transports'][-1]['end_time']
    assert train['start_time']=='15:37' and arrival=='15:44'
    first=plan['itinerary'][0]['activities'][0];assert first['tickets']==3 and first['price']==452.8 and first['cost']==452.8
    fig=plt.figure(figsize=(16,9));heading(fig,'攻略生成了，却可能赶不上返程','E1 同批真实样本 · 重庆 → 武汉两天 · 3 人 · 指定漫心酒店 · 单轮 DeepSeek 输出')
    ax=fig.add_axes([.04,.15,.92,.69]);ax.set_xlim(0,1);ax.set_ylim(0,1);ax.axis('off')
    box(ax,.01,.15,.43,.70,'时间衔接冲突','返程火车发车           15:37\n步行抵达车站           15:44\n\n到达车站比发车晚 7 分钟','#a74c41',18)
    box(ax,.51,.15,.47,.70,'费用没有按人数汇总','去程票价      ¥452.80 / 人\n票数             3 张\n输出费用      ¥452.80\n应计入         ¥1,358.40','#a74c41',18)
    fig.text(.04,.105,f"模型 {row['elapsed_s']:.1f} 秒就返回了完整结构，官方核验仍未通过。",size=18,weight='bold')
    fig.text(.04,.06,'项目切入点：把自然语言要求转成可核验条件，核对衔接与费用，再让用户比较和调整。',size=15)
    fig.text(.04,.025,'此例说明这次输出的具体问题，不代表所有通用模型都不能规划。来源为 E1 同一批需求，未重新挑题生成。',size=10,color='#536a61')
    figsave(fig,out,'07_开场问题案例卡')
    save(out/'开场案例证据.json',{'uid':uid,'source':str(base),'model_seconds':row['elapsed_s'],'return_activity':train,'outbound_activity':first,'official_grade':row['grades']})
    md(out/'开场案例说明.md',f'# D7｜开场真实问题\n\n**PPT 结论：**生成完整文本不等于可直接执行。本例在 {row["elapsed_s"]:.1f} 秒内返回行程，但按自己安排的接驳会在发车后 7 分钟到站，去程总费用还少计了两张票。\n\n来自 E1 固定样本 {uid}，原始位置 {base}/direct/PLAN_RAW.json。官方硬约束通过，常识未通过；因此不能把“硬约束通过”单独说成行程可执行。这里用原始条目直接说明问题，不依赖主观低分。\n\n开场讲约 25 秒即可，完整统计在结尾呈现。\n')

def mean_or_none(values):
    values=[v for v in values if v is not None];return mean(values) if values else None
def med(values):
    values=[v for v in values if v is not None];return median(values) if values else None
def num(v,d=1):return '—' if v is None else f'{v:,.{d}f}'
def eligible(row,limit):return row.get('first_eligible_s') is not None and row['first_eligible_s']<=limit

def score_figure():
    out=OUT/'C_E6体验评价';out.mkdir(parents=True,exist_ok=True)
    scores=read(E6/'SCORES.json');summary=read(E6/'SUMMARY.json')['deepseek'];ids=summary['common_scored_ids']
    selected=[r for r in scores if r['provider']=='deepseek' and r['uid'] in ids and r['method'] in PRIMARY]
    assert len(selected)==len(ids)*3
    csvout(out/'E1_五项评分_共同样本.csv',[{'uid':r['uid'],'method':r['method'],'official_pass':r['official_pass'],'Q':r['Q'],
         **{k:r['components'].get(k,{}).get('score') for k in COMPONENTS},**r['metrics']} for r in selected])
    fig=plt.figure(figsize=(16,9));heading(fig,'把“行程好不好”拆成五项可解释的安排特征',f'E6 · 同题且三方都有分 n={len(ids)} · 原评分包与原权重 · 柱越高，该规则得分越高')
    ax=fig.add_axes([.07,.24,.62,.57]);x=np.arange(5);width=.24
    for j,m in enumerate(PRIMARY):
        mm=summary['methods'][m];values=[mm['common_components'][k] for k in COMPONENTS]
        if values and all(v is not None for v in values):
            bars=ax.bar(x+(j-1)*width,values,width,color=COLORS[m],label=LABELS[m]);ax.bar_label(bars,fmt='%.1f',fontsize=10,padding=3)
    ax.set_xticks(x,list(COMPONENTS.values()));ax.set_ylim(0,110);ax.set_yticks([0,25,50,75,100]);ax.set_ylabel('规则评分 / 100');ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
    ax.legend(loc='upper left',bbox_to_anchor=(0,1.17),ncol=3,frameon=False,fontsize=11)
    fig.text(.73,.79,'同题 Q / 官方通过',size=15,weight='bold')
    for j,m in enumerate(PRIMARY):
        rr=[r for r in selected if r['method']==m];mm=summary['methods'][m]
        fig.text(.73,.70-j*.14,LABELS[m],size=13,color=COLORS[m],weight='bold')
        fig.text(.73,.65-j*.14,f"Q {num(mm['common_Q_mean'])}  ·  {sum(r['official_pass'] is True for r in rr)}/{len(rr)} 通过",size=13)
    fig.text(.07,.15,'权重：交通 25% · 密度 25% · 白天 15% · 住宿 15% · 不重复 20%',size=13)
    fig.text(.07,.095,'分数解释安排特征；能否执行仍看官方核验。高分文本也可能存在交通或费用错误。',size=16,weight='bold')
    fig.text(.07,.045,'Q 不等于用户满意度；不含完整语义偏好和景区内部步行。共同合格同题的体验比较另列，缺分不填零。',size=11,color='#536a61')
    figsave(fig,out,'04_五项体验评分')
    md(out/'体验评分说明.md','# C4｜五项体验评分\n\n**PPT 结论：**把交通负担、日程密度、白天利用、住宿稳定、景点不重复分别展示，能解释差异；单个 Q 不能替代可执行性。\n\n'+
       f'同题且三方可评分 {len(ids)} 条。各方法 Q 均值：'+ '；'.join(LABELS[m]+' '+num(summary['methods'][m]['common_Q_mean']) for m in PRIMARY)+'。排名按这批真实结果报告。\n\n'+
       f"三方共同官方通过 {len(summary['all_three_official_valid_ids'])} 条；ChinaTravel / ShortTrip 双方通过 {len(summary['nesy_shorttrip_valid_pairs']['ids'])} 条。\n\n"+
       f'原评分逐项证据及可展开 HTML：{E6}。E1 与 E5 分开评分，不混合均值。\n')

def comparison_case():
    out=OUT/'C_E6体验评价';uid='m20241028165022784704';base=E1/'deepseek'/uid
    methods=('nesy','shorttrip');plans={m:read(base/m/'PLAN_RAW.json') for m in methods}
    scores={r['method']:r for r in read(E6/'SCORES.json') if r['provider']=='deepseek' and r['uid']==uid}
    assert all(scores[m]['official_pass'] for m in methods)
    pois={p['name']:p['position'] for p in read(WORKSPACE/'ChinaTravel/chinatravel/environment/database/poi/wuhan/poi.json')}
    timeline=[];points=[]
    def minutes(s):h,m=map(int,s.split(':'));return h*60+m
    for m,plan in plans.items():
        for day in plan['itinerary']:
            for i,a in enumerate(day['activities']):
                timeline.append({'method':m,'day':day['day'],'type':a['type'],'name':a.get('position') or str(a.get('start'))+' → '+str(a.get('end')),
                                 'begin':a['start_time'],'end':a['end_time']})
                for leg in a.get('transports',[]):timeline.append({'method':m,'day':day['day'],'type':'transfer','name':leg['start']+' → '+leg['end'],'begin':leg['start_time'],'end':leg['end_time']})
                name=a.get('position') or (a.get('end') if day['day']==1 else a.get('start'))
                if name in pois:points.append({'method':m,'day':day['day'],'order':i+1,'name':name,'lat':pois[name][0],'lon':pois[name][1],'type':a['type']})
    csvout(out/'同题时间线.csv',timeline);csvout(out/'同题地点.csv',points)
    metricrows=[{'method':m,'Q':scores[m]['Q'],'official_pass':True,**scores[m]['metrics']} for m in methods];csvout(out/'同题案例指标.csv',metricrows)
    fig=plt.figure(figsize=(16,9));heading(fig,'少一些接驳，需要多少费用代价？','同题武汉两天 / 3人 / 指定酒店 · 双方均通过官方核验 · 这是一个案例，不是总体平均')
    axes=[fig.add_axes([.055,.40,.24,.40]),fig.add_axes([.35,.40,.24,.40])]
    bounds=[min(p[k] for p in points) for k in ('lon','lat')]+[max(p[k] for p in points) for k in ('lon','lat')]
    for ax,m in zip(axes,methods):
        for day,style in ((1,'-'),(2,'--')):
            pp=[p for p in points if p['method']==m and p['day']==day]
            ax.plot([p['lon'] for p in pp],[p['lat'] for p in pp],style,color=COLORS[m],lw=1.4,alpha=.65)
            for p in pp:
                ax.scatter(p['lon'],p['lat'],s=120,marker='s' if p['type']=='accommodation' else 'o',color=COLORS[m],zorder=3)
        named={p['name']:p for p in points if p['method']==m}
        for name,label,offset in [('武汉天河国际机场','天河机场',(7,-12)),
                                  ('武汉黄鹤楼首义广场漫心酒店','指定酒店',(-45,-10)),
                                  ('汉口江滩','汉口江滩',(6,7)),('府河湿地','府河湿地',(6,7)),
                                  ('黄鹤楼','黄鹤楼 / 户部巷',(-105,18))]:
            if name in named:
                p=named[name];ax.annotate(label,(p['lon'],p['lat']),xytext=offset,textcoords='offset points',fontsize=9,
                                         arrowprops={'arrowstyle':'-','color':'#9aaba3'},color='#17362b')
        ax.set_title(LABELS[m],color=COLORS[m],weight='bold');ax.set_xlim(bounds[0]-.015,bounds[2]+.015);ax.set_ylim(bounds[1]-.015,bounds[3]+.015)
        ax.set_aspect(1/np.cos(np.deg2rad(30.6)));ax.ticklabel_format(useOffset=False);ax.tick_params(labelsize=8);ax.grid(alpha=.2)
    fig.text(.055,.36,'真实地点坐标；实线第1天、虚线第2天，表示游览顺序，不是道路导航。方块为酒店。',size=10,color='#536a61')
    headers=['指标','ChinaTravel','ShortTrip'];rows=[]
    for name,key in [('接驳 / 分钟','transport_minutes'),('接驳步行 / 分钟','walking_minutes'),('游览 / 分钟','attraction_minutes'),('整团参考 / 元','total_cost')]:rows.append([name,num(scores['nesy']['metrics'][key],0),num(scores['shorttrip']['metrics'][key],0)])
    rows.append(['体验 Q',num(scores['nesy']['Q']),num(scores['shorttrip']['Q'])])
    ax=fig.add_axes([.63,.42,.33,.36]);ax.axis('off');table=ax.table(cellText=rows,colLabels=headers,cellLoc='center',bbox=[0,0,1,1],colWidths=[.43,.29,.28]);table.auto_set_font_size(False);table.set_fontsize(12)
    for (r,c),cell in table.get_celld().items():cell.set_edgecolor('#dce5e0');cell.set_facecolor('#eaf4ef' if r==0 else '#ffffff')
    kind={'attraction':'#0b877b','transfer':'#487aba','breakfast':'#d99139','lunch':'#d99139','dinner':'#d99139','accommodation':'#ced5d1','train':'#a7a7b0','airplane':'#a7a7b0'}
    ax=fig.add_axes([.12,.15,.83,.15])
    for n,(m,d) in enumerate(( (m,d) for m in methods for d in (1,2))):
        for item in [x for x in timeline if x['method']==m and x['day']==d]:
            start,end=minutes(item['begin'])/60,minutes(item['end'])/60
            if end>=start:ax.barh(3-n,end-start,left=start,height=.6,color=kind[item['type']],edgecolor='white',linewidth=.4)
    ax.set_yticks(range(4),[f'{"CT" if m=="nesy" else "ShortTrip"} 第{d}天' for m,d in reversed([(m,d) for m in methods for d in (1,2)])],fontsize=10)
    ax.set_xlim(6,24);ax.set_xticks([6,9,12,15,18,21,24],['06:00','09:00','12:00','15:00','18:00','21:00','24:00']);ax.tick_params(labelsize=10);ax.grid(axis='x',alpha=.15)
    handles=[Patch(color=kind[k],label=v) for k,v in [('attraction','游览'),('transfer','接驳'),('lunch','用餐'),('accommodation','住宿'),('train','城际')]]
    fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.52,.08),ncol=5,frameon=False,fontsize=10)
    old,new=scores['nesy']['metrics'],scores['shorttrip']['metrics']
    conclusion=f"本例接驳少 {old['transport_minutes']-new['transport_minutes']:.0f} 分钟，步行少 {old['walking_minutes']-new['walking_minutes']:.0f} 分钟，参考费用增加 {new['total_cost']-old['total_cost']:.0f} 元；游览同为 {new['attraction_minutes']:.0f} 分钟。"
    fig.text(.055,.04,conclusion,size=14,weight='bold');figsave(fig,out,'05_同题地图与时间线')
    md(out/'同题案例说明.md','# C5｜同题地图与时间线\n\n**PPT 结论：**'+conclusion+'\n\n'+f'选择理由：双方均通过官方核验，有明显交通差异，也有费用代价，适合解释取舍。UID={uid}。\n\n'+
       '地图坐标来自上游冻结 poi/wuhan/poi.json，顺序连线不作为真实导航路线。灰色为住宿或城际，空白时间没有自动当成游览。完整地点顺序和每段交通见 CSV 及评分 HTML。\n\n'+f'原始规划：{base}；原始评分：{E6}。\n')

def e5_results():
    out=OUT/'B_E5规划算法';rows=read(E5/'ROWS.json');assert len(rows)==36
    assert len({(r['uid'],r['method']) for r in rows})==36
    arms=('program','step_core','batch_core');cases=read(E5/'CASES.json')['cases']
    score_root=WORKSPACE/'experiment/ShortTrip_P075/E6_E5';scores=read(score_root/'SCORES.json')
    lookup={(r['uid'],r['method']):r for r in scores}
    common=[c['uid'] for c in cases if all(lookup[(c['uid'],m)]['official_pass'] is True and lookup[(c['uid'],m)]['Q'] is not None for m in arms)]
    per=[]
    for r in rows:
        s=lookup[(r['uid'],r['method'])];rr={k:v for k,v in r.items() if k not in ('recommended','grades','phase_seconds','model_proposal_rejections')}
        rr.update(Q=s['Q'],official_final=s['official_pass'],eligible_120=eligible(r,120),**s['metrics'],
                  **{'phase_'+k:v for k,v in r.get('phase_seconds',{}).items()})
        per.append(rr)
    csvout(out/'E5_逐题完整指标.csv',per)
    summary=[]
    for m in arms:
        rr=[r for r in rows if r['method']==m];usage=[r for r in rr if not r.get('usage_incomplete')]
        cr=[lookup[(uid,m)] for uid in common]
        summary.append({'arm':m,'label':LABELS[m],'n':len(rr),'official_120':sum(eligible(r,120) for r in rr),
          'first_median_s':med([r.get('first_eligible_s') for r in rr if eligible(r,120)]),
          'final_median_s':med([r.get('elapsed_s') for r in rr]),'model_wait_median_s':med([r.get('model_wait_s') for r in rr]),
          'usage_n':len(usage),'calls_median':med([r.get('model_calls') for r in usage]),
          'input_median':med([r.get('input_tokens_observed') for r in usage]),'output_median':med([r.get('output_tokens_observed') for r in usage]),
          'product_verified':sum(r.get('verified_candidates',0)>0 for r in rr),
          'accepted_cases':sum(r.get('model_proposals_accepted',0)>0 for r in rr),
          'model_candidate_cases':sum(r.get('model_candidates',0)>0 for r in rr),
          'model_selected_cases':sum(r.get('model_candidates_selected',False) for r in rr),'common_valid_n':len(cr),
          'common_Q':mean_or_none([r['Q'] for r in cr]),
          **{k:mean_or_none([r['metrics'].get(k) for r in cr]) for k in ('total_cost','transport_minutes','walking_minutes','attraction_minutes')}})
    csvout(out/'E5_汇总.csv',summary);save(out/'E5_汇总.json',summary)
    fig=plt.figure(figsize=(16,9));heading(fig,'减少模型调用后，实际拿到了什么？','E5 · 同题12条、三组各一次 · 模型45秒 / 规划120秒 · 事实与程序补全相同')
    ax=fig.add_axes([.07,.47,.26,.32]);x=np.arange(3);w=.32
    ax.bar(x-w/2,[r['first_median_s'] or 0 for r in summary],w,color=[COLORS[r['arm']] for r in summary],label='首份官方合格')
    ax.bar(x+w/2,[r['final_median_s'] or 0 for r in summary],w,color=[COLORS[r['arm']] for r in summary],alpha=.30,label='最终结束（所有）')
    for i,r in enumerate(summary):
        ax.text(i-w/2,(r['first_median_s'] or 0)+2,num(r['first_median_s']),ha='center',size=9)
        ax.text(i+w/2,(r['final_median_s'] or 0)+2,num(r['final_median_s']),ha='center',size=9)
    ax.set_xticks(x,[r['label'] for r in summary]);ax.set_ylabel('秒，中位数');ax.legend(frameon=False,fontsize=9);ax.set_ylim(0,max(125,max((r['final_median_s'] or 0) for r in summary)*1.2));ax.set_title('等待：成功数量一起看',weight='bold')
    ax=fig.add_axes([.38,.45,.26,.34]);ax.axis('off');table=ax.table(cellText=[[r['label'],num(r['calls_median'],0),num((r['input_median'] or 0)+(r['output_median'] or 0),0) if r['usage_n'] else '—'] for r in summary],
        colLabels=['方法','调用','总token'],cellLoc='center',bbox=[0,.2,1,.8],colWidths=[.36,.22,.42]);table.auto_set_font_size(False);table.set_fontsize(12)
    ax.set_title('模型开销中位数',weight='bold');ax.text(0,.05,'输入/输出 token 和完整 usage 数见 CSV',fontsize=9)
    ax=fig.add_axes([.69,.45,.27,.34]);ax.axis('off');table=ax.table(cellText=[[r['label'],f"{r['official_120']}/12",f"{r['model_selected_cases']}/12"] for r in summary],
        colLabels=['方法','官方合格','模型首推'],cellLoc='center',bbox=[0,.2,1,.8]);table.auto_set_font_size(False);table.set_fontsize(12);ax.set_title('产出与真实采用',weight='bold')
    fig.text(.05,.35,f'三组最终共同通过且可评分：n={len(common)}。以下质量只用这些同题。',size=13,weight='bold')
    qrows=[[r['label'],num(r['total_cost'],0),num(r['transport_minutes'],0),num(r['walking_minutes'],0),num(r['attraction_minutes'],0),num(r['common_Q'])] for r in summary]
    ax=fig.add_axes([.05,.15,.91,.16]);ax.axis('off');table=ax.table(cellText=qrows,colLabels=['方法','整团参考 / 元','接驳 / 分钟','接驳步行 / 分钟','游览 / 分钟','Q'],cellLoc='center',bbox=[0,0,1,1]);table.auto_set_font_size(False);table.set_fontsize(11)
    step,batch=summary[1:]
    sentence=f"逐站→批量：调用中位 {num(step['calls_median'],0)}→{num(batch['calls_median'],0)}；结束耗时 {num(step['final_median_s'])}→{num(batch['final_median_s'])} 秒；官方合格 {step['official_120']}→{batch['official_120']}/12。"
    fig.text(.05,.09,sentence,size=14,weight='bold');fig.text(.05,.04,'未采用的模型建议不能算作质量收益。冻结的是 E1 结构化输入，房型仍仅记录；官方核验单列。',size=11,color='#536a61')
    figsave(fig,out,'03_E5性能与质量')
    md(out/'E5结果解读.md','# B3｜E5 实测结果\n\n**PPT 主句：**'+sentence+'\n\n'+
       f"模型成为首推的案例：逐站 {step['model_selected_cases']}/12，批量 {batch['model_selected_cases']}/12。三组共同官方通过且有体验分 {len(common)} 条。\n\n"+
       '这里从冻结结构化输入开始，不计需求提取。每臂进程、路由缓存相互隔离；共同事实和路由参考准备单列。最终结束包括模型阶段、补全、核验与选优。阶段计时可能包含内部工作，不把不同范围直接堆叠。\n\n'+
       '只有模型建议真正进入候选或首推时，才能讨论建议对行程的影响；否则观察到的是调用开销和程序回退。不能把“调用更少”直接说成“规划质量更好”。\n\n'+f'完整运行 {E5}；原评分 {score_root}；全部输入、日志与失败均保留。\n')

def overall():
    out=OUT/'D_E1整体对照';rows=read(E1/'ROWS.json');assert len(rows)==72
    assert len({(r['provider'],r['uid'],r['method']) for r in rows})==72
    cases=read(WORKSPACE/'experiment/ShortTrip_P072/CASES.json')['cases'];local_ids={c['uid'] for c in cases if c['local_pair']}
    flat=[]
    for r in rows:
        g=r.get('grades',{}).get('PLAN_RAW.json',{});f={k:r.get(k) for k in ('provider','uid','method','level','seconds_limit','state','elapsed_s','first_observed_s','first_eligible_s','model_calls','input_tokens_observed','output_tokens_observed','usage_incomplete')}
        f.update(final_official_pass=g.get('pass'),eligible_300=eligible(r,300),**g.get('metrics',{}));flat.append(f)
    csvout(out/'E1_完整逐题结果.csv',flat)
    summary=[]
    for provider,subset,tag in [('deepseek',rows,'云端12题'),('deepseek',[r for r in rows if r['uid'] in local_ids],'云端同题6'),('qwen',rows,'本地同题6')]:
        for method in (*PRIMARY,'react'):
            rr=[r for r in subset if r['provider']==provider and r['method']==method]
            usage=[r for r in rr if not r.get('usage_incomplete') and r.get('input_tokens_observed') is not None]
            success=[r for r in rr if eligible(r,300)]
            summary.append({'比较':tag,'模型':provider,'方法':LABELS[method],'method':method,'n':len(rr),
              '最终官方通过':sum(r.get('grades',{}).get('PLAN_RAW.json',{}).get('pass') is True for r in rr),
              '300秒内合格':len(success),'成功首份中位秒':med([r['first_eligible_s'] for r in success]),
              '300秒主窗观测中位秒':med([min(r['elapsed_s'],300) for r in rr]),'最终实际中位秒':med([r['elapsed_s'] for r in rr]),
              '完整usage_n':len(usage),'调用中位':med([r['model_calls'] for r in usage]),
              '输入token中位':med([r['input_tokens_observed'] for r in usage]),'输出token中位':med([r['output_tokens_observed'] for r in usage]),
              '超时':sum(r['state']=='outer_timeout' for r in rr),'异常':sum(r['state']=='error' for r in rr)})
    csvout(out/'E1_综合汇总.csv',summary);save(out/'E1_综合汇总.json',summary)
    fig=plt.figure(figsize=(16,9));heading(fig,'整体结果：同时看交付、等待和模型开销','E1 · 官方联合核验 · 云端12题×4方法，本地同题6题×4方法 · 主比较窗300秒')
    selected=[r for r in summary if r['比较'] in ('云端12题','本地同题6') and r['method'] in PRIMARY]
    cells=[]
    for r in selected:
        cells.append([('云端' if r['模型']=='deepseek' else '本地')+'\n'+r['方法'],f"{r['300秒内合格']}/{r['n']}",
          num(r['成功首份中位秒']),num(r['300秒主窗观测中位秒']),num(r['调用中位'],0),
          num(r['输入token中位'],0),num(r['输出token中位'],0),f"{r['完整usage_n']}/{r['n']}"])
    ax=fig.add_axes([.04,.34,.92,.49]);ax.axis('off')
    table=ax.table(cellText=cells,colLabels=['方法','300s合格','首份 / 秒\n成功样本','主窗观测 / 秒\n所有样本','调用中位','输入token\n中位','输出token\n中位','usage完整'],
                   cellLoc='center',bbox=[0,0,1,1],colWidths=[.23,.09,.115,.125,.08,.10,.10,.09])
    table.auto_set_font_size(False);table.set_fontsize(11)
    for (r,c),cell in table.get_celld().items():cell.set_edgecolor('#dce5e0');cell.set_facecolor('#eaf4ef' if r==0 else '#f6f9f8' if r%3==0 else '#fff')
    cloud={r['method']:r for r in summary if r['比较']=='云端12题'}
    statement=f"300秒内官方合格：单轮 {cloud['direct']['300秒内合格']}/12，ChinaTravel {cloud['nesy']['300秒内合格']}/12，ShortTrip {cloud['shorttrip']['300秒内合格']}/12。"
    fig.text(.04,.255,statement,size=16,weight='bold')
    fig.text(.04,.20,'开销下降与约束覆盖分别判断；本地配置的失败也保留，不能只比较成功方案的速度。',size=14)
    fig.text(.04,.125,'主窗观测 = min(实际结束, 300秒)，包含失败；首份仅统计本方法成功样本，不直接推导成配对提速率。',size=11,color='#536a61')
    fig.text(.04,.08,'云端12题与本地6题样本数不同；同题6条部署对照、ReAct、1800秒长窗、实际最终耗时和质量另见CSV。',size=11,color='#536a61')
    fig.text(.04,.035,'token 只汇总有完整 usage 的运行，缺失显示 —。未把超时或失败当成零调用、零开销。',size=11,color='#536a61')
    figsave(fig,out,'06_整体对照结果表')
    # Save common-success paired quantities without selecting different samples per method.
    paired=[]
    by={(r['provider'],r['uid'],r['method']):r for r in rows}
    for c in cases:
        a,b=[by[('deepseek',c['uid'],m)] for m in ('nesy','shorttrip')]
        if all(eligible(r,300) for r in (a,b)):
            paired.append({'uid':c['uid'],'nesy_first_s':a['first_eligible_s'],'shorttrip_first_s':b['first_eligible_s'],'first_delta_s':b['first_eligible_s']-a['first_eligible_s'],
                           'nesy_final_s':a['elapsed_s'],'shorttrip_final_s':b['elapsed_s']})
    if paired:csvout(out/'E1_共同合格配对耗时.csv',paired)
    long=[r for r in flat if r['seconds_limit']==1800];csvout(out/'E1_1800秒长窗.csv',long)
    md(out/'整体结果解读.md','# D6｜整体对照\n\n**PPT 主句：**'+statement+'\n\n'+
       '主表分别报告交付、等待和模型开销，不能由其中一项宣布“综合性能最优”。本地同题对照和 ReAct 保留在完整 CSV 中。\n\n'+
       f'ChinaTravel / ShortTrip 在300秒内共同交付的同题 {len(paired)} 条，其配对耗时另附 CSV。\n\n'+
       '官方核验用上游固定版本；各方法等同适用的房型数字类型转换已在原始 ROW 记录。最终官评与首份可交付是不同指标，完整逐题表保留两者。\n\n'+
       '完整 usage 样本才进入 token 中位数；长窗的最终耗时独立报告。质量引用 E6，采用共同合格同题，不把无行程当成质量0分。\n')

def index():
    items=[('A_需求流转','01_完整需求流转','① 完整需求流转'),('B_E5规划算法','02_决策粒度机制','② 决策粒度机制'),
           ('B_E5规划算法','03_E5性能与质量','③ E5 性能与质量'),('C_E6体验评价','04_五项体验评分','④ 五项体验评分'),
           ('C_E6体验评价','05_同题地图与时间线','⑤ 同题地图与时间线'),('D_E1整体对照','06_整体对照结果表','⑥ 整体对照结果表'),
           ('D_E1整体对照','07_开场问题案例卡','⑦ 开场问题案例卡')]
    progress={'E1':read(E1/'PROGRESS.json'),'E5':read(E5/'PROGRESS.json') if (E5/'PROGRESS.json').exists() else {'done':0,'total':36}}
    done=all((OUT/folder/(file+'.png')).exists() for folder,file,_ in items)
    text='# ShortTrip 汇报材料入口\n\n'+('七张核心图表已生成，实测结论与核查见各包说明。' if done else '正在制作。已完成的图表可先查看，未完成项不填预期数值。')+'\n\n'
    text+='| 材料 | 文件 | 状态 |\n|---|---|---|\n';html=['<h1>ShortTrip · 汇报材料</h1>','<p>七张核心图表 · 原始证据与可复现脚本 · 真实实测</p>']
    for folder,file,title in items:
        exists=(OUT/folder/(file+'.png')).exists();rel=f'{folder}/{file}'
        text+=f'| {title} | [{file}.png]({rel}.png) · [SVG]({rel}.svg) | '+('已生成' if exists else '待实验完成')+' |\n'
        html.append(f'<section><h2>{title}</h2>'+ (f'<a href="{rel}.png"><img src="{rel}.png"></a><p><a href="{rel}.svg">可编辑 SVG</a></p>' if exists else '<p>待实验完成，不使用预期数据填充。</p>')+'</section>')
    text+='\n## 阅读次序\n\n开场用⑦（25秒）；A用①（45秒）；机制与算法用②③（60秒）；体验用④⑤（60秒）；结尾用⑥（50秒）。其余时间留给背景、总体架构和结尾。可以拆并页面，不要求一图一页。\n\n'
    text+='## 文件与证据\n\n- A：四张原网页截图、请求/候选 JSON、需求落实 CSV。\n- B：36次完整记录、各臂调用/采用日志、汇总与逐题 CSV。\n- C：E1、E5 分别评分的 HTML、每项算分依据与原行程，路径见下方。\n- D：72次完整表、云端/本地同题6条表、ReAct、1800秒长窗、失败和配对耗时。\n\n'
    for suite in ('E1','E5'):
        rel=f'../ShortTrip_P075/E6_{suite}/体验评分对照.html'
        text+=f'- [E6 · {suite} 逐条可展开评分]({rel})\n';html.append(f'<p><a href="{rel}">E6 · {suite} 逐条可展开评分</a></p>')
    text+='\n生成脚本：ShortTrip-Fusion-Dev/combined version_personalized/tools/build_ppt_materials.py；截图脚本 capture_ppt_flow.cjs；正式运行脚本 run_ppt_e5_v2.py、score_ppt_experience.py。所有路径相对项目总目录。\n\n'
    text+='图表中的网页素材为原始截图；SVG 图表文字与几何元素可编辑。地图案例连线是顺序示意，完整产品界面截图另附。\n'
    md(OUT/'02_材料索引.md',text)
    md(OUT/'index.html','<!doctype html><html lang="zh"><meta charset="utf-8"><title>ShortTrip 汇报材料</title><style>body{font:16px/1.6 system-ui,"Microsoft YaHei";max-width:1250px;margin:40px auto;color:#17362b;background:#f3f6f4;padding:20px}section{background:white;padding:20px;border-radius:14px;margin:25px 0}img{width:100%}a{color:#087e73}</style><main>'+''.join(html)+'</main></html>')
    save(OUT/'交付状态.json',{'updated_at':datetime.now().astimezone().isoformat(),'figures_generated':sum((OUT/f/(n+'.png')).exists() for f,n,_ in items),'expected_figures':7,'all_figures':done,'experiments':progress})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--prepare',action='store_true');p.add_argument('--e1-final',action='store_true');p.add_argument('--final',action='store_true');a=p.parse_args()
    flow();mechanism();opening()
    if a.e1_final or a.final:score_figure();comparison_case();overall()
    if a.final:e5_results()
    index()
    print(OUT)
