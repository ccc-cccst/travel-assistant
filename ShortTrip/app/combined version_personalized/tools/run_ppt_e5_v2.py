"""Frozen 12-case core-decision experiment, isolated workers and honest adoption logs."""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter, sleep, time

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parents[1]
sys.path.insert(0, str(ROOT))
ARMS = ('program', 'batch_core', 'step_core')
SECONDS, MODEL_SECONDS, CANDIDATES = 120, 45, 12

def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p, obj):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_suffix('.writing'); temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8'); temp.replace(p)
    return obj
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def provider_for(arm, frozen, folder, outer_deadline, send=None):
    from chinatravel.personalization.tripspec import ModelReply, request_deepseek_json
    send = send or request_deepseek_json
    slots, options, common = frozen['slots'], frozen['options'], frozen['context']
    calls=[]; selected=[]
    def provide(_prompt, _payload, **_kwargs):
        begin=perf_counter(); deadline=min(outer_deadline,begin+MODEL_SECONDS)
        def call(payload, tokens):
            remaining=deadline-perf_counter()
            if remaining <= 0: return ModelReply(error='model_budget_exhausted')
            prompt=('你在旅行规划器中只负责选择核心景点。仅用 places 中的短编号；'
                    '结合用户要求、营业窗、建议停留与接驳参考，避免重复。'
                    '具体车票、住宿、餐馆、逐分钟补全由相同程序负责。')
            prompt += ('一次返回每个 slot 的编号，JSON {"picks":["P1","P2"]}。' if arm=='batch_core'
                       else '只返回 current_slot 的编号，JSON {"pick":"P1"}。')
            tick=perf_counter()
            reply=send(prompt,payload,max_tokens=tokens,timeout=max(.01,remaining),capture_invalid=True)
            record=asdict(reply);record['wall_seconds']=perf_counter()-tick
            calls.append(record);save(folder/'GRANULARITY_CALLS.json',calls)
            return reply
        error=None
        if not slots or not options: error='no_unlocked_slots'
        elif arm=='batch_core':
            r=call(common,512); picks=(r.draft or {}).get('picks')
            if r.error: error=r.error
            elif not isinstance(picks,list) or len(picks)!=len(slots): error='incorrect_pick_count'
            else: selected.extend(picks)
        else:
            for n in range(len(slots)):
                r=call({**common,'current_slot':n,'previous_picks':selected.copy()},128)
                pick=(r.draft or {}).get('pick')
                if r.error: error=r.error;break
                if not isinstance(pick,str) or pick not in options or pick in selected:
                    error='invalid_step_pick';break
                selected.append(pick)
        if not error and (any(not isinstance(p,str) or p not in options for p in selected)
                          or len(set(selected))!=len(selected)): error='invalid_or_repeated_picks'
        layout=deepcopy(frozen['template'])
        if not error:
            by_day={d['day']:d for d in layout}
            for slot,pick in zip(slots,selected): by_day[slot['day']]['core_ids'][slot['index']]=options[pick]
            for day in layout: day['alternative_ids']=[p for p in day['alternative_ids'] if p not in day['core_ids']]
        usage=Counter()
        for r in calls: usage.update(r.get('usage') or {})
        save(folder/'MODEL_DECISION.json',{'slots':slots,'picks':selected,'error':error,
             'model_phase_wall_s':perf_counter()-begin,'calls':len(calls),'model_budget_s':MODEL_SECONDS,
             'context_sha256':hashlib.sha256(json.dumps(common,sort_keys=True,ensure_ascii=False).encode()).hexdigest()})
        return ModelReply(draft=None if error else {'layouts':[layout]},error=error,
                          usage=dict(usage),attempts=sum(r['attempts'] for r in calls),model='deepseek-flash',
                          elapsed_seconds=sum(r['wall_seconds'] for r in calls))
    return provide

def prepare_one(campaign, output, case):
    from ppt_external_shorttrip import raw_environment
    uid=case['uid']; target=output/'frozen'/uid
    if (target/'CONTEXT.json').exists(): return
    source=campaign/'deepseek'/uid/'shorttrip'
    query=read(source/'INPUT.json'); save(target/'INPUT.json',query)
    env,facts=raw_environment(target,query)
    from chinatravel.personalization.tripspec import normalize_saved_spec
    from chinatravel.personalization.trip_sketch import propose_trip_sketches
    spec=normalize_saved_spec(read(source/'SPEC.json'))
    tick=perf_counter();snapshot=facts.trip_snapshot(spec)
    layouts=propose_trip_sketches(snapshot)
    if not layouts['sketches']: raise ValueError(uid+': no deterministic template')
    template=layouts['sketches'][0]['days'];locked={(x['day'],x['id']) for x in layouts['fixed_appointments']}
    reserved={i for _,i in locked}
    options={f'P{n}':p['id'] for n,p in enumerate(snapshot['candidates']['attraction'],1) if p['id'] not in reserved}
    slots=[{'day':d['day'],'index':n} for d in template for n,p in enumerate(d['core_ids']) if (d['day'],p) not in locked]
    places={p['id']:p for group in snapshot['candidates'].values() for p in group}
    matrix=[]
    for start,aid in options.items():
        for end,bid in options.items():
            if aid==bid: continue
            estimates=[]
            for mode in ('taxi','metro'):
                route=facts.route(snapshot['destination'],aid,bid,mode,'09:00',people=snapshot['people'])
                estimates.append({'mode':mode,'available':route.get('available',False),
                                  'minutes':route.get('duration_minutes'),'group_cny':route.get('party_cost_cny')})
            matrix.append({'from':start,'to':end,'estimates':estimates})
    context={'destination':snapshot['destination'],'days':snapshot['days'],'people':snapshot['people'],
             'raw_text':spec['raw_text'],'requirements':snapshot['requirements'],
             'slots':slots,'fixed_appointments':layouts['fixed_appointments'],
             'places':{short:{'name':places[ref]['name'],'tags':places[ref]['tags']['values'],
                       'opening_windows_minutes':places[ref]['opening']['windows_minutes'],
                       'stay_hours':places[ref]['recommended_stay_hours'],'price':places[ref]['price']['value'],
                       'lat_lon':places[ref]['location']} for short,ref in options.items()},
             'intercity_options':{direction:[{'mode':g.get('mode'), 'records':[
                 {k:r.get(k) for k in ('mode','departure','arrival','duration_minutes','fare')}
                 for r in g['records']]} for g in groups] for direction,groups in snapshot['intercity'].items()},
             'route_reference':{'basis':'upstream frozen sandbox at 09:00, not date-specific live traffic',
                                'matrix':matrix},
             'lodging_anchors':[places[i] for i in dict.fromkeys(x for d in template for x in d['lodging_ids']) if i in places]}
    save(target/'SPEC.json',spec);save(target/'WORLD_FACTS.json',snapshot)
    save(target/'CONTEXT.json',{'template':template,'slots':slots,'options':options,'context':context})
    save(target/'PREPARATION.json',{'seconds_excluded_from_planning':perf_counter()-tick,'source':str(source),
         'source_spec_sha256':sha(source/'SPEC.json'),'input_semantics':'same frozen E1 interpretation; room_type is recorded only; not a new gold label',
         'snapshot_sha256':sha(target/'WORLD_FACTS.json'),'context_sha256':sha(target/'CONTEXT.json')})

def worker(output, uid, arm):
    from ppt_external_shorttrip import raw_environment
    frozen=output/'frozen'/uid; folder=output/'deepseek'/uid/arm;folder.mkdir(parents=True,exist_ok=True)
    query=read(frozen/'INPUT.json');save(folder/'INPUT.json',query)
    env,facts=raw_environment(folder,query)
    from chinatravel.personalization.integrated_planning import run_trip_plan
    spec=read(frozen/'SPEC.json');snapshot=read(frozen/'WORLD_FACTS.json'); context=read(frozen/'CONTEXT.json')
    started=perf_counter();save(folder/'STARTED.json',{'epoch':time(),'seconds':SECONDS})
    until=started+SECONDS
    provider=None if arm=='program' else provider_for(arm,context,folder,until)
    status=run_trip_plan(spec,folder/'planner',env,facts,model=bool(provider),saved_snapshot=snapshot,
                         sketch_provider=provider,seconds=SECONDS,candidates=CANDIDATES,search_deadline=until-.5)
    elapsed=perf_counter()-started
    first=folder/'planner/FIRST_VIEW.json'
    first_s=read(first)['elapsed_seconds'] if first.exists() else None
    if first.exists(): save(folder/'FIRST_RAW.json',read(folder/'planner/WORKBENCH_FIRST.json')['candidate']['itinerary'])
    view_path=folder/'planner/PLAN_VIEW.json'; view=read(view_path) if view_path.exists() else {}
    chosen=next((c for c in view.get('candidates',[]) if c['id']==view.get('recommended_id')),{})
    archive_path=folder/'planner/CANDIDATE_ARCHIVE.json';archive=read(archive_path).get('archive',[]) if archive_path.exists() else []
    result=next((c for c in archive if c['id']==view.get('recommended_id')),None)
    if result: save(folder/'PLAN_RAW.json',result['itinerary'])
    sketches_path=folder/'planner/TRIP_SKETCHES.json';sketch=read(sketches_path) if sketches_path.exists() else {}
    calls=read(folder/'GRANULARITY_CALLS.json') if (folder/'GRANULARITY_CALLS.json').exists() else []
    valid_ids={c['id'] for c in view.get('candidates',[])}
    model_sketches={s['id'] for s in sketch.get('sketches',[]) if s['source']=='model'}
    model_candidates=[c for c in archive if c.get('sketch_id') in model_sketches or c.get('source')=='model']
    model_candidate_ids={c['id'] for c in model_candidates}
    row={'provider':'deepseek','uid':uid,'method':arm,'level':next(c['level'] for c in read(output/'CASES.json')['cases'] if c['uid']==uid),
         'state':status['state'],'seconds_limit':SECONDS,'elapsed_s':elapsed,'first_observed_s':first_s,
         'model_calls':sum(r['attempts'] for r in calls),
         'input_tokens_observed':sum(r.get('usage',{}).get('prompt_tokens',0) for r in calls),
         'output_tokens_observed':sum(r.get('usage',{}).get('completion_tokens',0) for r in calls),
         'usage_incomplete':any(r['attempts']>0 and not r.get('usage') for r in calls),
         'model_wait_s':sum(r['wall_seconds'] for r in calls),'phase_seconds':status.get('timings',{}),
         'verified_candidates':view.get('verified_count',0),'recommended':chosen,
         'model_proposals_accepted':sum(s['source']=='model' for s in sketch.get('sketches',[])),
         'model_candidates':len(model_candidates),'verified_model_candidates':len(model_candidate_ids & valid_ids),
         'model_candidates_selected':bool(result and result['id'] in model_candidate_ids),
         'selected_source':result.get('source') if result else None,
         'model_proposal_rejections':sketch.get('model',{}).get('rejected',[]),
         'input_sha256':sha(frozen/'SPEC.json'),'snapshot_sha256':sha(frozen/'WORLD_FACTS.json'),
         'context_sha256':sha(frozen/'CONTEXT.json')}
    save(folder/'ROW.json',row)

def judge(output,uid,arm):
    from run_ppt_external import upstream, score_trial
    upstream()
    case=next(c for c in read(output/'CASES.json')['cases'] if c['uid']==uid)
    folder=output/'deepseek'/uid/arm;row=read(folder/'ROW.json')
    try: row['grades']=score_trial(case,folder)
    except Exception as error: row['grades']={'judge_error':type(error).__name__+': '+str(error)}
    first=row['grades'].get('FIRST_RAW.json',{});final=row['grades'].get('PLAN_RAW.json',{})
    row['first_eligible_s']=row['first_observed_s'] if first.get('pass') else row['elapsed_s'] if final.get('pass') else None
    save(folder/'ROW.json',row)

def run(campaign,output,wait_e1):
    if wait_e1:
        while read(campaign/'PROGRESS.json').get('done')!=72:
            save(output/'PROGRESS.json',{'state':'waiting_for_E1','e1':read(campaign/'PROGRESS.json'),'done':0,'total':36})
            sleep(15)
    cases=read(WORKSPACE/'experiment/ShortTrip_P072/CASES.json');save(output/'CASES.json',cases)
    save(output/'PROTOCOL.json',{'created_at':datetime.now().astimezone().isoformat(),'arms':ARMS,
         'cases':12,'outer_seconds':SECONDS,'model_seconds':MODEL_SECONDS,'candidate_limit':CANDIDATES,
         'model':'deepseek-flash','source_campaign':str(campaign),'runner_sha256':sha(__file__),
         'intervention':'only unlocked core-place recommendation granularity; common program completions remain',
         'setup':'context matrix and initialization excluded equally; no fact or template cache from prior timed arm',
         'order':'rotated by frozen case index; one repeat; no concurrent planning',
         'structure':'frozen E1 interpretation, including record-only and soft requirements; official grades kept separately'})
    rows=[]
    for n,case in enumerate(cases['cases']):
        uid=case['uid'];save(output/'PROGRESS.json',{'state':'preparing_equal_context','uid':uid,'done':len(rows),'total':36})
        # Preparation and every timed arm have distinct interpreters to reset route caches.
        subprocess.run([sys.executable,'-u','-B','-X','utf8',__file__,'prepare',str(output),'--campaign',str(campaign),'--uid',uid],check=True)
        for arm in ARMS[n%3:]+ARMS[:n%3]:
            folder=output/'deepseek'/uid/arm;folder.mkdir(parents=True,exist_ok=True)
            if not (folder/'ROW.json').exists():
                save(output/'PROGRESS.json',{'state':'running','uid':uid,'arm':arm,'done':len(rows),'total':36})
                with (folder/'WORKER.log').open('w',encoding='utf-8') as log:
                    process=subprocess.Popen([sys.executable,'-u','-B','-X','utf8',__file__,'worker',str(output),'--uid',uid,'--arm',arm],stdout=log,stderr=log)
                    launched=time();expired=False
                    while process.poll() is None:
                        mark=read(folder/'STARTED.json') if (folder/'STARTED.json').exists() else None
                        if (mark and time()-mark['epoch']>SECONDS+2) or (not mark and time()-launched>90):
                            process.kill();process.wait();expired=True;break
                        sleep(.2)
                if not (folder/'ROW.json').exists():
                    save(folder/'ROW.json',{'provider':'deepseek','uid':uid,'method':arm,'level':case['level'],
                         'state':'outer_timeout' if expired else 'worker_error','seconds_limit':SECONDS,
                         'elapsed_s':min(time()-launched,SECONDS+2),'first_observed_s':None,
                         'model_calls':None,'input_tokens_observed':None,'output_tokens_observed':None,'usage_incomplete':True})
            subprocess.run([sys.executable,'-u','-B','-X','utf8',__file__,'judge',str(output),'--uid',uid,'--arm',arm],check=True)
            rows.append(read(folder/'ROW.json'));save(output/'ROWS.json',rows)
            print(uid,arm,rows[-1]['state'],flush=True)
    save(output/'PROGRESS.json',{'state':'complete','done':len(rows),'total':36})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('run','prepare','worker','judge'))
    p.add_argument('output',type=Path);p.add_argument('--campaign',type=Path);p.add_argument('--uid');p.add_argument('--arm',choices=ARMS);p.add_argument('--wait-e1',action='store_true')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    if a.action=='run': run(a.campaign,a.output,a.wait_e1)
    elif a.action=='prepare': prepare_one(a.campaign,a.output,next(c for c in read(a.output/'CASES.json')['cases'] if c['uid']==a.uid))
    elif a.action=='worker': worker(a.output,a.uid,a.arm)
    else: judge(a.output,a.uid,a.arm)
