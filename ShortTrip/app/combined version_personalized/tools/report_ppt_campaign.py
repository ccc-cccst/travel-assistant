"""Summarize E1 without changing the running campaign and score E2 from saved TripSpecs."""
import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import sys
from time import monotonic, sleep


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def median_of(values):
    recorded = [v for v in values if v is not None]
    return {'n': len(recorded), 'median': round(median(recorded), 2) if recorded else None}


def group_metrics(rows):
    qualified = [r for r in rows if (r.get('common_check') or {}).get('eligible') is True]
    known_usage = [r for r in rows if r.get('state') != 'outer_timeout' and not r.get('usage_incomplete')]
    return {
        'n': len(rows), 'qualified_final': len(qualified),
        'outer_timeouts': sum(r['state'] == 'outer_timeout' for r in rows),
        'states': dict(Counter(r['state'] for r in rows)),
        'first_qualified_s': median_of(r.get('qualified_first_s') for r in rows),
        'final_s': median_of(r.get('elapsed_s') for r in rows),
        'qualified_with_alternatives': sum(bool(r.get('alternatives')) for r in qualified),
        'usage_completed_runs': {key: median_of(r.get('token_summary', {}).get(key) for r in known_usage)
                                 for key in ('input_tokens', 'output_tokens', 'model_calls')},
    }


def summarize_e1(rows, pilot):
    return {scope: {provider: {arm: group_metrics([
        r for r in rows if r['provider'] == provider and r['arm'] == arm
        and (scope == 'all' or r['case'] in pilot)
    ]) for arm in ('direct', 'repair', 'native', 'shorttrip')} for provider in ('deepseek', 'qwen')}
            for scope in ('paired_six', 'all')}


def quality(campaign, row):
    arm, provider = row['arm'], row['provider']
    run = campaign / (('chinatravel' if arm == 'native' else arm) + '_' + provider) / row['case']
    if arm == 'shorttrip':
        group = read(run / 'RESULT.json')['group']
        archive = next(v['archive'] for v in group['versions'] if v['id'] == group['recommendedId'])
        return archive['metrics'], archive['goals']
    if arm == 'native':
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from chinatravel.personalization.plan_assessment import _metrics
        plan = read(run / 'PLAN.json')
        baseline = {'total_cost_cny': row['common_check']['snapshot']['total_cost']}
        metrics = _metrics(plan, baseline)
        for key in ('city_transit_minutes', 'access_walk_minutes', 'visit_minutes'):
            metrics[key] = sum(day[key] for day in metrics['days'])
        return metrics, None
    attempt = run / ('repair' if (run / 'repair').is_dir() else 'draft')
    assessment = read(attempt / 'PLAN_ASSESSMENT.json')
    picked = next(c for c in assessment['candidates'] if c['id'] == assessment['selection']['recommended_id'])
    return picked['quality_vector'], picked['goals']


def paired_quality(campaign, rows):
    fields = ('total_cost_cny', 'city_transit_minutes', 'access_walk_minutes', 'visit_minutes')
    by_case = {}
    for row in rows:
        if (row.get('common_check') or {}).get('eligible') is not True:
            continue
        key = (row['provider'], row['arm'])
        metrics, goals = quality(campaign, row)
        by_case.setdefault(row['case'], {})[key] = {'metrics': {field: metrics[field] for field in fields},
                                                   'goals': goals, 'first_s': row['qualified_first_s']}
    pairs = []
    for cid, variants in by_case.items():
        for left, right in combinations(sorted(variants), 2):
            same_provider = left[0] == right[0]
            same_arm = left[1] == right[1]
            if same_provider or same_arm:
                a, b = variants[left], variants[right]
                pairs.append({'case': cid, 'left': list(left), 'right': list(right), 'left_values': a,
                              'right_values': b, 'right_minus_left': {
                                  field: round(b['metrics'][field] - a['metrics'][field], 2) for field in fields}})
    return pairs


def norm(value):
    return ''.join(str(value).lower().translate(str.maketrans({'（': '(', '）': ')'})).split())


def condition(spec, key, values, strength, scope):
    observed = [item for item in spec['items'] if item['field'] in key.split('|')]
    found = any(norm(entry) in {norm(value) for value in values}
                and (strength is None or item['strength'] == strength)
                and (scope is None or item['scope'] == scope)
                and (key not in ('budget', 'budget_target') or item['unit'] == 'CNY/group')
                for item in observed
                for entry in (item['value'] if isinstance(item['value'], list) else [item['value']]))
    return {'field': key, 'expected': values, 'strength': strength, 'scope': scope, 'retained': found,
            'observed': [{k: item[k] for k in ('field','value','strength','unit','scope')} for item in observed]}


def summarize_e2(campaign, cases, reference):
    result = {}
    for model in ('deepseek', 'qwen'):
        rows = []
        for case in cases:
            cid = case['case']
            path = campaign / ('shorttrip_' + model) / cid / 'SPEC.json'
            if not path.is_file():
                continue
            spec = read(path)
            label = reference[cid]
            criteria = [(k, [v], 'fact', None) for k, v in case['corpus_core'].items()
                        if k not in label.get('exclude_core', [])]
            criteria += label.get('fields', [])
            expected_issues = set(label.get('confirm', []))
            observed_issues = {i['field'] for i in spec['issues'] if i['blocking']}
            rows.append({'case': cid, 'ready': spec['ready'], 'raw_text_preserved': spec.get('raw_text') == case['raw_text'],
                         'conditions': [condition(spec, *criterion) for criterion in criteria],
                         'confirmed_expected_ambiguity': sorted(expected_issues & observed_issues),
                         'missing_expected_clarification': sorted(expected_issues - observed_issues),
                         'other_blocking_fields': sorted(observed_issues - expected_issues),
                         'model': spec.get('model', {})})
        checks = [item for row in rows for item in row['conditions']]
        strengths = {s: {'retained': sum(a['retained'] for a in checks if a['strength'] == s),
                         'total': sum(a['strength'] == s for a in checks)} for s in ('fact', 'hard', 'soft', None)}
        result[model] = {'n': len(rows), 'by_strength': {str(k): v for k, v in strengths.items()},
                         'complete_conditions': sum(all(c['retained'] for c in r['conditions']) for r in rows),
                         'raw_text_preserved': sum(r['raw_text_preserved'] for r in rows),
                         'cases': rows}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--wait', action='store_true')
    parser.add_argument('--publish', type=Path)
    args = parser.parse_args()
    root = args.root
    campaign = root / 'E1_v2_campaign'
    manifest = read(root / 'CASES.json')
    labels = read(root / 'E2_REFERENCE_CONSTRAINTS.json')['cases']
    assert set(labels) == {case['case'] for case in manifest['cases']}
    deadline = monotonic() + 10 * 3600
    while True:
        try:
            rows = read(campaign / 'SUMMARY.json')
            state = read(campaign / 'PROGRESS.json')
            e2 = summarize_e2(campaign, manifest['cases'], labels)
            pairs = paired_quality(campaign, rows)
        except json.JSONDecodeError:
            # The original runner may be replacing a JSON file while this reader polls.
            sleep(1)
            continue
        e1 = {'executed': len(rows), 'campaign': state, 'groups': summarize_e1(rows, set(manifest['pilot'])),
              'successful_quality_pairs': pairs}
        for folder in (root, args.publish):
            if folder is not None:
                write(folder / 'E1_GROUP_RESULTS.json', e1)
                write(folder / 'E2_CAMPAIGN_REVIEW.json', {'campaign': state, 'providers': e2})
        if not args.wait or state.get('state') in ('complete', 'adapter_review_needed') or monotonic() >= deadline:
            break
        sleep(60)


if __name__ == '__main__':
    main()
