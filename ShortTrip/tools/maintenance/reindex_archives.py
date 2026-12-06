from pathlib import Path
import json,sys,html,csv,re
from functools import lru_cache

ROOT=Path(__file__).resolve().parents[2]
APP=ROOT/'app'
WEB=APP/'shorttrip-webui/shorttrip-webui/webui'
RESULT=APP/'combined version_personalized/result'
sys.path[:0]=[str(WEB),str(WEB/'backend')]
import export_plan,personalized_archive
cached=lru_cache(maxsize=40)(export_plan.CityIndex)
export_plan.CityIndex=cached;personalized_archive.CityIndex=cached
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
selection_path=ROOT/'docs/存档清单/精选存档配置.json'
selection=read(selection_path) if selection_path.exists() else []
selected={entry['job']:entry for entry in selection}
rows=[];failures=[];states={};versions=0
for folder in sorted((RESULT/'manual').iterdir()):
    if not folder.is_dir():continue
    status_path=folder/'STATUS.json'
    status=read(status_path) if status_path.exists() else {}
    states[status.get('state','missing')]=states.get(status.get('state','missing'),0)+1
    if selected and folder.name not in selected:continue
    for view in [folder/'PLAN_VIEW.json',*sorted(folder.glob('attempt_*/PLAN_VIEW.json'))]:
        if not view.exists():continue
        try:
            group=personalized_archive.load_archive(view.parent,APP/'ShortTrip/artifacts/data',job_id=folder.name)
            if not group or not group['versions']:continue
            chosen=selected.get(folder.name,{})
            target=chosen.get('candidate',group['recommendedId'])
            ver=next(v for v in group['versions'] if v['id']==target);a=ver['archive']
            stops=[act.get('position','') for day in ver['plan']['itinerary'] for act in day['activities'] if act['type']=='attraction']
            link=f'atlas.html?job={folder.name}&request={a["requestId"]}&candidate={ver["id"]}&day=1'
            attempt=view.parent.name if view.parent!=folder else ''
            if attempt:link+='&preview='+attempt
            rows.append({'title':group['title'],'date':ver.get('startDate') or '日期待定','provider':a.get('modelProvider') or '历史归档',
                         'versions':len(group['versions']),'highlights':'、'.join(dict.fromkeys(stops))[:160],
                         'job':folder.name,'request':a['requestId'],'candidate':ver['id'],'link':link,
                         'attempt':attempt,'updated':view.stat().st_mtime,'file':str(view.relative_to(ROOT)),
                         'label':chosen.get('label',group['title']),'scene':chosen.get('scene',''),
                         'note':chosen.get('note','')})
            versions+=len(group['versions'])
        except Exception as e:failures.append({'file':str(view.relative_to(ROOT)),'reason':str(e)[:240]})

edits=[]
for marker in (RESULT/'workbench_edits').glob('*/ADOPTED.json'):
    try:
        meta=read(marker.parent/'input.json')
        group=personalized_archive.load_archive(marker.parent/'run',APP/'ShortTrip/artifacts/data',job_id=meta['job'])
        edits.append({'id':marker.parent.name,'job':meta['job'],'original':meta['original'],'title':group['title']})
    except Exception as e:failures.append({'file':str(marker.relative_to(ROOT)),'reason':str(e)[:240]})
rows.sort(key=lambda r:list(selected).index(r['job']) if selected else -r['updated'])
if selected and set(selected)!={row['job'] for row in rows}:raise ValueError('Some curated archives could not be loaded.')
report={'manual_jobs':sum(states.values()),'stored_states':states,'displayable_records':len(rows),
        'displayable_versions':versions,'adopted_edits':len(edits),'failed_archive_checks':failures}
(ROOT/'docs/存档清单/ARCHIVE_CHECK.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
(WEB/'data/archive-library.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
with (ROOT/'docs/存档清单/旅行存档清单.csv').open('w',encoding='utf-8-sig',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['title']);writer.writeheader();writer.writerows(rows)
cards=[]
for row in rows:
    e=lambda key:html.escape(str(row[key]),quote=True)
    model={'qwen':'本地 Qwen','deepseek':'云端 DeepSeek','program':'表单规划'}.get(row['provider'],row['provider'])
    cards.append(f'<a class="card" href="{e("link")}" data-search="{e("title")} {e("highlights")} {e("date")} {e("scene")}"><h2>{e("label")}</h2><strong>{e("scene")}</strong><p>{e("title")} · {e("date")}</p><p>{e("highlights")}</p><p>{e("note")}</p><small>{html.escape(model)}入口 · {e("versions")} 份方案</small></a>')
page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ShortTrip · 精选旅行存档</title><link rel="icon" href="data:,">
<style>*{box-sizing:border-box}body{margin:0;background:#f4f6fb;color:#19243a;font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif}main{max-width:1160px;margin:auto;padding:32px 20px}h1{margin:10px 0}a{color:#315be5}input{width:100%;padding:15px;border:1px solid #cbd4e4;border-radius:12px;font:inherit;margin:20px 0}#list{display:grid;grid-template-columns:repeat(auto-fit,minmax(285px,1fr));gap:16px}.card{display:block;background:white;padding:20px;border:1px solid #e0e5ef;border-radius:16px;text-decoration:none;color:inherit}.card:hover{border-color:#4268e5;box-shadow:0 4px 16px #1b3a6812}.card h2{font-size:20px;margin:0 0 10px}.card p{color:#57657c;font-size:14px}.card small{overflow-wrap:anywhere;font-size:11px;color:#7d8799}.card[hidden]{display:none}.note{color:#58667b;font-size:14px}</style>
<main><a href="atlas.html?new=1">← 新建旅行规划</a><h1>18 条精选旅行存档</h1><p class="note">已有行程可以直接查看，无需调用大模型。日期、价格和天气属于当时记录；不代表今天的实时报价或预报。覆盖 12 个城市、1–5 天；保留原始日期与价格提示。</p>
<input id="q" type="search" aria-label="搜索旅行存档" placeholder="搜索城市、景点或出发日期"><p id="count"></p><section id="list">'''+''.join(cards)+'''</section><p class="note">采用过的修改可进入对应行程后查看“修改记录”。实验原始输出保存在项目 result/experiments 中，未全部作为用户行程展示。</p></main>
<script>const cards=[...document.querySelectorAll('.card')],q=document.querySelector('#q');function filter(){const text=q.value.trim().toLowerCase();let count=0;for(const c of cards){c.hidden=!c.dataset.search.toLowerCase().includes(text);if(!c.hidden)count++;}document.querySelector('#count').textContent=`显示 ${count} 条记录，共 ${cards.length} 条可展示记录`;}q.addEventListener('input',filter);filter();</script></html>'''
(WEB/'archive-library.html').write_text(page,encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
