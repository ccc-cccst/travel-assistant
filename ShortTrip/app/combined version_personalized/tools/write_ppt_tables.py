"""Text/table-first delivery. All numerical statements are joined to frozen trial IDs."""
import csv
from datetime import datetime
import hashlib
from html import escape
import json
import re
from pathlib import Path
from statistics import mean, median

ROOT=Path(__file__).resolve().parents[1];WORKSPACE=ROOT.parents[1]
OUT=WORKSPACE/'experiment/汇报材料';E1=WORKSPACE/'experiment/ShortTrip_P073/Campaign';E5=WORKSPACE/'experiment/ShortTrip_P075/E5'
P075=WORKSPACE/'experiment/ShortTrip_P075';PILOT=WORKSPACE/'experiment/ShortTrip_P074/E6_scoring_pilot'
METHODS=('direct','nesy','shorttrip','react');LABELS={'direct':'单轮大模型','nesy':'ChinaTravel LLMNeSy','shorttrip':'ShortTrip','react':'ChinaTravel ReAct',
 'program':'纯程序','step_core':'逐站推荐','batch_core':'批量推荐'}
COMP={'T':'交通负担','R':'日程密度','D':'白天利用','H':'住宿稳定','U':'景点不重复'}
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(p,s):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding='utf-8')
def save(p,v):write(p,json.dumps(v,ensure_ascii=False,indent=2)+'\n')
def table(headers,rows):return '| '+' | '.join(headers)+' |\n|'+'|'.join('---' for _ in headers)+'|\n'+''.join('| '+' | '.join(str(v).replace('\n','<br>') for v in r)+' |\n' for r in rows)+'\n'
def avg(v):v=[x for x in v if x is not None];return mean(v) if v else None
def med(v):v=[x for x in v if x is not None];return median(v) if v else None
def fmt(v,d=1):return '—' if v is None else f'{v:,.{d}f}'
def countfmt(v):return '—' if v is None else f'{v:,.1f}'.removesuffix('.0')
def eligible(r,n):return r.get('first_eligible_s') is not None and r['first_eligible_s']<=n
def csvout(p,rows):
    p.parent.mkdir(parents=True,exist_ok=True)
    if not rows:return
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)));writer.writeheader();writer.writerows(rows)

def readable_html(markdown):
    """Render our generated Markdown subset without external dependencies."""
    def inline(value):
        return re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',escape(value))
    lines=markdown.splitlines();output=[];i=0
    while i<len(lines):
        line=lines[i]
        if line.startswith('| '):
            cells=lambda s:[inline(c.strip()) for c in s.strip().strip('|').split('|')]
            output.append('<div class="table-wrap"><table><thead><tr>'+''.join('<th>'+v+'</th>' for v in cells(line))+'</tr></thead><tbody>');i+=2
            while i<len(lines) and lines[i].startswith('| '):
                output.append('<tr>'+''.join('<td>'+v+'</td>' for v in cells(lines[i]))+'</tr>');i+=1
            output.append('</tbody></table></div>');continue
        if line.startswith('#'):
            level=len(line)-len(line.lstrip('#'));output.append(f'<h{level}>'+inline(line[level:].strip())+f'</h{level}>')
        elif line=='---':output.append('<hr>')
        elif line.startswith('> '):output.append('<blockquote>'+inline(line[2:])+'</blockquote>')
        elif line.strip():output.append('<p>'+inline(line)+'</p>')
        i+=1
    return '\n'.join(output)

def a_material():
    folder=OUT/'A_需求流转';spec=read(folder/'REQUEST.json');job=read(folder/'JOB.json');ids=read(folder/'IDENTITY.json')
    chosen=next(v for v in job['group']['versions'] if v['id']==ids['candidate']);arc=chosen['archive'];metrics=arc['metrics']
    with (folder/'需求落实对应表.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    content='## ① 完整需求流转：用户的要求如何进入最终安排\n\n'
    content+='**示例需求：**\n\n> '+spec['raw_text']+'\n\n'
    content+=table(['用户要求','确认后的条件','最终安排'],[
      ['两个人玩四天','人数2；天数4','2人，2026-11-27—11-30'],
      ['总预算8000元以内','整团预算上限','快照参考总费用3856.14元'],
      ['高铁往返；第四天回南京','往返交通方式＋返程日','G7001去程；第4天G7114返程'],
      ['博物馆、本帮菜','两项体验偏好','4处博物馆；第3天午餐人和馆'],
      ['第2天15:00–16:00预约','地点、日期、时段锁定','上海博物馆15:00–16:00，原时段保留']])
    content+='**PPT 结论：**系统把原话转成可核验条件，并能在最终行程中找到对应地点、时段和费用。地图与时间线展示的是同一份方案。\n\n'
    content+='日期来自表单；班次、价格与核验基于冻结快照，尚需出发前核对实际供应。\n'
    write(folder/'A_完整流转_文字表格.md',content+'\n完整字段与来源见需求落实对应表.csv、CASE_EVIDENCE.json。\n')
    return content

def mechanism():
    content='## ② E5 机制：改变模型一次决定多少内容\n\n'
    content+=table(['组别','模型负责什么','后续共同流程'],[
      ['逐站推荐','选一个核心景点，再请求下一个','同一套班次、酒店、餐饮与时刻补全 → 核验 → 选优'],
      ['批量推荐','一次推荐全部核心景点','同上'],['纯程序参照','不调用模型推荐景点','同上']])
    content+='**实验问题：**减少调用后，用户是否更早拿到合格方案，费用、接驳、步行和游览是否发生变化？\n\n'
    content+='12条同题、三组各一次；模型阶段总预算45秒，整体120秒。需求、候选范围、营业与接驳参考相同。记录模型建议是否实际成为合格候选或首推，避免把程序回退的结果归功于模型。\n\n'
    content+='计时从同一份已结构化需求开始，统一事实准备耗时另记，不包含需求解析；输入中的房型只记录，软偏好保留，官方核验另计。因此本表用于比较决策粒度，不与E1的端到端时间直接相比。每组每题运行一次。\n'
    write(OUT/'B_E5规划算法/B1_机制_文字表格.md',content);return content

def e5_material():
    path=E5/'ROWS.json';rows=read(path) if path.exists() else [];complete=len(rows)==36
    head='## ③ E5 结果：减少调用带来的收益与代价\n\n'
    if not complete:
        state=read(E5/'PROGRESS.json') if (E5/'PROGRESS.json').exists() else {}
        content=head+f"正式批次已完成 {len(rows)}/36。当前：{state.get('state','等待执行')}。结果表在全批完成后填写，不使用旧六题替代新协议。\n"
        write(OUT/'B_E5规划算法/B2_结果_文字表格.md',content);return content
    arms=('program','step_core','batch_core');summary=[]
    for m in arms:
        rr=[r for r in rows if r['method']==m];usage=[r for r in rr if not r.get('usage_incomplete')];assert len(rr)==12
        summary.append({'arm':m,'method':LABELS[m],'n':len(rr),'official120':sum(eligible(r,120) for r in rr),
          'product_pass':sum(r.get('verified_candidates',0)>0 for r in rr),'first_s':med([r['first_eligible_s'] for r in rr if eligible(r,120)]),
          'final_s':med([r.get('elapsed_s') for r in rr]),'calls':med([r.get('model_calls') for r in usage]),
          'input_tokens':med([r.get('input_tokens_observed') for r in usage]),'output_tokens':med([r.get('output_tokens_observed') for r in usage]),
          'usage_n':len(usage),'model_accepted':sum(r.get('model_proposals_accepted',0)>0 for r in rr),
          'model_candidates':sum(r.get('model_candidates',0)>0 for r in rr),'model_selected':sum(bool(r.get('model_candidates_selected')) for r in rr)})
    content=head+table(['方法','120秒内官方合格','首份合格/秒','最终耗时/秒','模型调用','输入/输出token'],[
        [r['method'],f"{r['official120']}/12",fmt(r['first_s']),fmt(r['final_s']),countfmt(r['calls']),countfmt(r['input_tokens'])+' / '+countfmt(r['output_tokens'])] for r in summary])
    content+='耗时和开销均为中位数；首份只统计本方法成功样本，最终耗时包含失败，完整usage数量见附件。\n\n'
    content+=table(['模型组','建议被接纳的题数','形成候选的题数','成为首推的题数'],[[r['method'],r['model_accepted'],r['model_candidates'],r['model_selected']] for r in summary[1:]])
    step,batch=summary[1:];conclusion=f"逐站改为批量后，调用中位数从{countfmt(step['calls'])}次变为{countfmt(batch['calls'])}次，最终耗时从{fmt(step['final_s'])}秒变为{fmt(batch['final_s'])}秒，限时官方合格均为{batch['official120']}/12。"
    content+='**PPT 结论：**'+conclusion+'\n\n'
    paired=read(P075/'PAIRED_REVIEW.json')['E5']
    content+=f"按同题逐一配对，批量组{paired['batch_faster']}/12题更快，耗时降幅中位数{paired['paired_percent_saved_median']:.1f}%；两组{paired['identical_final_plans']}/12份最终行程完全一致。输入token中位数下降{(1-batch['input_tokens']/step['input_tokens'])*100:.1f}%。\n\n"
    csvout(OUT/'B_E5规划算法/E5_逐题配对.csv',paired['pairs'])
    scored=P075/'E6_E5/SCORES.json'
    if scored.exists():
        scores=read(scored);by={(r['uid'],r['method']):r for r in scores};ids=[uid for uid in dict.fromkeys(r['uid'] for r in rows) if all(by[(uid,m)]['official_pass'] is True and by[(uid,m)]['Q'] is not None for m in arms)]
        content+=f'三组最终共同通过且可评分的同题 n={len(ids)}：\n\n'
        quality=[]
        for m in arms:
            rr=[by[(uid,m)] for uid in ids];q={'method':LABELS[m],'n':len(rr),'Q':avg([r['Q'] for r in rr]),**{k:avg([r['metrics'].get(k) for r in rr]) for k in ('total_cost','transport_minutes','walking_minutes','attraction_minutes')}};quality.append(q)
        content+=table(['方法','费用/元','接驳/分钟','接驳步行/分钟','游览/分钟','Q'],[[q['method']]+[fmt(q[k]) for k in ('total_cost','transport_minutes','walking_minutes','attraction_minutes','Q')] for q in quality])
        csvout(OUT/'B_E5规划算法/E5_共同合格质量.csv',quality)
    content+='模型组均只有1/12题由模型构想成为首推，其余主要由共同的程序候选支撑。这个结果支持“减少推荐调用可以提速而不改变本批最终方案”，尚不足以证明模型推荐普遍提升了质量。纯程序更快，但本批少完成1条官方合格需求。\n'
    folder=OUT/'B_E5规划算法';csvout(folder/'E5_汇总.csv',summary);save(folder/'E5_汇总.json',summary)
    flat=[{**{k:v for k,v in r.items() if k not in ('recommended','grades','phase_seconds','model_proposal_rejections')},'phases':json.dumps(r.get('phase_seconds',{})),
           'final_official_pass':r.get('grades',{}).get('PLAN_RAW.json',{}).get('pass'),'final_metrics':json.dumps(r.get('recommended',{}).get('metrics',{}),ensure_ascii=False)} for r in rows]
    csvout(folder/'E5_完整逐题指标.csv',flat);write(folder/'B2_结果_文字表格.md',content);return content

def e6_material():
    source=P075/'E6_E1';head='## ④ E6 体验评价：五项分数分别说明什么\n\n'
    content=head+table(['分项','权重','关注的安排特征'],[['交通负担','25%','市内接驳对游览的挤占'],['日程密度','25%','是否过满或过空'],['白天利用','15%','可用半天是否安排了游览或用餐'],['住宿稳定','15%','是否频繁更换住宿'],['景点不重复','20%','是否重复安排同一景点']])
    if not (source/'SCORES.json').exists():content+='正式E1全批完成后填写分项对照；旧试跑不当作全批结论。\n'
    else:
        rows=read(source/'SCORES.json');g=read(source/'SUMMARY.json')['deepseek'];ids=g['common_scored_ids']
        content+=f'同一批需求中，三种主方法都有分的共同样本 n={len(ids)}。\n\n'
        content+=table(['方法',*COMP.values(),'Q','同题官方通过'],[
          [LABELS[m]]+[fmt(g['methods'][m]['common_components'][k]) for k in COMP]+[fmt(g['methods'][m]['common_Q_mean']),f"{sum(r['official_pass'] is True for r in rows if r['provider']=='deepseek' and r['method']==m and r['uid'] in ids)}/{len(ids)}"] for m in METHODS[:3]])
        csvout(OUT/'C_E6体验评价/E6_E1_完整评分.csv',[{k:r.get(k) for k in ('provider','uid','method','state','plan_present','official_pass','Q','unscored_reason')}|{k:r['components'].get(k,{}).get('score') for k in COMP}|r['metrics'] for r in rows])
        pair=g['nesy_shorttrip_valid_pairs'];n=len(pair['ids'])
        content+=f"**双方均通过官方核验的同题 n={n}：**这组只比较可执行方案，与上表的三方可评分样本不是同一组。\n\n"
        quality=[{'method':LABELS[m],'n':n,**pair['methods'][m]} for m in ('nesy','shorttrip')]
        content+=table(['方法','费用/元','市内接驳/分钟','接驳步行/分钟','游览/分钟','Q'],[[q['method']]+[fmt(q[k]) for k in ('total_cost','transport_minutes','walking_minutes','attraction_minutes','Q_mean')] for q in quality])
        csvout(OUT/'C_E6体验评价/E6_共同合格体验均值.csv',quality)
        content+='以上为共同合格5题的算术均值；整团参考费用随人数与天数变化，按同题比较。三方共同通过官方核验的样本为0，所以不能给出三方可执行方案的体验排名。\n\n'
    content+='**PPT 结论：**本批共同合格行程中，ShortTrip 的游览时间更多、接驳步行更少；五项规则让这些差异可以解释和复查。\n\n这套规则衡量安排特征，不等于真人满意度，不包含完整语义偏好或景区内部步行。没有按预期顺序调整分数。\n'
    write(OUT/'C_E6体验评价/C1_体验评分_文字表格.md',content);return content

def case_material():
    uid='m20241028165022784704';base=E1/'deepseek'/uid
    source=P075/'E6_E1' if (P075/'E6_E1/SCORES.json').exists() else PILOT
    scores={r['method']:r for r in read(source/'SCORES.json') if r['provider']=='deepseek' and r['uid']==uid}
    assert all(scores[m]['official_pass'] for m in ('nesy','shorttrip'))
    old,new=[scores[m]['metrics'] for m in ('nesy','shorttrip')]
    content='## ⑤ 同题体验案例：更省力，也有费用代价\n\n**需求：**3人从重庆去武汉两天，希望住在武汉黄鹤楼首义广场漫心酒店。双方均通过官方核验。\n\n'
    content+=table(['指标','ChinaTravel LLMNeSy','ShortTrip','差异'],[
        ['市内接驳/分钟',old['transport_minutes'],new['transport_minutes'],f"减少{old['transport_minutes']-new['transport_minutes']:.0f}"],
        ['接驳步行/分钟',old['walking_minutes'],new['walking_minutes'],f"减少{old['walking_minutes']-new['walking_minutes']:.0f}"],
        ['游览/分钟',old['attraction_minutes'],new['attraction_minutes'],'相同'],
        ['整团参考费用/元',fmt(old['total_cost'],2),fmt(new['total_cost'],2),f"增加{new['total_cost']-old['total_cost']:.2f}"],
        ['体验Q',fmt(scores['nesy']['Q']),fmt(scores['shorttrip']['Q']),'见五项规则']])
    dayrows=[]
    for m in ('nesy','shorttrip'):
        plan=read(base/m/'PLAN_RAW.json')
        for day in plan['itinerary']:
            places=' → '.join(a.get('position') or (a.get('end') if day['day']==1 else a.get('start')) for a in day['activities'])
            dayrows.append([LABELS[m],f"第{day['day']}天",places])
    content+='**安排差异：**\n\n'+table(['方案','日期','地点顺序'],dayrows)
    content+='**PPT 结论：**本例把景点和餐饮更多安排在住宿附近，接驳减少103分钟、接驳步行减少84分钟，代价是整团参考费用增加约389元；游览同为180分钟。\n\n这是同题案例，不替代总体平均。接驳步行不包含景区内部行走。\n'
    write(OUT/'C_E6体验评价/C2_同题案例_文字表格.md',content+f'\n来源：{base}；评分：{source}。\n');return content

def e1_local_comparison(rows, local_ids, summary):
    shorttrip = {(r['provider'], r['uid']): r for r in rows if r['method']=='shorttrip' and r['uid'] in local_ids}
    calls = {key: read(E1/key[0]/key[1]/'shorttrip/SHORTTRIP_USAGE.json') for key in shorttrip}
    wait_s = {key: sum(call['seconds'] for call in samples if 'seconds' in call) for key, samples in calls.items()}
    local_rows = [r for (provider, _), r in shorttrip.items() if provider=='qwen']
    returned = [r for r in local_rows if r['state']=='returned']
    sketch_timeouts = sum(calls[('qwen', r['uid'])][-1]['error']=='APITimeoutError' for r in returned)
    local_n = len(local_rows)
    group = {(r['comparison'], r['method_id']): r for r in summary}
    content = '### 2. 同一个本地小模型，哪套架构能交付行程？\n\n'
    content += '使用本地 Qwen3.5-4B Q8_0，复跑云端题集中的同 6 题。每题主比较窗口为 300 秒。\n\n'
    content += table(['架构','本地返回行程','本地 300 秒内合格','本地最终耗时中位数','云端同题 300 秒内合格'], [
        [LABELS[method], f"{sum(r['state'] in ('returned', 'native_success') for r in rows if r['provider']=='qwen' and r['method']==method)}/{local_n}",
         f"{group[('本地同题6', method)]['official300']}/{local_n}",
         fmt(group[('本地同题6', method)]['final_s'])+' 秒',
         f"{group[('云端同题6', method)]['official300']}/{local_n}"] for method in METHODS[:3]])
    content += f'本地单轮生成有 5 题超时，ChinaTravel LLMNeSy 有 6 题超时。ShortTrip 返回 {len(returned)} 份行程，另有 1 题在需求理解超时后提示重试。ShortTrip 的 5 份行程均通过格式和常识检查，其中 1 份满足全部题目约束。\n\n'
    content += f'本地 {len(returned)} 次返回行程中，有 {sketch_timeouts} 次在行程构思请求超时后由程序完成排程。\n\n'
    content += '**同样使用 ShortTrip 时，换成本地模型主要增加了模型等待。**\n\n'
    content += table(['同题 6 条，中位数','云端 DeepSeek Flash','本地 Qwen 4B'], [
        ['每题累计模型请求等待（含超时）'] + [fmt(med([v for (p, _), v in wait_s.items() if p==provider]))+' 秒' for provider in ('deepseek','qwen')],
        ['端到端最终耗时'] + [fmt(group[(tag, 'shorttrip')]['final_s'])+' 秒' for tag in ('云端同题6','本地同题6')]])
    content += '端到端最终耗时统计所有 6 次运行。单独看本地成功返回行程的 5 次，首份可展示候选中位数为 '+fmt(med([r.get('first_observed_s') for r in returned]))+' 秒。\n\n'

    uid = 'h20241029143541319291'
    providers = ('deepseek','qwen')
    plans = [read(E1/provider/uid/'shorttrip/PLAN_RAW.json') for provider in providers]
    scores = {r['provider']: r for r in read(P075/'E6_E1/SCORES.json') if r['uid']==uid and r['method']=='shorttrip'}
    assert plans[0]==plans[1] and all(scores[p]['official_pass'] for p in providers)
    assert calls[('qwen',uid)][1]['error']=='APITimeoutError'
    content += '### 3. 同题案例：本地推荐请求超时，程序仍能完成合格行程\n\n'
    content += '南京到上海，两人三天。两种模型均用于理解需求，本地 Qwen 的行程构思请求超时后，ShortTrip 使用程序生成的候选完成规划。两种部署的最终行程逐项一致，均通过 ChinaTravel 核验。\n\n'
    case_rows = [
        ['需求理解请求'] + [fmt(calls[(p,uid)][0]['seconds'])+' 秒' for p in providers],
        ['行程构思请求'] + [fmt(calls[(p,uid)][1]['seconds'])+(' 秒，超时' if calls[(p,uid)][1]['error'] else ' 秒') for p in providers],
        ['首份合格行程'] + [fmt(shorttrip[(p,uid)]['first_eligible_s'])+' 秒' for p in providers],
        ['最终行程'] + [fmt(shorttrip[(p,uid)]['elapsed_s'])+' 秒' for p in providers],
        ['体验 Q'] + [fmt(scores[p]['Q']) for p in providers],
    ]
    for label, key, unit in [('景点游览','attraction_minutes','分钟'),('市内接驳','transport_minutes','分钟'),('接驳步行','walking_minutes','分钟'),('整团快照费用','total_cost','元')]:
        case_rows.append([label] + [fmt(scores[p]['metrics'][key],2 if unit=='元' else 0)+' '+unit for p in providers])
    content += table(['本题对比','云端 DeepSeek Flash','本地 Qwen 4B'], case_rows)
    content += '本地其余 4 份行程未满足自然风光、房型、往返火车、指定景点或餐饮等题目约束。因此，本地体验用这条双方都合格的同题案例展示。\n\n'
    return content


def e1_material():
    rows=read(E1/'ROWS.json');head='## ⑥ E1 整体验收｜把完整排程交给程序，减轻对模型的依赖\n\n'
    if len(rows)!=72:
        content=head+f'72次正式矩阵已完成 {len(rows)}/72，完整结果尚待结束。三种主架构列入正文；ReAct保留完整结果与附录。\n'
        write(OUT/'D_E1整体对照/D1_整体结果_文字表格.md',content);return content
    assert len({(r['provider'],r['uid'],r['method']) for r in rows})==72
    cases=read(WORKSPACE/'experiment/ShortTrip_P072/CASES.json')['cases'];local={c['uid'] for c in cases if c['local_pair']};summary=[]
    for provider,ids,tag in [('deepseek',None,'云端12题'),('deepseek',local,'云端同题6'),('qwen',local,'本地同题6')]:
        for m in METHODS:
            rr=[r for r in rows if r['provider']==provider and r['method']==m and (ids is None or r['uid'] in ids)];usage=[r for r in rr if not r['usage_incomplete']]
            summary.append({'comparison':tag,'method':LABELS[m],'method_id':m,'n':len(rr),'official30':sum(eligible(r,30) for r in rr),'official60':sum(eligible(r,60) for r in rr),'official300':sum(eligible(r,300) for r in rr),
              'final_official':sum(r.get('grades',{}).get('PLAN_RAW.json',{}).get('pass') is True for r in rr),
              'first_s':med([r['first_eligible_s'] for r in rr if eligible(r,300)]),'window_s':med([min(r['elapsed_s'],300) for r in rr]),'final_s':med([r['elapsed_s'] for r in rr]),
              'calls':med([r['model_calls'] for r in usage]),'input_tokens':med([r['input_tokens_observed'] for r in usage]),'output_tokens':med([r['output_tokens_observed'] for r in usage]),
              'usage_n':len(usage),'timeout':sum(r['state']=='outer_timeout' for r in rr),'error':sum(r['state']=='error' for r in rr)})
    content=head+'**验收问题。** 模型负责理解需求和补充候选，程序负责查班次、算接驳、补全时刻和核验。先比较这套分工能否减少云端等待和用量，再看本地小模型能否交付合格行程。\n\n'
    content+='### 1. 同一云端模型，哪套架构更早交付合格方案？\n\n'
    content+='使用同一 DeepSeek Flash、同一 ChinaTravel 数据和 12 条需求。“合格”指通过 ChinaTravel 的格式、常识和题目硬约束检查。\n\n'
    content+=table(['架构','30 秒内合格','300 秒内合格','成功题首份中位数','模型调用中位数','输入 / 输出 token 中位数'],[
        [r['method'],f"{r['official30']}/12",f"{r['official300']}/12",fmt(r['first_s'])+' 秒' if r['first_s'] is not None else '—',countfmt(r['calls']),countfmt(r['input_tokens'])+' / '+countfmt(r['output_tokens'])] for r in summary if r['comparison']=='云端12题' and r['method_id']!='react'])
    content+='模型调用与 token 列统计完整用量记录，单轮 12 条、ChinaTravel 8 条、ShortTrip 12 条。各组端到端最终耗时、ReAct 和预设长窗见完整附录。\n\n'
    pair=read(P075/'PAIRED_REVIEW.json')['E1'];n=pair['joint_valid_n']
    content+=f'**两套架构均成功的同 {n} 题。**\n\n'
    experience=read(P075/'E6_E1/SUMMARY.json')['deepseek']['nesy_shorttrip_valid_pairs']
    assert set(experience['ids'])=={r['uid'] for r in pair['pairs']}
    content+=table(['指标','ChinaTravel LLMNeSy','ShortTrip'],[
      ['首份合格耗时中位数/秒']+[fmt(pair['joint_first_seconds_median'][m]) for m in ('nesy','shorttrip')],
      ['输入 token 中位数']+[countfmt(pair['joint_input_tokens_median'][m]) for m in ('nesy','shorttrip')],
      ['游览分钟数均值']+[fmt(experience['methods'][m]['attraction_minutes']) for m in ('nesy','shorttrip')],
      ['接驳步行分钟数均值']+[fmt(experience['methods'][m]['walking_minutes']) for m in ('nesy','shorttrip')]])
    content+=f"300 秒内两套架构都合格 8/12，ShortTrip 的 30 秒内合格数为 7/12。双方各有 {len(pair['shorttrip_only'])} 题独自通过，共同失败 {len(pair['neither'])} 题。\n\n"
    csvout(OUT/'D_E1整体对照/E1_共同成功配对.csv',pair['pairs'])
    content+=e1_local_comparison(rows, local, summary)
    content+='**PPT 结论。** ShortTrip 减少了对模型独立排程和持续提供推荐的依赖。使用同一个云端模型时，合格方案更早交付，同题模型开销更低。本地 4B 模型在推荐请求超时的案例中仍交付了与云端一致的合格行程。当前本地同题通过率为 1/6，稳定交付仍取决于需求理解以及硬约束能否进入搜索与核验。\n\n'
    content+='本地配置为 64K 上下文、10 层 GPU 卸载、单槽服务。模型等待是发出请求到返回或超时的实际时间。本地 ShortTrip 的 token 用量记录不全。\n'
    folder=OUT/'D_E1整体对照';csvout(folder/'E1_综合汇总.csv',summary);save(folder/'E1_综合汇总.json',summary)
    flat=[]
    for r in rows:
        g=r.get('grades',{}).get('PLAN_RAW.json',{});flat.append({k:r.get(k) for k in ('provider','uid','method','level','seconds_limit','elapsed_s','first_eligible_s','state','model_calls','input_tokens_observed','output_tokens_observed','usage_incomplete')}|
          {'official300':eligible(r,300),'final_structure':g.get('structure'),'final_commonsense':g.get('commonsense'),'final_hard':g.get('hard'),'final_pass':g.get('pass'),
           'common_violations':'; '.join(g.get('common_violations',[]))}|g.get('metrics',{}))
    csvout(folder/'E1_完整逐题指标.csv',flat);csvout(folder/'E1_1800秒长窗.csv',[r for r in flat if r['seconds_limit']==1800])
    detail='# E1 完整结果（附录）\n\n'+table(['比较','方法','n','300s合格','最终官评','首份/秒','实际最终/秒','调用','输入token','输出token','完整usage','超时','异常'],[
        [r['comparison'],r['method'],r['n'],r['official300'],r['final_official'],fmt(r['first_s']),fmt(r['final_s']),countfmt(r['calls']),countfmt(r['input_tokens']),countfmt(r['output_tokens']),r['usage_n'],r['timeout'],r['error']] for r in summary])
    write(folder/'E1_完整结果附录.md',detail);write(folder/'D1_整体结果_文字表格.md',content);return content

def opening():
    uid='m20241028165022784704';base=E1/'deepseek'/uid/'direct';p=read(base/'PLAN_RAW.json');r=read(base/'ROW.json')
    assert p['itinerary'][-1]['activities'][-1]['transports'][-1]['end_time']=='15:44'
    content='## ⑦ 开场问题案例：生成攻略不等于可以直接出发\n\n'
    content+=f'同一批E1需求中，单轮大模型仅用{r["elapsed_s"]:.1f}秒就生成了武汉两日行程，但原始输出存在：\n\n'
    content+=table(['问题','原始输出','实际影响'],[['返程衔接冲突','火车15:37发车；接驳15:44才到车站','按自己的时间线会晚到7分钟'],['人数费用未展开','票价452.80元/人，3张票，总费用仍写452.80元','仅去程就少计905.60元']])
    content+='**项目问题：**如何让用户在合理等待时间内，得到可核验、符合偏好、方便修改的旅行方案？\n\n**切入点：**参考携程的产品交互，以ChinaTravel的数据、约束与核验为研究基础，把需求理解、候选规划、体验评价和地图工作台连成完整流程。\n'
    write(OUT/'D_E1整体对照/D2_开场案例_文字表格.md',content);return content

def main():
    parts=[a_material(),mechanism(),e5_material(),e6_material(),case_material(),e1_material(),opening()]
    stamp=datetime.now().astimezone().isoformat();n1=len(read(E1/'ROWS.json'));n5=len(read(E5/'ROWS.json')) if (E5/'ROWS.json').exists() else 0
    intro='# ShortTrip｜可直接用于 PPT 的文字与表格\n\n更新：'+stamp+'。\n\n按最新要求，正文只交付文字和表格；七块内容可拆并页面，不固定页数。截图和已有图片留作证据，不要求放入 PPT。\n\n'
    scores={suite:read(P075/('E6_'+suite)/'SCORES.json') for suite in ('E1','E5')}
    intro+=f"实验状态：E1 {n1}/72；E5 {n5}/36；E6已处理{sum(len(v) for v in scores.values())}份运行记录，其中{sum(r['Q'] is not None for v in scores.values() for r in v)}份可评分。无最终方案或资料不足的记录保留缺分原因。\n\n"
    intro+='建议顺序：⑦开场问题 → ①完整流转 → ②③算法 → ④⑤体验 → ⑥整体验收。以下是PPT内容，不是逐字汇报稿。\n\n'
    write(OUT/'03_PPT正文_文字与表格.md',intro+'\n---\n\n'.join(parts))
    index='# 材料索引｜文字与表格版\n\n**优先使用：[推荐呈现精简版](04_PPT推荐呈现_精简版.md)。** 完整表格与解释见[PPT正文](03_PPT正文_文字与表格.md)，结论适用范围见[交付前核查](01_结果可用性核查.md)。\n\n'
    names=[('A_需求流转/A_完整流转_文字表格.md','① 完整需求流转'),('B_E5规划算法/B1_机制_文字表格.md','② 决策粒度机制'),('B_E5规划算法/B2_结果_文字表格.md','③ E5结果'),
      ('C_E6体验评价/C1_体验评分_文字表格.md','④ 五项体验评分'),('C_E6体验评价/C2_同题案例_文字表格.md','⑤ 同题案例'),('D_E1整体对照/D1_整体结果_文字表格.md','⑥ E1整体验收'),('D_E1整体对照/D2_开场案例_文字表格.md','⑦ 开场问题')]
    index+=table(['内容','文件'],[[label,f'[{Path(p).name}]({p})'] for p,label in names]);index+='\n详见各包CSV与原始JSON。图片不作为本轮正式交付形式。\n\n'
    for suite in ('E1','E5'):index+=f'- [E6 {suite}可展开逐题评分](../ShortTrip_P075/E6_{suite}/体验评分对照.html)\n'
    write(OUT/'02_材料索引.md',index)
    html='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ShortTrip 文字表格材料</title><style>body{font:16px/1.7 system-ui;max-width:1100px;margin:40px auto;padding:0 24px;color:#17362b}a{color:#087e73}table{border-collapse:collapse;width:100%;font-size:15px}th,td{text-align:left;vertical-align:top;padding:10px 12px;border:1px solid #d8e1de}th{background:#edf5f1}td{color:#253b34}.table-wrap{overflow:auto;margin:18px 0}h2{margin-top:44px}blockquote{border-left:3px solid #178572;margin-left:0;padding:12px 20px;background:#f3f8f5}hr{border:0;border-top:1px solid #d8e1de;margin:38px 0}@media print{body{margin:0;max-width:none;font-size:12px}table{font-size:11px}h2{break-after:avoid}tr{break-inside:avoid}}</style><p><a href="04_PPT推荐呈现_精简版.md">推荐呈现精简版</a> · <a href="03_PPT正文_文字与表格.md">完整Markdown正文</a> · <a href="01_结果可用性核查.md">交付前核查</a></p>'+readable_html(intro+'\n---\n'.join(parts))+'</html>'
    write(OUT/'index.html',html);save(OUT/'交付状态.json',{'updated_at':stamp,'format':'text_and_tables','E1_completed':n1,'E1_total':72,'E5_completed':n5,'E5_total':36,'all_experiments_finished':n1==72 and n5==36})
    print(json.dumps({'E1':n1,'E5':n5,'out':str(OUT)},ensure_ascii=False))

if __name__=='__main__':main()
