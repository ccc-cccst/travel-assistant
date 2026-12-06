"""Recompute PPT measures from P071, and freeze the separate prospective case manifest."""
import argparse
import csv
import hashlib
import json
import unicodedata
from collections import Counter
from pathlib import Path
from statistics import median

METHODS = ('direct', 'repair', 'chinatravel', 'shorttrip')
DIMS = ('total_cost_cny', 'city_transit_minutes', 'access_walk_minutes', 'visit_minutes')
LEVELS = ('easy', 'medium', 'human')
SEED = 'ShortTrip-P072-v1'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def archive_counts(root, manifest):
    groups = {}
    for model in ('deepseek', 'qwen'):
        ids = manifest['pilot'] if model == 'qwen' else [r['case'] for r in manifest['cases']]
        for method in METHODS:
            group = f'{method}_{model}'
            rows = [read(root / 'E1_v2_campaign' / group / case / 'COMMON_RESULT.json') for case in ids]
            assert [r['case'] for r in rows] == ids and len(ids) == len(set(ids))
            first = [r['qualified_first_s'] for r in rows if r['qualified_first_s'] is not None]
            final = [r for r in rows if (r.get('common_check') or {}).get('eligible') is True]
            counts = {
                'total': len(rows), 'final_common_pass': len(final), 'first_common_pass': len(first),
                'first_within_seconds': {s: sum(t <= s for t in first) for s in (30, 60, 120, 300)},
                'median_first_seconds_if_passed': median(first) if first else None,
                'states': dict(Counter(r['state'] for r in rows)),
                'rejection_cases_by_code': dict(Counter(k for r in rows for k, v in
                                                        (r.get('rejections') or {}).items() if v)),
                'rows': [{'case': r['case'], 'state': r['state'], 'final_common':
                          (r.get('common_check') or {}).get('eligible'), 'first_seconds': r['qualified_first_s']}
                         for r in rows],
            }
            if method == 'chinatravel':
                report = read(root / 'E1_native_format_recheck' / 'SUMMARY.json')
                counts['native_self_success'] = report['providers'][model]['native_successes']
                counts['common_after_lossless_conversion'] = report['providers'][model]['eligible']
            groups[group] = counts
    return groups


def goal_value(candidate, field):
    goal, = [g for g in candidate['goals'] if g['field'] == field]
    if goal['metric']:
        return goal['metric'], goal['direction'], goal['observed']
    return 'distinct_matching_places', 'maximize', len({p['id'] for p in goal['matched_places']})


def preference_replay(root):
    rows = []
    for pair in read(root / 'E3_program_pairs' / 'SUMMARY.json'):
        pool = read(root / 'E3_program_pairs' / pair['name'] / 'with_preference_SHARED_POOL_ASSESSMENT.json')
        candidates = {c['id']: c for c in pool['candidates'] if c['validation_report']['passed']}
        before, after = [candidates[pair['shared_pool'][k]['candidate']]
                         for k in ('without_preference', 'with_preference')]
        metric, direction, a = goal_value(before, pair['field'])
        _, _, b = goal_value(after, pair['field'])
        attainable = [goal_value(c, pair['field'])[2] for c in candidates.values()]
        best = (min if direction == 'minimize' else max)(attainable)
        rows.append({'pair': pair['name'], 'preference': pair['value'], 'eligible_pool': len(candidates),
                     'metric': metric, 'direction': direction, 'before': a, 'after': b, 'pool_best': best,
                     'switched': before['id'] != after['id'], 'before_id': before['id'], 'after_id': after['id'],
                     'before_metrics': {k: before['quality_vector'][k] for k in DIMS},
                     'after_metrics': {k: after['quality_vector'][k] for k in DIMS}})
    return rows


def normalized(text):
    return ''.join(unicodedata.normalize('NFKC', text).split())


def freeze_cases(dataset, prior):
    used_ids = {c['uid'] for c in prior['cases']}
    used_text = {normalized(c['raw_text']) for c in prior['cases']}
    cases, sources = [], {}
    for level in LEVELS:
        path = dataset / (level + '.csv')
        sources[level] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open(encoding='utf-8-sig', newline='') as stream:
            rows = sorted(csv.DictReader(stream), key=lambda r: hashlib.sha256(
                f"{SEED}|{level}|{r['uid']}".encode()).hexdigest())
        chosen = 0
        for row in rows:
            uid, raw = row['uid'], row['nature_language']
            if not (1 <= int(row['days']) <= 3) or uid in used_ids or normalized(raw) in used_text:
                continue
            cases.append({'level': level, 'uid': uid, 'raw_text': raw,
                          'form': {'origin_city': row['start_city'], 'destination_city': row['target_city'],
                                   'days': int(row['days']), 'people': int(row['people_number'])},
                          'local_pair': chosen < 2})
            used_ids.add(uid)
            used_text.add(normalized(raw))
            chosen += 1
            if chosen == 4:
                break
        if chosen != 4:
            raise ValueError(f'Insufficient distinct cases in {level}')
    return {'status': 'planned_unrun', 'seed': SEED, 'source_sha256': sources, 'cases': cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for param in ('archive', 'dataset', 'output'):
        parser.add_argument(param, type=Path)
    args = parser.parse_args()
    manifest = read(args.archive / 'CASES.json')
    replay = {'archive': 'P071', 'method_groups': archive_counts(args.archive, manifest),
              'shared_pool_preferences': preference_replay(args.archive)}
    frozen = freeze_cases(args.dataset, manifest)
    args.output.mkdir(parents=True, exist_ok=False)
    save(args.output / 'REPLAY.json', replay)
    save(args.output / 'CASES.json', frozen)


if __name__ == '__main__':
    main()
