"""Frozen, resumable supplementary experiments. Never filter by run outcome."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import csv
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT.parent / 'experiments' / 'supplement_20261205'
ARMS = ['ours', 'direct_model', 'chinatravel']
ABLATIONS = ['no_model', 'no_extension', 'no_meal', 'no_visit']
SEED = 20261205

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def save(p, v):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    q = p.with_suffix(p.suffix + '.tmp')
    q.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding='utf-8')
    q.replace(p)

def initialize(out):
    manifest_path = out/'MANIFEST.json'
    if manifest_path.exists():
        return read(manifest_path)
    previous = read(ROOT/'result/experiments/P043_three_methods_12_20261122/DATASET_MANIFEST.json')
    old_ids = {x['uid'] for x in previous['cases']}
    cities = set('北京 上海 南京 苏州 杭州 武汉 深圳 广州 重庆 成都'.split())
    sampled, hashes = [], {}
    for j, split in enumerate(['easy', 'medium', 'human']):
        source = ROOT.parent/'ChinaTravel-main/reproduction/data'/f'{split}.csv'
        hashes[split] = hashlib.sha256(source.read_bytes()).hexdigest()
        with source.open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.DictReader(f))
        eligible = [(i, r) for i, r in enumerate(rows) if r['uid'] not in old_ids
                    and r['start_city'] in cities and r['target_city'] in cities
                    and r['start_city'] != r['target_city'] and 1 <= int(r['days']) <= 4]
        chosen = random.Random(SEED+j).sample(eligible, 10)
        ablation_indices = set(random.Random(SEED+100+j).sample(range(10), 5))
        for k, (i, row) in enumerate(chosen):
            sampled.append(dict(base=f'{split}_{i}', split=split, source_index=i,
                                ablation=k in ablation_indices, row=row))
    cases = []
    for s in sampled:
        for repeat in range(1, 4):
            case = f"{s['base']}_r{repeat}"
            save(out/'inputs'/f'{case}.json', s['row'])
            cases.append(dict(case=case, base=s['base'], split=s['split'], repeat=repeat,
                              experiment='main', ablation=s['ablation'],
                              arms=ARMS+(ABLATIONS if s['ablation'] else [])))
    routes = list(dict.fromkeys((s['row']['start_city'], s['row']['target_city']) for s in sampled))[:12]
    for route_i, (origin, destination) in enumerate(routes):
        for budget in [1500, 2500, 4000, 6000]:
            row = dict(uid=f'controlled_{route_i}_{budget}', tag='controlled_budget',
                       start_city=origin, target_city=destination, days=2, people_number=1,
                       limit_rooms=False, limits_room_type=False, controlled_budget=budget,
                       nature_language=f'当前位置{origin}。我一个人想去{destination}玩2天，总预算{budget}元，包含往返交通、住宿、餐饮和景点费用。请给我一个旅行规划。',
                       hard_logic_py=['result=(day_count(plan)==2)', 'result=(people_count(plan)==1)',
                          'total_cost=0\nfor activity in allactivities(plan):\n    total_cost+=activity_cost(activity)\n    total_cost+=innercity_transport_cost(activity_transports(activity))\nresult=(total_cost<='+str(budget)+')'])
            for repeat in range(1, 4):
                case = f'budget_{route_i:02}_{budget}_r{repeat}'
                save(out/'inputs'/f'{case}.json', row)
                cases.append(dict(case=case, base=f'route_{route_i:02}', split='controlled',
                                  repeat=repeat, experiment='difficulty', budget=budget,
                                  origin=origin, destination=destination, arms=['ours','no_model']))
    manifest = dict(created_utc=datetime.now(timezone.utc).isoformat(), seed=SEED,
                    protocol_version=2, source_sha256=hashes, cases=cases,
                    dataset=previous['dataset'],
                    dataset_revision=previous['revision'] if hashes==previous.get('source_sha256') else None,
                    selection='10 per official split; exclude previous 12; supported 10 cities; 1-4 days; no outcome filtering',
                    repeats=3, generation_jobs=sum(len(c['arms']) for c in cases),
                    model='deepseek-flash', temperature=0, model_max_calls=24,
                    search_seconds=60, generation_watchdog_seconds=90, candidate_cap=15,
                    difficulty='12 distinct ordered routes from frozen main sample; 2 days, 1 person; total budgets 1500/2500/4000/6000 CNY; identical confirmed typed inputs for full system and program-only sketches; no guarantee all budgets feasible',
                    main='30 requests outside the previous 12-case comparison x 3 methods x 3 fresh runs',
                    ablation='15 requests x 5 versions x 3 repeats; full-system runs reused from main; fixed extracted spec per request-repeat',
                    timing='End-to-end adds requirement extraction for ShortTrip; planning-only also retained. Concurrent batch latency is not isolated single-user latency.',
                    baseline='Retained ChinaTravel LLMNeSy and one-shot direct model with candidate facts; direct model has no interactive route tools',
                    recovery='Only restored plans under unchanged requirements may be delivered; relaxed suggestions are excluded')
    save(manifest_path, manifest)
    sources = [ROOT/'tools/supplement_worker.py', Path(__file__),
               ROOT/'chinatravel/personalization/integrated_planning.py',
               ROOT/'chinatravel/personalization/trip_recovery.py']
    save(out/'SOURCE_HASHES.json', {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources})
    return manifest

def worker(out, case, mode, arms):
    folder = out/case/mode
    outcome_path = folder/'OUTCOME.json'
    if outcome_path.exists() and read(outcome_path).get('state') != 'running':
        return read(outcome_path)
    folder.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, '-B', '-u', '-X', 'utf8', str(ROOT/'tools/supplement_worker.py'),
               mode, case, '--out', str(out), '--arms', *arms]
    start = time.perf_counter()
    with (folder/'worker.log').open('w', encoding='utf-8') as log:
        process = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                                   env={**os.environ, 'PYTHONUTF8':'1', 'PYTHONHASHSEED':'0',
                                        'OMP_NUM_THREADS':'1', 'OPENBLAS_NUM_THREADS':'1'})
        try:
            process.wait(timeout=180 if mode=='evaluate' else 110)
        except subprocess.TimeoutExpired:
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'], capture_output=True)
            save(outcome_path, dict(state='timeout', mode=mode, case=case,
                                    generation_seconds=time.perf_counter()-start))
        if not outcome_path.exists() or read(outcome_path).get('state') == 'running':
            save(outcome_path, dict(state='worker_error', mode=mode, case=case,
                                    returncode=process.returncode, generation_seconds=time.perf_counter()-start))
    return read(outcome_path)

def run_case(out, entry):
    case, arms = entry['case'], entry['arms']
    prep = worker(out, case, 'prepare', arms)
    if not (out/case/'snapshot.json').exists():
        return dict(case=case, state='preparation_failed', outcome=prep)
    order = arms[:]
    random.Random(SEED+sum(map(ord,case))).shuffle(order)
    for arm in order:
        worker(out, case, arm, arms)
    result = worker(out, case, 'evaluate', arms)
    return dict(case=case, state=result['state'])

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--out', type=Path, default=DEFAULT_OUT)
    p.add_argument('--workers', type=int, default=6)
    p.add_argument('--pilot', action='store_true')
    p.add_argument('--initialize-only', action='store_true')
    args=p.parse_args()
    out=args.out.resolve(); manifest=initialize(out)
    if args.initialize_only:
        print('Initialized',len(manifest['cases']),'cases;',manifest['generation_jobs'],'generation jobs');return
    cases=manifest['cases']
    if args.pilot:
        cases=[next(c for c in cases if c['experiment']=='main' and c['ablation']),
               next(c for c in cases if c['experiment']=='difficulty' and c['budget']==4000)]
    save(out/'EXECUTION.json', dict(workers=args.workers, cpu_count=os.cpu_count(),
                                   python=sys.version, started_utc=datetime.now(timezone.utc).isoformat(),pilot=args.pilot))
    finished=[]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(run_case,out,c):c for c in cases}
        for future in as_completed(futures):
            try: result=future.result()
            except Exception as e: result=dict(case=futures[future]['case'],state='orchestrator_error',error=repr(e))
            finished.append(result)
            save(out/'PROGRESS.json', dict(total=len(cases),completed=len(finished),results=finished))
            print(len(finished),'/',len(cases),result,flush=True)

if __name__=='__main__': main()
