"""Run the P073 external comparison against the original ChinaTravel sandbox."""
import argparse
import ast
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
from time import perf_counter, sleep
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parents[1]
UPSTREAM = WORKSPACE / 'ChinaTravel'
SOURCE = WORKSPACE / 'datasets' / 'ChinaTravel-Sandbox' / 'raw' / 'ChinaTravel_sandbox_zh.zip'
DB = UPSTREAM / 'chinatravel' / 'environment' / 'database'
FROZEN = WORKSPACE / 'experiment' / 'ShortTrip_P072' / 'CASES.json'
QUERIES = WORKSPACE / 'datasets' / 'ChinaTravel'
METHODS = ('direct', 'react', 'nesy', 'shorttrip')
MODELS = {'deepseek': 'deepseek-flash', 'qwen': 'qwen3.5-4b-q8'}
QWEN_PORT = 18082
DATE = '2026-11-22'
UPSTREAM_REVISION = 'f445e0011f42594fcc29b8c752ece06ded9a8218'
GATE_FILE = 'PRECHECK.json'


class Deadline(Exception):
    pass


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str, allow_nan=False) + '\n',
                         encoding='utf-8')
    for attempt in range(10):
        try:
            temporary.replace(path)
            break
        except PermissionError:
            if attempt == 9:
                raise
            sleep(.03)


def upstream():
    sys.path.insert(0, str(UPSTREAM))


def verify_data():
    revision = subprocess.check_output(['git', '-C', str(UPSTREAM), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != UPSTREAM_REVISION:
        raise RuntimeError(f'Unexpected upstream revision {revision}')
    with ZipFile(SOURCE) as source:
        files = [n for n in source.namelist() if not n.endswith('/')]
        mismatches = [n for n in files if source.read(n) != (DB.parent / n).read_bytes()]
    if mismatches:
        raise ValueError(f'Upstream data differs from the source zip: {mismatches}')
    return {'files_verified': len(files), 'archive_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
            'upstream_revision': revision}


def official_query(case):
    path = QUERIES / (case['level'] + '.csv')
    with path.open(encoding='utf-8-sig', newline='') as fp:
        row = next(r for r in csv.DictReader(fp) if r['uid'] == case['uid'])
    if row['nature_language'] != case['raw_text']:
        raise ValueError(f"Frozen raw text changed: {case['uid']}")
    return {**to_query(case), 'hard_logic_py': ast.literal_eval(row['hard_logic_py'])}


def to_query(case):
    form = case['form']
    return {'uid': case['uid'], 'nature_language': case['raw_text'], 'start_city': form['origin_city'],
            'target_city': form['destination_city'], 'days': form['days'], 'people_number': form['people'],
            'start_date': DATE}


def make_llm(provider, folder, until):
    from chinatravel.agent.llms import OpenAICompatibleLLM

    cloud = provider == 'deepseek'
    extra = {'thinking': {'type': 'disabled'}} if cloud else {'chat_template_kwargs': {'enable_thinking': False}}
    llm = OpenAICompatibleLLM(MODELS[provider], max_tokens=4096,
                             base_url='https://api.deepseek.com' if cloud else f'http://127.0.0.1:{QWEN_PORT}/v1',
                             api_key=os.environ['DEEPSEEK_API_KEY'] if cloud else 'local-llama',
                             wire_api='chat', default_request_args={'temperature': 0, 'extra_body': extra})
    llm._client_kwargs.update(max_retries=0)
    send = llm._send_request

    def call(messages, request_args):
        remaining = until - perf_counter()
        if remaining <= 0:
            raise Deadline()
        before = (llm.input_token_count, llm.output_token_count)
        entry = {'messages': messages, 'started': perf_counter()}
        try:
            response = send(messages, {**request_args, 'timeout': remaining})
            entry['response'] = response
            return response
        except Exception as error:
            entry['error'] = type(error).__name__
            raise
        finally:
            entry.update(seconds=perf_counter() - entry.pop('started'),
                         input_tokens=llm.input_token_count - before[0],
                         output_tokens=llm.output_token_count - before[1])
            with (folder / 'CALLS.jsonl').open('a', encoding='utf-8') as fp:
                fp.write(json.dumps(entry, ensure_ascii=False, default=str) + '\n')

    llm._send_request = call
    return llm


def rank_places(frame, query, limit):
    """Request-independent shortlist rule with preference/name overlap and in-snapshot coverage."""
    def affinity(row):
        fields = [row.get(k) for k in ('name', 'type', 'cuisine', 'feature')]
        score = max((len(match) for value in fields if isinstance(value, str)
                     for word in re.findall(r'[\u4e00-\u9fff]+', value)
                     for size in range(2, min(len(word), 12) + 1)
                     for left in range(len(word) - size + 1)
                     if (match := word[left:left + size]) in query), default=0)
        return -score

    rows = frame.to_dict('records')
    return sorted(rows, key=affinity)[:limit]


def direct_packet(env, query):
    city = query['target_city']
    measures = ('name', 'type', 'cuisine', 'opentime', 'endtime', 'price', 'numbed',
                'recommendmintime', 'recommendmaxtime')
    slots = [(env.attractions, 'attractions', 7), (env.restaurants, 'restaurants', 6),
             (env.accommodations, 'accommodations', 3)]
    facts = {}
    labels = []
    for obj, label, limit in slots:
        frame = obj.data[city]
        available = frame.dropna(subset=['name', 'price'])
        available = available[available['name'].isin(env.poi.data[city])]
        shortlist = rank_places(available, query['nature_language'], limit)
        facts[label] = [{k: row[k] for k in measures if k in row and str(row[k]) not in ('nan', '<NA>')}
                        for row in shortlist]
        labels.extend(row['name'] for row in shortlist)
    for direction, start, end in (('outbound', query['start_city'], city),
                                  ('return', city, query['start_city'])):
        group = {}
        for mode in ('train', 'airplane'):
            frame = env.intercitytransport._select(start, end, mode)
            if frame is None or frame.empty:
                group[mode] = []
                continue
            frame = frame.dropna(subset=['Cost', 'BeginTime', 'EndTime'])
            frame = frame[frame.BeginTime < frame.EndTime]
            ranked = frame.sort_values('EndTime' if direction == 'outbound' else 'BeginTime',
                                       ascending=direction == 'outbound')
            head = ranked.drop_duplicates('From' if direction == 'return' else 'To').head(4)
            samples = dict.fromkeys([*head.index, *ranked.sort_values('Cost').head(4).index, *ranked.head(5).index])
            cols = [k for k in ('TrainID', 'FlightID', 'From', 'To', 'BeginTime', 'EndTime', 'Cost', 'TrainType')
                    if k in frame.columns]
            group[mode] = frame.loc[list(samples)[:10], cols].fillna('').to_dict('records')
            labels.extend(item['From' if direction == 'return' else 'To'] for item in group[mode])
        facts[direction] = group

    places = list(dict.fromkeys(labels))
    edges, waypoints = {}, {}
    place_ids = {name: i for i, name in enumerate(places)}
    for start in places:
        row = {}
        for end in places:
            if start == end:
                continue
            values = []
            for mode in ('walk', 'metro', 'taxi'):
                try:
                    path = env.transportation.goto(city, start, end, '09:00', mode)
                except (TypeError, ValueError, KeyError):
                    continue
                if isinstance(path, list) and path:
                    legs = [[leg['mode'][0], waypoints.setdefault(leg['start'], len(waypoints))
                             if leg['start'] != start else None, waypoints.setdefault(leg['end'], len(waypoints))
                             if leg['end'] != end else None,
                             elapsed_minutes('09:00', leg['end_time']), round(leg['distance'], 2), leg['cost']]
                            for leg in path]
                    values.append([mode, legs])
            if values:
                row[str(place_ids[end])] = values
        edges[str(place_ids[start])] = row
    return {'facts': facts, 'place_id': places, 'waypoints': list(waypoints), 'routes_at_09_00': edges,
            'route_values': ['choice_mode', 'legs'],
            'leg_mode': {'w': 'walk', 't': 'taxi', 'm': 'metro'},
            'leg_values': ['mode', 'start_if_not_origin', 'end_if_not_destination',
                           'minutes_from_departure_to_end_of_leg', 'distance_km', 'unit_price']}


def elapsed_minutes(start, end):
    def minutes(clock):
        hh, mm = map(int, clock.split(':'))
        return 60 * hh + mm

    return minutes(end) - minutes(start)


def run_upstream(method, provider, query, folder, until):
    upstream()
    from chinatravel.agent.load_model import init_agent
    from chinatravel.environment.world_env import WorldEnv

    env = WorldEnv(lang='zh')
    llm = make_llm(provider, folder, until)
    grounded_query = ('出发地：{start_city}；目的地：{target_city}；天数：{days}；人数：{people_number}；'
                      '出发日期：{start_date}。原始需求：{nature_language}').format(**query)
    if method == 'direct':
        from chinatravel.agent.pure_neuro_agent.pure_neuro_agent import DIRECT_PROMPT

        started = perf_counter()
        packet = direct_packet(env, query)
        packet['prep_seconds'] = perf_counter() - started
        save(folder / 'FACTS.json', packet)
        content = (DIRECT_PROMPT + '\n用以下快照原始名称及班次号输出上面定义的完整 JSON。'
                   '路网对象的外层索引为起点，内层为终点，名称见 place_id。'
                   '各段到达分钟相对于该段路线起点出发时间；使用数据所列距离和单价。'
                   '中间起终点索引查 waypoints，空值分别指路线的起终点。'
                   '将 w/t/m 写为 walk/taxi/metro，地铁按每段写出。'
                   '人数影响费用，单价不要乘人数。\n'
                   + grounded_query + '\n' + json.dumps(packet, ensure_ascii=False, separators=(',', ':')))
        response = llm([{'role': 'user', 'content': content}], json_mode=True, one_line=False)
        try:
            plan = json.loads(response)
        except (ValueError, TypeError):
            plan = {'draft_text': response}
        return plan, 'returned'
    name = 'ReAct' if method == 'react' else 'LLMNeSy'
    agent = init_agent({'method': name, 'env': env, 'backbone_llm': llm, 'cache_dir': str(folder / 'cache'),
                        'log_dir': str(folder / 'cache'), 'lang': 'zh', 'debug': False})
    if method == 'react':
        result = agent(grounded_query)
        save(folder / 'TOOL_TRACE.json', result['log'])
        try:
            plan = json.loads(result['ans']) if isinstance(result['ans'], str) else result['ans']
        except (ValueError, TypeError):
            plan = {'draft_text': result['ans']}
        return plan, 'returned'
    success, plan = agent.run(query, load_cache=False, oralce_translation=False, preference_search=False)
    return plan, 'native_success' if success else 'native_no_solution'


def worker(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument('method', choices=METHODS)
    parser.add_argument('provider', choices=MODELS)
    parser.add_argument('folder', type=Path)
    parser.add_argument('seconds', type=int)
    args = parser.parse_args(argv)
    folder = args.folder
    started = load(folder / 'START.json')['perf_counter']
    query = load(folder / 'INPUT.json')
    until = started + args.seconds
    os.environ['CHINATRAVEL_OPENAI_RAISE_ERRORS'] = '1'
    try:
        if args.method == 'shorttrip':
            from ppt_external_shorttrip import run_shorttrip

            plan, state = run_shorttrip(args.provider, query, folder, until, started)
        else:
            plan, state = run_upstream(args.method, args.provider, query, folder, until)
        if isinstance(plan, dict):
            save(folder / 'PLAN_RAW.json', plan)
        save(folder / 'EXECUTION.json', {'state': state, 'seconds': perf_counter() - started})
    except Deadline:
        save(folder / 'EXECUTION.json', {'state': 'timeout', 'seconds': perf_counter() - started})
    except Exception as error:
        save(folder / 'EXECUTION.json', {'state': 'error', 'error_type': type(error).__name__,
                                        'seconds': perf_counter() - started})
        # Avoid serializing exception messages from a model transport with credential context.
        import traceback
        traceback.print_tb(error.__traceback__)
        if not type(error).__module__.startswith(('openai', 'httpx')):
            print(type(error).__name__, str(error), file=sys.stderr)
        else:
            print(type(error).__name__, file=sys.stderr)
        raise SystemExit(1)


def normalize_structure(plan):
    changes = []
    days = plan.get('itinerary')
    for day in days if isinstance(days, list) else []:
        if not isinstance(day, dict):
            continue
        activities = day.get('activities')
        for stop in activities if isinstance(activities, list) else []:
            value = stop.get('room_type') if isinstance(stop, dict) else None
            if stop and isinstance(value, str) and value.isdecimal() and stop.get('type') == 'accommodation':
                changes.append([day.get('day'), stop.get('position'), value])
                stop['room_type'] = int(value)
    return changes


def score(query, plan):
    from chinatravel.evaluation.schema_constraint import evaluate_schema_constraints
    from chinatravel.evaluation.commonsense_constraint import evaluate_commonsense_constraints
    from chinatravel.evaluation.hard_constraint import evaluate_hard_constraints_v2

    uid = query['uid']
    ids, queries, plans = [uid], {uid: query}, {uid: plan}
    schema = load(UPSTREAM / 'chinatravel/evaluation/output_schema.json')
    _, _, structure = evaluate_schema_constraints(ids, plans, schema)
    _, _, common_table, common = evaluate_commonsense_constraints(ids, queries, plans, lang='zh')
    _, _, _, _, hard_table, hard = evaluate_hard_constraints_v2(ids, queries, plans, common, lang='zh')
    return {'structure': uid in structure, 'commonsense': uid in common, 'hard': uid in hard,
            'pass': uid in set(structure) & set(common) & set(hard),
            'common_violations': [k for k, v in common_table.iloc[0].items() if k != 'data_id' and v],
            'hard_met': [bool(v) for k, v in hard_table.iloc[0].items() if k != 'data_id']}


def smoke_case():
    return {'level': 'easy', 'uid': 'e20241028160248698752',
            'raw_text': next_easy_text(),
            'form': {'origin_city': '上海', 'destination_city': '杭州', 'days': 1, 'people': 1}}


def next_easy_text():
    with (QUERIES / 'easy.csv').open(encoding='utf-8-sig', newline='') as fp:
        return next(r['nature_language'] for r in csv.DictReader(fp) if r['uid'] == 'e20241028160248698752')


def precheck(output):
    info = verify_data()
    case = smoke_case()
    ref = official_query(case)
    example = UPSTREAM / 'results/LLMNeSy_repro-75be0df8e14c' / (ref['uid'] + '.json')
    good = load(example)
    normalize_structure(good)
    bad = json.loads(json.dumps(good))
    activity = next(a for day in bad['itinerary'] for a in day['activities'] if a['type'] == 'attraction')
    activity['start_time'], activity['end_time'] = '17:00', '16:00'
    a, b = score(ref, good), score(ref, bad)
    from chinatravel.environment.world_env import WorldEnv
    world = WorldEnv(lang='zh')
    route = world("goto('杭州', '杭州南站', '西湖风景名胜区', '08:00', 'taxi')")
    route_data = route.to_dict()
    save(output / GATE_FILE, {'data': info, 'historical_case': ref['uid'], 'positive': a, 'time_conflict': b,
                              'official_tool_route': route_data})
    if not a['pass'] or b['pass'] or not route['success']:
        raise RuntimeError('Upstream precheck failed. See PRECHECK.json')


def score_trial(case, folder):
    ref = official_query(case)
    from contextlib import redirect_stdout, redirect_stderr

    results = {}
    with (folder / 'JUDGE.log').open('w', encoding='utf-8') as log, redirect_stdout(log), redirect_stderr(log):
        for filename in ('FIRST_RAW.json', 'PLAN_RAW.json'):
            path = folder / filename
            if not path.exists():
                continue
            plan = load(path)
            changes = normalize_structure(plan)
            result = score(ref, plan)
            if result['pass']:
                result['metrics'] = plan_metrics(plan)
            results[filename] = {**result, 'room_normalizations': changes}
    return results


def plan_metrics(plan):
    activities = [a for day in plan['itinerary'] for a in day['activities']]
    legs = [leg for a in activities for leg in a['transports']]
    def duration(event):
        return elapsed_minutes(event['start_time'], event['end_time'])

    return {'cost_cny': round(sum(a['cost'] for a in activities) + sum(leg['cost'] for leg in legs), 2),
            'city_transit_minutes': sum(duration(leg) for leg in legs),
            'access_walk_minutes': sum(duration(leg) for leg in legs if leg['mode'] == 'walk'),
            'visit_minutes': sum(duration(a) for a in activities if a['type'] == 'attraction'),
            'distinct_attractions': len({a['position'] for a in activities if a['type'] == 'attraction'})}


def pairs(rows):
    preferred = {(row['provider'], row['uid']): row for row in rows if row['method'] == 'shorttrip'}
    compared = []
    for row in rows:
        baseline = row['grades'].get('PLAN_RAW.json', {})
        ours = preferred.get((row['provider'], row['uid']))
        selected = ours['grades'].get('PLAN_RAW.json', {}) if ours else {}
        if row['method'] == 'shorttrip' or not (selected.get('pass') and baseline.get('pass')):
            continue
        compared.append({'uid': row['uid'], 'provider': row['provider'], 'baseline': row['method'],
                         'shorttrip': selected['metrics'], 'comparison': baseline['metrics'],
                         'delta_shorttrip_minus_comparison': {key: round(value - baseline['metrics'][key], 2)
                                                              for key, value in selected['metrics'].items()}})
    return compared


def summarize(rows):
    groups = {}
    checkpoints = (30, 60, 120, 300, 1800)
    for provider in MODELS:
        for method in METHODS:
            selected = [r for r in rows if r['method'] == method and r['provider'] == provider]
            if not selected:
                continue
            final = [r['grades'].get('PLAN_RAW.json', {}) for r in selected]
            arrivals = [r['first_eligible_s'] for r in selected if r['first_eligible_s'] is not None]
            long = [r for r in selected if r['seconds_limit'] == 1800]
            known_usage = [r for r in selected if not r['usage_incomplete']]
            groups[f'{provider}_{method}'] = {
                'n': len(selected), 'states': dict(Counter(r['state'] for r in selected)),
                'final': {key: sum(bool(g.get(key)) for g in final)
                          for key in ('structure', 'commonsense', 'hard', 'pass')},
                'qualified_at': {t: sum(s <= t for s in arrivals) for t in checkpoints if t != 1800},
                'long_n': len(long),
                'long_pass_by_1800': sum(r['first_eligible_s'] is not None and r['first_eligible_s'] <= 1800 for r in long),
                'first_eligible_n': len(arrivals), 'first_eligible_median_s': median(arrivals) if arrivals else None,
                'final_elapsed_median_s': median(r['elapsed_s'] for r in selected),
                'usage_n': len(known_usage),
                'usage_median': {k: median(r[k] for r in known_usage) if known_usage else None
                                 for k in ('model_calls', 'input_tokens_observed', 'output_tokens_observed')}}
    return groups


def trial(case, method, model, seconds, output):
    folder = output / model / case['uid'] / method
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / 'ROW.json').exists():
        return load(folder / 'ROW.json')
    if (folder / 'INPUT.json').exists():
        raise RuntimeError(f'Unfinished trial exists; preserve the folder and use a new output: {folder}')
    save(folder / 'INPUT.json', to_query(case))
    environment = {k: v for k, v in os.environ.items() if not k.startswith(('CT_', 'CHINATRAVEL_'))}
    args = [sys.executable, '-u', '-X', 'utf8', '-B', __file__, 'worker', method, model, str(folder), str(seconds)]
    with (folder / 'WORKER.log').open('w', encoding='utf-8') as log:
        start = perf_counter()
        save(folder / 'START.json', {'perf_counter': start})
        try:
            process = subprocess.run(args, env=environment, cwd=ROOT, stdout=log, stderr=log, timeout=seconds)
            execution = load(folder / 'EXECUTION.json') if (folder / 'EXECUTION.json').exists() else {
                'state': 'worker_missing_execution'}
            execution['exit_code'] = process.returncode
        except subprocess.TimeoutExpired:
            execution = {'state': 'outer_timeout'}
    ended = perf_counter() - start
    timing_file = folder / 'FIRST_SECONDS.json'
    first = load(timing_file)['seconds'] if timing_file.is_file() else None
    if method == 'shorttrip':
        parts_path = folder / 'SHORTTRIP_USAGE.json'
        calls = load(parts_path) if parts_path.is_file() else []
    else:
        calls_file = folder / 'CALLS.jsonl'
        calls = [json.loads(l) for l in calls_file.read_text(encoding='utf-8').splitlines()] if calls_file.exists() else []
    samples = {'model_calls': len(calls), 'input_tokens_observed': sum(c.get('input_tokens') or 0 for c in calls),
               'output_tokens_observed': sum(c.get('output_tokens') or 0 for c in calls)}
    try:
        grades = score_trial(case, folder)
    except Exception as err:
        grades = {'judge_error': type(err).__name__}
    eligible_time_candidates = []
    if grades.get('FIRST_RAW.json', {}).get('pass') and first is not None:
        eligible_time_candidates.append(first)
    if grades.get('PLAN_RAW.json', {}).get('pass') and execution.get('state') != 'outer_timeout':
        eligible_time_candidates.append(ended)
    row = {'level': case['level'], 'uid': case['uid'], 'method': method, 'provider': model, 'seconds_limit': seconds,
           'elapsed_s': ended, **execution, **samples, 'usage_incomplete': execution.get('state') in
           ('outer_timeout', 'timeout', 'error') or any(c.get('input_tokens') is None for c in calls),
           'first_observed_s': first,
           'first_eligible_s': min(eligible_time_candidates, default=None), 'grades': grades}
    save(folder / 'ROW.json', row)
    return row


def campaign(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--smoke-provider', choices=MODELS)
    parser.add_argument('--smoke-method', choices=METHODS)
    args = parser.parse_args(argv)
    if not args.smoke and (args.smoke_provider or args.smoke_method):
        parser.error('Provider and method filters apply only to the old-case preflight.')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    upstream()
    if not (output / GATE_FILE).exists():
        precheck(output)
    else:
        pre = load(output / GATE_FILE)
        if not pre['positive']['pass'] or pre['time_conflict']['pass'] or not pre['official_tool_route']['success']:
            raise RuntimeError('The saved precheck failed')
    cases = [smoke_case()] if args.smoke else load(FROZEN)['cases']
    if not args.smoke:
        for level, expected in load(FROZEN)['source_sha256'].items():
            if hashlib.sha256((QUERIES / (level + '.csv')).read_bytes()).hexdigest() != expected:
                raise RuntimeError(f'Frozen public query file changed: {level}')
    firsts = {level: next(c['uid'] for c in cases if c['level'] == level) for level in {c['level'] for c in cases}}
    matrix = []
    for i, case in enumerate(cases):
        for model in MODELS:
            if args.smoke_provider and model != args.smoke_provider:
                continue
            if model == 'qwen' and not (args.smoke or case['local_pair']):
                continue
            order = (i + (model == 'qwen')) % len(METHODS)
            for method in METHODS[order:] + METHODS[:order]:
                if args.smoke_method and method != args.smoke_method:
                    continue
                limit = 120 if args.smoke else 1800 if model == 'deepseek' and case['uid'] in firsts.values() else 300
                matrix.append((case, method, model, limit))
    save(output / 'MATRIX.json', [{'uid': c['uid'], 'level': c['level'], 'method': a, 'provider': b, 'seconds': s}
                                 for c, a, b, s in matrix])
    rows = []
    for case, method, model, seconds in matrix:
        save(output / 'PROGRESS.json', {'done': len(rows), 'total': len(matrix), 'current':
                                       {'uid': case['uid'], 'method': method, 'provider': model}})
        print(f"{len(rows)}/{len(matrix)} {model} {case['uid']} {method}", flush=True)
        rows.append(trial(case, method, model, seconds, output))
        save(output / 'ROWS.json', rows)
        save(output / 'SUMMARY.json', summarize(rows))
        save(output / 'PAIRS.json', pairs(rows))
    save(output / 'PROGRESS.json', {'done': len(rows), 'total': len(matrix), 'current': None})


if __name__ == '__main__':
    sys.modules['run_ppt_external'] = sys.modules[__name__]
    if sys.argv[1:2] == ['worker']:
        worker(sys.argv[2:])
    else:
        campaign(sys.argv[1:])
