"""Offline E6 replay of frozen E1 outputs with the user's unchanged scoring CLI."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime
import hashlib
from html import escape
from html.parser import HTMLParser
import importlib.util
import io
import json
from pathlib import Path
import shutil
from statistics import mean
import sys

METHODS = ('direct', 'nesy', 'shorttrip', 'react')
PRIMARY = METHODS[:3]
PAIR = ('nesy', 'shorttrip')
LABELS = dict(zip(METHODS, ('单轮大模型','ChinaTravel 原版','ShortTrip','ReAct（补充）')))
COMPONENTS = dict(zip(('T','R','D','H','U'), ('交通负担','日程密度','白天利用','住宿稳定','景点不重复')))

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def save(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def avg(values):
    values = [v for v in values if v is not None]
    return mean(values) if values else None

def fmt(v):
    return '—' if v is None else f'{v:.2f}'

class ReferenceParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self.table, self.row, self.cell = [], None, None, None
    def handle_starttag(self, tag, attrs):
        if tag=='table': self.table=[]
        elif tag=='tr' and self.table is not None: self.row=[]
        elif tag in ('td','th') and self.row is not None: self.cell=[]
    def handle_data(self, text):
        if self.cell is not None: self.cell.append(text)
    def handle_endtag(self, tag):
        if tag in ('td','th') and self.cell is not None:
            self.row.append(''.join(self.cell).strip()); self.cell=None
        elif tag=='tr' and self.row is not None:
            self.table.append(self.row); self.row=None
        elif tag=='table' and self.table is not None:
            self.tables.append(self.table); self.table=None

def aggregate(rows):
    groups={}
    for provider in sorted({r['provider'] for r in rows}):
        selected=[r for r in rows if r['provider']==provider]
        cases={u:{r['method']:r for r in selected if r['uid']==u} for u in dict.fromkeys(r['uid'] for r in selected)}
        complete={u:g for u,g in cases.items() if all(m in g for m in PRIMARY)}
        common={u:g for u,g in complete.items() if all(g[m]['Q'] is not None for m in PRIMARY)}
        valid={u:g for u,g in common.items() if all(g[m]['official_pass'] is True for m in PRIMARY)}
        methods={}
        for m in METHODS:
            rr=[r for r in selected if r['method']==m]
            cr=[g[m] for g in common.values() if m in g and g[m]['Q'] is not None]
            methods[m]={'completed':len(rr),'plans':sum(r['plan_present'] for r in rr),
                        'scorable':sum(r['Q'] is not None for r in rr),
                        'official_pass':sum(r['official_pass'] is True for r in rr),
                        'own_Q_mean':avg([r['Q'] for r in rr]),'common_n':len(cr),
                        'common_Q_mean':avg([r['Q'] for r in cr]),
                        'common_components':{k:avg([r['components'].get(k,{}).get('score') for r in cr]) for k in COMPONENTS}}
        pair_ids=[u for u,g in cases.items() if all(m in g and g[m]['Q'] is not None and g[m]['official_pass'] is True for m in PAIR)]
        valid_pair={'ids':pair_ids,'methods':{}}
        for m in PAIR:
            pr=[cases[u][m] for u in pair_ids]
            valid_pair['methods'][m]={'Q_mean':avg([r['Q'] for r in pr]),
                                     **{k:avg([r['metrics'].get(k) for r in pr]) for k in ('attraction_minutes','transport_minutes','walking_minutes','total_cost')}}
        pair_key='nesy_shorttrip_valid_pairs' if PAIR==('nesy','shorttrip') else 'step_batch_valid_pairs'
        groups[provider]={'complete_ids':list(complete),'common_scored_ids':list(common),
                          'all_three_official_valid_ids':list(valid),'methods':methods,'pair_methods':list(PAIR),pair_key:valid_pair}
    return groups

def render(out, rows, groups, manifest):
    suite=manifest.get('suite','E1');expected=manifest.get('expected_runs',72)
    label='全批' if len(rows)==expected else '阶段性'
    pair_label=' / '.join(LABELS[m] for m in PAIR)
    md=[f'# E6 旅游体验评分：{suite} {label}','',f"取数时间：{manifest['captured_at']}。冻结 {suite} 已完成 {len(rows)}/{expected} 次运行。",'',
        '用户评分包原入口、原权重和零游览覆盖规则。未生成新行程、未调用模型。',
        '**Q 是输出文本的规则体验分，官方通过状态单列。未评分不填 0。语义偏好未评。**','']
    body=['<h1>E6 · 旅行体验对照</h1>',f'<p>真实归档 · {escape(manifest["captured_at"])} · {len(rows)} 次已完成运行</p>',
          '<div class="note">沿用评分包五项规则。高 Q 不代表通过核验。缺数据显示 —，没有模拟结果。</div>']
    for provider, g in groups.items():
        intro=f"三种主方法完成同题 {len(g['complete_ids'])} 条；三方都有 Q {len(g['common_scored_ids'])} 条；三方同时官方通过 {len(g['all_three_official_valid_ids'])} 条。"
        md += [f'## {provider}','',intro,'','| 方法 | 完成 | 有行程 | 可评分 | 官方通过 | 同题 Q | T | R | D | H | U |',
               '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        body += [f'<h2>{provider}</h2><p>{intro}</p><div class="wrap"><table><tr><th>方法</th><th>完成</th><th>有行程</th><th>可评分</th><th>官方通过</th><th>同题 Q</th>'+''.join(f'<th>{v}</th>' for v in COMPONENTS.values())+'</tr>']
        for m, v in g['methods'].items():
            cells=[LABELS[m],str(v['completed']),str(v['plans']),str(v['scorable']),str(v['official_pass']),fmt(v['common_Q_mean'])+f" (n={v['common_n']})"]+[fmt(v['common_components'][k]) for k in COMPONENTS]
            md.append('| '+' | '.join(cells)+' |')
            body.append('<tr>'+''.join(f'<td>{c}</td>' for c in cells)+'</tr>')
        md+=['','同题均分仅使用三方都有分的共同样本。'+('ReAct 是补充方法，单列自己的配对数量。' if 'react' in METHODS else ''),'']
        body+=['</table></div>']
        pair=g['nesy_shorttrip_valid_pairs' if PAIR==('nesy','shorttrip') else 'step_batch_valid_pairs']
        md += ['', f"双方官方通过的 {pair_label} 同题 {len(pair['ids'])} 条。",'',
               '| 方法 | Q | 游览分钟 | 接驳分钟 | 步行分钟 | 参考费用元 |','|---|---:|---:|---:|---:|---:|']
        for m,v in pair['methods'].items():
            md.append('| '+LABELS[m]+' | '+' | '.join(fmt(v[k]) for k in ('Q_mean','attraction_minutes','transport_minutes','walking_minutes','total_cost'))+' |')
        body.append(f'<p>双方官方通过的 {pair_label} 同题 {len(pair["ids"])} 条。均值及题号见 SUMMARY.json 和 REPORT.md。</p>')
    md+=['## 单题结果','','| 模型 / 需求 | 方法 | Q | 官方通过 | 游览分钟 | 接驳分钟 | 步行分钟 | 未评分原因 |','|---|---|---:|---|---:|---:|---:|---|']
    for r in rows:
        mm=r['metrics']
        md.append('| '+' | '.join([r['provider']+' / '+r['uid'],LABELS[r['method']],fmt(r['Q']),str(r['official_pass'])]+[fmt(mm.get(k)) for k in ('attraction_minutes','transport_minutes','walking_minutes')]+[r.get('unscored_reason','')])+' |')
    for provider, uid in dict.fromkeys((r['provider'],r['uid']) for r in rows):
        rr=[r for r in rows if (r['provider'],r['uid'])==(provider,uid)]
        query=read(out/rr[0]['input_relative'])
        body += [f'<h2>{provider} · {uid}</h2><p>{escape(query.get("nature_language",""))}</p>']
        for r in sorted(rr,key=lambda r:METHODS.index(r['method'])):
            flag='通过' if r['official_pass'] is True else '未通过' if r['official_pass'] is False else '无可判结果'
            body += [f'<details><summary>{LABELS[r["method"]]} · Q {fmt(r["Q"])} / 100 <span>官方：{flag}</span></summary>',
                     f'<p>{escape(r["state"])} · {escape(r.get("unscored_reason", ""))}</p>',
                     '<table><tr><th>分项</th><th>权重</th><th>得分</th><th>计算依据</th></tr>']
            for k,label in COMPONENTS.items():
                c=r['components'].get(k,{})
                score='不适用' if c.get('status')=='not_applicable' else fmt(c.get('score'))
                evidence={k:v for k,v in c.items() if k not in ('score','weight','status','applicable')}
                body.append(f'<tr><th>{label}</th><td>{c.get("weight",0):.0%}</td><td>{score}</td><td>{escape(json.dumps(evidence,ensure_ascii=False))}</td></tr>')
            body+=['</table>']
            if r['plan_present']:
                for day in read(out/r['plan_relative']).get('itinerary',[]):
                    body.append(f'<h3>第 {escape(str(day.get("day")))} 天</h3>')
                    for a in day.get('activities',[]):
                        title=a.get('position') or str(a.get('start',''))+' → '+str(a.get('end',''))
                        body.append(f'<p><b>{escape(str(a.get("start_time")))}–{escape(str(a.get("end_time")))}　{escape(str(a.get("type")))} · {escape(title)}</b></p>')
                        for leg in a.get('transports',[]) or []:
                            body.append('<div class="leg">'+escape(f"{leg.get('mode')}　{leg.get('start')} → {leg.get('end')}　{leg.get('start_time')}–{leg.get('end_time')} · {leg.get('distance')} km")+'</div>')
            body+=['<p>评分问题：'+escape(json.dumps(r['issues'],ensure_ascii=False))+'</p></details>']
    md += ['', '## 解读边界','',
           '- 非法方案也可以得到文本体验分，分数不能证明真实可执行效果。正式可行质量只在共同官评通过的同题上比较。',
           '- 费用与路程按行程记载值计算，不把未通过核验的填充值说成真实花费。',
           '- 城际跨夜缺结束日期或明确时长时，可能无法出分；不猜测日期，不用 0 替代缺失。',
           '- 密度满分区间 40%–80%；白天半日有景点或用餐就算利用。不包含完整语义偏好和景区内部步行，权重未经充分人工校准。',
           f'- 本轮为 {suite} {label}冻结重评，{len(rows)}/{expected} 次。E1 与 E5 输入阶段不同，分别汇总。',
           '- HTML 示例为旧报告，其旧均分只用来核对口径，不与新测量混算。','']
    (out/'REPORT.md').write_text('\n'.join(md),encoding='utf-8')
    css='body{margin:32px auto;padding:0 24px;max-width:1200px;font:15px/1.65 system-ui,"Microsoft YaHei";color:#17362b;background:#f2f6f4}table{border-collapse:collapse;width:100%;background:white}td,th{padding:10px;border-bottom:1px solid #d8e4dd;text-align:left}details,.note{background:white;border:1px solid #d8e4dd;border-radius:12px;padding:18px;margin:14px 0}summary{cursor:pointer;font-weight:650}summary span{float:right;color:#52685e}.wrap{overflow:auto}.leg{border-left:3px solid #b6d8c5;padding-left:12px;margin:6px 0}td{word-break:break-word;font-variant-numeric:tabular-nums}p{color:#52685e}details table{table-layout:fixed}details th:first-child{width:110px}details th:nth-child(2){width:70px}details th:nth-child(3){width:80px}details td:nth-child(-n+3){white-space:nowrap;word-break:normal}details td:last-child{font-size:13px;overflow-wrap:anywhere}'
    (out/'体验评分对照.html').write_text('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>E6 体验评分实测</title><style>'+css+'</style></head><body><main>'+''.join(body)+'</main></body></html>',encoding='utf-8')

def main():
    global METHODS, PRIMARY, LABELS, PAIR
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('campaign','package','out'): ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--reference-html',type=Path)
    ap.add_argument('--suite',choices=('E1','E5'),default='E1')
    a=ap.parse_args(); out=a.out.resolve(); out.mkdir(parents=True,exist_ok=False)
    if a.suite=='E5':
        METHODS=('program','step_core','batch_core');PRIMARY=METHODS;PAIR=('step_core','batch_core')
        LABELS={'program':'纯程序','step_core':'逐站推荐','batch_core':'批量推荐'}
    package=a.package.resolve(); sys.path.insert(0,str(package))
    spec=importlib.util.spec_from_file_location('supplied_score_cli',package/'score_itinerary.py')
    cli=importlib.util.module_from_spec(spec); spec.loader.exec_module(cli)
    import experiments.evaluation.features as features
    assert Path(features.__file__).resolve().is_relative_to(package)
    rows=read(a.campaign/'ROWS.json')
    manifest={'captured_at':datetime.now().astimezone().isoformat(),'campaign':str(a.campaign.resolve()),'package':str(package),
              'suite':a.suite,'expected_runs':72 if a.suite=='E1' else 36,
              'selected_output':'PLAN_RAW.json','policy':'experiment_direct_zero_sightseeing_v1','rows_snapshot':rows,'source_hashes':{},
              'package_hashes':{str(p.relative_to(package)):sha(p) for p in (package/'score_itinerary.py',package/'experiments/evaluation/features.py')},
              'semantics':'raw-plan Q with official pass separate; no simulated data'}
    save(out/'MANIFEST.json',manifest)
    results=[]
    for original in rows:
        rel=Path(original['provider'])/original['uid']/original['method']; src=a.campaign/rel; dst=out/rel; dst.mkdir(parents=True)
        for name in ('INPUT.json','PLAN_RAW.json','ROW.json'):
            p=src/name
            if p.is_file(): shutil.copyfile(p,dst/name); manifest['source_hashes'][str(p.resolve())]=sha(p)
        grade=original.get('grades',{}).get('PLAN_RAW.json',{})
        row={k:original[k] for k in ('provider','uid','method','level','state')}
        row.update(plan_present=(dst/'PLAN_RAW.json').is_file(),official_pass=grade.get('pass'),official_grade=grade,
                   Q=None,components={},metrics={},issues=[],input_relative=str(rel/'INPUT.json'),plan_relative=str(rel/'PLAN_RAW.json'))
        if row['plan_present']:
            previous=sys.argv
            try:
                sys.argv=['score_itinerary.py','--plan',str(dst/'PLAN_RAW.json'),'--query',str(dst/'INPUT.json'),'--out',str(dst/'SCORE.json')]
                with redirect_stdout(io.StringIO()): cli.main()
                result=read(dst/'SCORE.json'); scores=result['scores']
                row.update(Q=scores['quality_score'],components=scores['components'],metrics=scores['metrics'],issues=scores['issues'],zero_sightseeing_override=result.get('zero_sightseeing_override'))
                active=[c for c in scores['components'].values() if c['applicable'] and c['weight']>0]
                if row['Q'] is not None and not result.get('zero_sightseeing_override'):
                    assert abs(sum(c['score']*c['weight'] for c in active)/sum(c['weight'] for c in active)-row['Q'])<1e-8
                if row['Q'] is None: row['unscored_reason']='; '.join(k+': '+str(c.get('reason')) for k,c in scores['components'].items() if c['applicable'] and c['status']=='unknown')
            except Exception as exc:
                row['unscored_reason']=f'{type(exc).__name__}: {exc}'
                save(dst/'SCORING_ERROR.json',{'error':row['unscored_reason']})
            finally: sys.argv=previous
        else: row['unscored_reason']='没有最终行程，不填零分'
        results.append(row)
    if a.reference_html:
        ref=ReferenceParser(); ref.feed(a.reference_html.read_text(encoding='utf-8-sig'))
        save(out/'REFERENCE_HTML_TABLES.json',{'source':str(a.reference_html),'sha256':sha(a.reference_html),'status':'historical_report_only_not_reproduced','tables':ref.tables[:2]})
    groups=aggregate(results)
    for name,data in (('MANIFEST.json',manifest),('SCORES.json',results),('SUMMARY.json',groups)): save(out/name,data)
    render(out,results,groups,manifest)
    print(json.dumps({'out':str(out),'rows':len(rows),'groups':groups},ensure_ascii=False,indent=2))

if __name__=='__main__': main()
