"""Execute the frozen four-arm ShortTrip E1 campaign and save incremental results."""
import argparse
from collections import Counter
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from statistics import median
from subprocess import TimeoutExpired, run
import sys
from time import monotonic, sleep
from uuid import uuid4

from run_ppt_e1_pilot import case_args, direct
from report_p036 import check_raw_plans
from chinatravel.personalization.planning_compat import audit, constructor_input, prepare_snapshot_routes
from chinatravel.personalization.tripspec import ModelReply, evaluate_draft


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(__file__).with_name('run_ppt_e1_pilot.py')
ARMS = ('shorttrip', 'direct', 'repair', 'native')


def load_web_checker():
    source = ROOT.parent / 'shorttrip-webui/shorttrip-webui/webui/check_planning.py'
    spec = spec_from_file_location('e1_workbench', source)
    checker = module_from_spec(spec)
    spec.loader.exec_module(checker)
    return checker


def shorttrip(case, model, folder, date, seconds, checker):
    folder.mkdir(parents=True)
    started = monotonic()
    url = 'http://127.0.0.1:8795'
    form = case_args(case, date)
    spec = checker.call(url, 'interpret', {'raw_text': case['raw_text'], 'form': form,
                                         'model_provider': model}, timeout=60)
    direct.save(folder / 'SPEC.json', spec)
    row = {'state': 'needs_confirmation', 'interpretation': spec.get('model'), 'issues': spec['issues'],
           'first_s': None}
    if not spec['ready']:
        return {**row, 'elapsed_s': monotonic() - started}, None
    job = checker.call(url, 'start', {'request_id': spec['request_id'], 'request_revision': spec['request_revision'],
                                    'submission_id': uuid4().hex})
    row['job'] = job['id']
    first = None
    while monotonic() - started < seconds:
        status = checker.call(url, 'job', query={'id': job['id']}, timeout=8)
        group = status.get('group') or {}
        versions = group.get('versions', [])
        if versions and first is None:
            first_card = next((v for v in versions if v['id'] == group.get('firstId')), versions[0])
            first = (monotonic() - started, first_card['plan'])
        if status['state'] not in ('starting', 'queued', 'planning'):
            break
        sleep(.85)
    else:
        status = {'state': 'outer_timeout', 'group': None}
    direct.save(folder / 'RESULT.json', status)
    group = status.get('group') or {}
    versions = group.get('versions', [])
    chosen = next((v for v in versions if v['id'] == group.get('recommendedId')), None)
    row.update(state=status['state'], elapsed_s=monotonic() - started, interpretation=spec.get('model'),
               planning=status.get('model'), metrics=chosen['archive']['metrics'] if chosen else None,
               alternatives=sum(bool(v['archive'].get('alternative')) for v in versions),
               first_s=first[0] if first else None)
    if first:
        direct.save(folder / 'FIRST_PLAN.json', first[1])
    return row, chosen['plan'] if chosen else None


def subrun(case, arm, model, out, manifest, date, seconds):
    arm_name = ('chinatravel' if arm == 'native' else arm) + '_' + model
    folder = out / arm_name / case['case']
    launch = [sys.executable, '-B', '-X', 'utf8', str(SCRIPT), '--manifest', str(manifest),
              '--output', str(out), '--model', model, '--arm', arm, '--case', case['case'], '--date', date,
              '--seconds', str(seconds)]
    log = out / 'process_logs' / (arm_name + '_' + case['case'] + '.log')
    log.parent.mkdir(exist_ok=True)
    with log.open('w', encoding='utf-8') as stream:
        try:
            proc = run(launch, stdout=stream, stderr=stream, cwd=ROOT, timeout=seconds + 5)
        except TimeoutExpired:
            return folder, {'state': 'outer_timeout', 'elapsed_s': seconds + 5, 'usage_incomplete': True}, None
    path = folder / 'row.json'
    if proc.returncode or not path.is_file():
        return folder, {'state': 'adapter_error', 'return_code': proc.returncode}, None
    row = direct.read(path)
    if arm == 'native':
        path = folder / 'PLAN.json'
        plan = direct.read(path) if row.get('native_success') and path.is_file() else None
        if plan:
            row['first_s'] = row.get('elapsed_s')
    else:
        attempt = 'repair' if (folder / 'repair').is_dir() else 'draft'
        path = folder / attempt / 'CANDIDATE_ARCHIVE.json'
        items = direct.read(path)['archive'] if path.is_file() else []
        plan = items[0]['itinerary'] if items else None
        row['first_s'] = row.get('first_common_check_seconds')
        row['elapsed_s'] = row.get('elapsed_seconds')
    return folder, row, plan


def published_check(case, plan, spec, env, facts, data):
    if plan is None:
        return None
    try:
        desk = check_raw_plans([(case['case'], plan)], data)
        request, _ = constructor_input(spec)
        prepare_snapshot_routes(request, env, facts)
        report = audit(plan, request, env, facts)[0]
        return {'eligible': report['passed'] and not desk['failed'], 'snapshot': report, 'raw_text_subset': desk}
    except (KeyError, ValueError, AttributeError, TypeError) as error:
        return {'eligible': None, 'adapter_error': type(error).__name__, 'detail': str(error)[:250]}


def usage(row):
    if 'input_tokens' in row:
        return {'input_tokens': row['input_tokens'], 'output_tokens': row['output_tokens'],
                'model_calls': row['model_calls']}
    if 'call_usage' in row:
        counts = row['call_usage']
        calls = row['model_calls']
    else:
        models = [row.get('interpretation'), row.get('planning')]
        counts = [m.get('usage') or {} for m in models if m and m.get('attempts', m.get('requests', 0))]
        calls = sum(m.get('attempts', m.get('requests', 0)) for m in models if m)
    return {'input_tokens': sum(u['prompt_tokens'] for u in counts)
            if counts and all('prompt_tokens' in u for u in counts) else None,
            'output_tokens': sum(u['completion_tokens'] for u in counts)
            if counts and all('completion_tokens' in u for u in counts) else None,
            'model_calls': calls or None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--pilot-only', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    manifest = root / 'CASES.json'
    data = direct.read(manifest)
    config = direct.read(root / 'CONFIG.json')
    date = config['comparison_date']
    seconds = config['shared_outer_seconds']
    out = root / ('E1_v2_pilot' if args.pilot_only else 'E1_v2_campaign')
    out.mkdir()
    direct.save(out / 'PROTOCOL.json', {'deadline_s': seconds, 'date': date, 'arms': ARMS,
        'common_form': 'Frozen benchmark origin, destination, days, people and user-selected date for all arms',
        'data': 'V20 frozen source, native eligible tables from P070, each arm uses its own retrieval',
        'common_evaluation': 'Same snapshot validator and independently desk-coded P036 reference subset',
        'first_result': 'Actual delivery time, conditionally eligible after independent desk and snapshot check',
        'direct_provider': 'keyword lookup from raw text, then complete plan, with one retry in repair arm'})
    checker = load_web_checker()
    env = direct.environment(direct.DATA)
    facts = direct.WorldFacts.configured(direct.DATA)
    all_cases = data['cases']
    pilot = [c for c in all_cases if c['case'] in data['pilot']]
    batches = [(case, model) for case in pilot for model in ('deepseek', 'qwen')]
    if not args.pilot_only:
        batches.extend((c, 'deepseek') for c in all_cases if c['case'] not in data['pilot'])
    rows = []
    total = len(batches) * len(ARMS)
    for index, (case, model) in enumerate(batches):
        order = ARMS[index % len(ARMS):] + ARMS[:index % len(ARMS)]
        spec = evaluate_draft('', case_args(case, date), env.support_cities, ModelReply())
        for arm in order:
            folder = out / (('chinatravel' if arm == 'native' else arm) + '_' + model) / case['case']
            direct.save(out / 'PROGRESS.json', {'done': len(rows), 'total': total, 'running': [case['case'], model, arm]})
            try:
                if arm == 'shorttrip':
                    row, plan = shorttrip(case, model, folder, date, seconds, checker)
                else:
                    folder, row, plan = subrun(case, arm, model, out, manifest, date, seconds)
            except (OSError, ValueError, RuntimeError, KeyError) as error:
                row, plan = {'state': 'adapter_error', 'error': type(error).__name__, 'detail': str(error)[:200]}, None
            grade = published_check(case, plan, spec, env, facts, data)
            first_check = grade
            first_path = folder / 'FIRST_PLAN.json'
            if first_path.is_file():
                first_check = published_check(case, direct.read(first_path), spec, env, facts, data)
            row['common_check'] = grade
            row['first_common_check'] = first_check
            row['qualified_first_s'] = row.get('first_s') if first_check and first_check['eligible'] else None
            row.update(case=case['case'], level=case['level'], arm=arm, provider=model, token_summary=usage(row))
            direct.save(folder / 'COMMON_RESULT.json', row)
            rows.append(row)
            direct.save(out / 'SUMMARY.json', rows)
            print(len(rows), '/', total, case['case'], model, arm, row['state'], flush=True)
        if index + 1 == len(pilot) * 2:
            errors = [r for r in rows if r['state'] == 'adapter_error' or
                      (r['common_check'] and r['common_check'].get('adapter_error'))]
            if errors:
                direct.save(out / 'PROGRESS.json', {'state': 'adapter_review_needed', 'done': len(rows), 'total': total,
                                                   'errors': len(errors)})
                return
    grouped = {}
    for model in ('deepseek', 'qwen'):
        for arm in ARMS:
            group = [r for r in rows if r['arm'] == arm and r['provider'] == model]
            times = [r['qualified_first_s'] for r in group if r['qualified_first_s'] is not None]
            grouped[model + '_' + arm] = {'count': len(group), 'states': Counter(r['state'] for r in group),
                                         'first_qualified': len(times), 'median_first_s': median(times) if times else None}
    direct.save(out / 'METRICS.json', grouped)
    direct.save(out / 'PROGRESS.json', {'state': 'complete', 'done': len(rows), 'total': total})


if __name__ == '__main__':
    main()
