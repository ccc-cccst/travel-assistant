"""Run six independently specified interpretation diagnostics with raw model evidence."""
import argparse
from dataclasses import asdict
from datetime import date
from functools import partial
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chinatravel.personalization.cli import DATA, environment, save
from chinatravel.personalization.local_model import request_local_json
from chinatravel.personalization.tripspec import extract_api, interpret, request_deepseek_json


CASES = [
    ('missing_people', '从南京出发到上海玩两天，想逛博物馆。', {},
     [('people', 'missing_required_field')], []),
    ('conflicting_people', '我们两个人从南京到上海玩两天。', {'people_number': 3},
     [('people', 'conflicting_values')], []),
    ('budget_units', '两个人从南京到上海玩两天，整团最多5000元，每人每餐不超过120元。', {},
     [], [('budget', 5000, 'CNY/group'), ('meal_budget', 120, 'CNY/person/meal')]),
    ('relative_date', '我们两个人明天从南京出发，到上海玩两天。', {},
     [], [('start_date', '2026-11-24', None)]),
    ('missing_appointment_details', '两个人从南京去上海玩两天，第二天下午三点有预约，请保留这个时间。', {},
     [('appointment', None)], []),
    ('generic_vs_specific', '我们两人从南京到上海玩两天，有什么景点？我特别喜欢博物馆。', {},
     [], []),
]


def checks(case, spec):
    name, _, _, requested_issues, fields = case
    result = {f'issue_{field}': any(q['field'] == field and (code is None or q['code'] == code)
                                  for q in spec['issues'])
              for field, code in requested_issues}
    for field, value, unit in fields:
        result[field] = any(item['field'] == field and item['value'] == value
                            and (unit is None or item['unit'] == unit) for item in spec['items'])
    expected_fields = {field for field, _ in requested_issues}
    if name == 'missing_people':
        result['no_invented_people'] = not any(item['field'] == 'people' for item in spec['items'])
    if name == 'missing_appointment_details':
        result['no_invented_appointment'] = not any(item['field'] == 'appointment' for item in spec['items'])
    if name == 'generic_vs_specific':
        themes = [a['value'] for a in spec['items'] if a['field'] == 'experience_theme' and a['strength'] == 'soft']
        labels = [word for value in themes for word in (value if isinstance(value, list) else [value])]
        result['specific_museum_preference'] = any('博物馆' in str(word) for word in labels)
        result['no_generic_attraction_preference'] = all('博物馆' in str(word) for word in labels)
    return result, [issue for issue in spec['issues'] if issue['field'] not in expected_fields]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--model', choices=('deepseek', 'qwen'), required=True)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--wait-e1-pilot', action='store_true', help='Wait for the E1 local-model batch to release Qwen')
    args = parser.parse_args()
    out = args.out or args.root / 'E2_diagnostics' / args.model
    out.mkdir(parents=True, exist_ok=False)

    def write_status(state, **progress):
        (out / 'STATUS.json').write_text(json.dumps({'state': state, **progress}, indent=2) + '\n', encoding='utf-8')

    if args.wait_e1_pilot:
        progress = args.root / 'E1_v2_campaign' / 'PROGRESS.json'
        deadline = time.monotonic() + 45 * 60
        write_status('waiting_for_e1_pilot')
        while time.monotonic() < deadline:
            try:
                state = json.loads(progress.read_text(encoding='utf-8'))
            except (FileNotFoundError, json.JSONDecodeError):
                state = {}
            if state.get('done', 0) >= 48:
                break
            time.sleep(10)
        else:
            write_status('e1_pilot_wait_exceeded')
            raise TimeoutError('E1 still has local trials after 45 minutes')
    write_status('running', done=0, total=len(CASES))
    env = environment(DATA)
    provider = partial(request_deepseek_json, capture_invalid=True) if args.model == 'deepseek' else request_local_json
    save(out / 'PROTOCOL.json', {'model': args.model, 'reference_date': '2026-11-23', 'cases': CASES})
    rows = []
    for case in CASES:
        name, text, form, _, _ = case
        trace = []

        def record(prompt, payload, **options):
            reply = provider(prompt, payload, **options)
            trace.append(asdict(reply))
            return reply

        spec = interpret({'raw_text': text, 'form': form}, env.support_cities,
                         provider=partial(extract_api, provider=record), reference_date=date(2026, 11, 23))
        observed, extras = checks(case, spec)
        save(out / name / 'SPEC.json', spec)
        save(out / name / 'MODEL_REPLY.json', trace)
        rows.append({'case': name, 'ready': spec['ready'], 'checks': observed,
                     'extra_issues': extras, 'issues': spec['issues'], 'model': spec['model']})
        save(out / 'SUMMARY.json', rows)
        write_status('running', done=len(rows), total=len(CASES))
        print(name, observed, 'ready=', spec['ready'], 'additional_issues=', len(extras), flush=True)
    write_status('complete', done=len(rows), total=len(CASES))


if __name__ == '__main__':
    main()
