"""Recheck archived ChinaTravel plans after losslessly converting numeric room types."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from run_ppt_e1_campaign import case_args, direct, evaluate_draft, ModelReply, published_check


def normalize_room_types(plan):
    normalized = deepcopy(plan)
    changes = []
    for day, group in enumerate(normalized['itinerary']):
        for index, activity in enumerate(group['activities']):
            value = activity.get('room_type')
            if activity['type'] == 'accommodation' and isinstance(value, str) and value.isdecimal():
                activity['room_type'] = int(value)
                changes.append({'path': ['itinerary', day, 'activities', index, 'room_type'],
                                'before': value, 'after': activity['room_type']})
    return normalized, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    campaign = args.root / 'E1_v2_campaign'
    manifest = direct.read(args.root / 'CASES.json')
    cases = {case['case']: case for case in manifest['cases']}
    date = direct.read(args.root / 'CONFIG.json')['comparison_date']
    rows = [r for r in direct.read(campaign / 'SUMMARY.json') if r['arm'] == 'native']
    env = direct.environment(direct.DATA)
    facts = direct.WorldFacts.configured(direct.DATA)
    args.output.mkdir(parents=True)
    results = []
    for row in rows:
        provider, case_id = row['provider'], row['case']
        source = campaign / ('chinatravel_' + provider) / case_id / 'PLAN.json'
        result = {'case': case_id, 'provider': provider, 'state': row['state'],
                  'native_success': bool(row.get('native_success')), 'first_s': row.get('first_s'),
                  'normalized_eligible': False}
        if result['native_success']:
            original = direct.read(source)
            plan, changes = normalize_room_types(original)
            case = cases[case_id]
            spec = evaluate_draft('', case_args(case, date), env.support_cities, ModelReply())
            checked = published_check(case, plan, spec, env, facts, manifest)
            result.update(changes=changes, normalized_eligible=checked['eligible'], common_check=checked,
                          original_common_check=row['common_check'])
            direct.save(args.output / provider / case_id / 'PLAN_NORMALIZED.json', plan)
            print(provider, case_id, 'changes=', len(changes), 'eligible=', checked['eligible'], flush=True)
        results.append(result)

    grouped = {}
    for provider in ('deepseek', 'qwen'):
        subset = [r for r in results if r['provider'] == provider]
        grouped[provider] = {
            'trials': len(subset), 'native_successes': sum(r['native_success'] for r in subset),
            'eligible': sum(r['normalized_eligible'] is True for r in subset),
            'outer_timeouts': sum(r['state'] == 'outer_timeout' for r in subset),
            'schema_edits': sum(len(r.get('changes', [])) for r in subset),
            'errors': dict(Counter(issue['code'] for r in subset
                                   for issue in ((r.get('common_check') or {}).get('snapshot') or {}).get('issues', []))),
        }
    direct.save(args.output / 'SUMMARY.json', {'method': 'Convert only digit-only accommodation room_type to int',
                                               'providers': grouped, 'rows': results})
    print(json.dumps(grouped, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
