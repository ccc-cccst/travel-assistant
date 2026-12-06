"""Collect reproducible offline checks for the P071 experiment artifacts."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chinatravel.personalization.cli import DATA, environment, read, save
from chinatravel.personalization.world_facts import WorldFacts


def demo(folder):
    reviews = []
    for model in ('deepseek', 'qwen'):
        for target in sorted((folder / f'demo_{model}').glob('*/row.json')):
            row = read(target)
            entry = {key: row.get(key) for key in ('case', 'job', 'url', 'outcome', 'issues', 'elapsed_s',
                                                   'interpret_s', 'first_s', 'alternatives')}
            entry['model'] = model
            if row['outcome'] == 'complete':
                status = read(target.parent / 'RESULT.json')
                card = next(v for v in status['group']['versions'] if v['id'] == row['candidate'])
                plan = card['plan']
                metrics = card['archive']['metrics']
                activities = [(d['day'], a) for d in plan['itinerary'] for a in d['activities']]
                trains = [(day, a) for day, a in activities if a['type'] == 'train']
                report = read(ROOT / 'result/manual' / row['job'] / 'PLAN_ASSESSMENT.json')
                evaluated = next(c for c in report['candidates'] if c['id'] == row['candidate'])
                entry['checks'] = {
                    'party': plan['people_number'] == 2,
                    'four_days': len(plan['itinerary']) == 4,
                    'cities': (plan['start_city'], plan['target_city']) == ('南京', '上海'),
                    'highspeed_round_trip': len(trains) == 2 and all(a['TrainID'].startswith('G') for _, a in trains)
                    and '上海' in trains[0][1]['end'] and '南京' in trains[-1][1]['end'] and trains[-1][0] == 4,
                    'budget': metrics['total_cost_cny'] <= 8000,
                    'museum': any(a['type'] == 'attraction' and '博物馆' in a['position'] for _, a in activities),
                    'cuisine': any(g['field'] == 'cuisine' and g['value'] == '本帮菜' and g['status'] == 'matched'
                                   for g in evaluated['goals']),
                    'snapshot_verified': evaluated['validation_report']['passed'],
                }
                if row['case'] == 'demo_appointment':
                    entry['checks']['appointment'] = any(
                        day == 2 and a.get('position') == '上海博物馆' and a['start_time'] == '15:00'
                        and a['end_time'] == '16:00' for day, a in activities)
                entry.update(metrics=metrics, first_including_interpret_s=round(row['first_s'] + row['interpret_s'], 2),
                             goal_evidence=evaluated['goals'],
                             itinerary=[{'day': day, 'type': a['type'], 'name': a.get('position', a.get('TrainID')),
                                         'start': a['start_time'], 'end': a['end_time']} for day, a in activities])
            reviews.append(entry)
    save(folder / 'DEMO_REVIEW.json', reviews)
    print(json.dumps([{k: row.get(k) for k in ('case', 'model', 'outcome', 'first_including_interpret_s', 'checks')}
                      for row in reviews], ensure_ascii=False))


# Pilot references read from the frozen user queries, without using generated fields.
REQUIREMENTS = {
    'easy_299': [('intercity_mode', '飞机', 'hard')],
    'easy_195': [('experience_theme', '红色景点', 'soft')],
    'medium_57': [('budget', 6900, 'hard'), ('room_count', 2, 'hard'), ('room_type', '双床房', 'fact'),
                  ('cuisine', '清真菜', 'soft')],
    'medium_128': [('budget', 6000, 'hard'), ('room_count', 1, 'hard'), ('room_type', '大床房', 'fact'),
                   ('attraction', '成都大熊猫繁育研究基地', 'soft'), ('experience_theme', '自然风光', 'soft')],
    'human_13': [],
    'human_30': [],
}


def interpret(folder):
    cases = read(folder / 'PILOT_CASES.json')['cases']
    results = []
    for model in ('deepseek', 'qwen'):
        for case in cases:
            cid = case['case']
            spec = read(folder / f'e1_shorttrip_pilot_{model}' / cid / 'SPEC.json')
            reference = [(key, value, 'fact') for key, value in case['corpus_core'].items()
                         if (cid, key) not in {('human_30', 'destination_city'), ('easy_299', 'people')}]
            reference.extend(REQUIREMENTS[cid])
            observed = []
            for key, value, strength in reference:
                items = [a for a in spec['items'] if a['field'] == key]
                matches = [a for a in items if a['value'] == value or (
                    key == 'experience_theme' and value == '自然风光' and a['value'] == '自然风光景点')]
                complete = any(a['strength'] == strength and
                               (key != 'budget' or a['unit'] == 'CNY/group') for a in matches)
                observed.append({'field': key, 'value': value, 'strength': strength, 'retained': complete,
                                 'observed': [{k:a[k] for k in ('value','strength','unit','scope')} for a in items]})
            expected_confirmation = {'destination_city'} if cid == 'human_30' else set()
            asked = {q['field'] for q in spec['issues']}
            results.append({'case': cid, 'model': model, 'ready': spec['ready'], 'conditions': observed,
                            'confirmed_expected_ambiguity': sorted(asked & expected_confirmation),
                            'unexpected_confirmation': sorted(asked - expected_confirmation),
                            'issues': spec['issues']})
    summary = {}
    for model in ('deepseek', 'qwen'):
        group = [r for r in results if r['model'] == model]
        checks = [c for r in group for c in r['conditions']]
        hard = [c for c in checks if c['strength'] == 'hard']
        summary[model] = {'inputs': len(group), 'conditions_retained': sum(c['retained'] for c in checks),
                          'conditions_checked': len(checks), 'hard_retained': sum(c['retained'] for c in hard),
                          'hard_checked': len(hard), 'ready': sum(r['ready'] for r in group),
                          'requests_with_unexpected_confirmation': sum(bool(r['unexpected_confirmation']) for r in group),
                          'expected_destination_clarifications': sum(bool(r['confirmed_expected_ambiguity']) for r in group)}
    save(folder / 'E2_PILOT_REVIEW.json', {'summary': summary, 'cases': results})
    print(json.dumps(summary, ensure_ascii=False))


def catalog(folder):
    environment(DATA)
    facts = WorldFacts.configured(DATA)
    rng = Random(20261123)
    audits = []
    for city in ('西安', '厦门'):
        for kind in ('attraction', 'restaurant', 'accommodation'):
            rows, _ = facts._catalog(city, kind)
            for row in rng.sample(sorted(rows, key=lambda r: r['record_id']), 10):
                point = facts._place(row)
                sourced = point['source']
                source_file = DATA / sourced['file']
                checks = {
                    'id_and_coordinates_consistent': False,
                    'catalog_routable': point['planning_catalog'] and point['routable_in_snapshot'],
                    'has_price_number': point['price']['value'] is not None,
                    'usable_snapshot_price': point['price']['usable_for_snapshot_budget'],
                    'has_hours': bool(point['opening']['windows_minutes']) if kind != 'accommodation' else None,
                    'has_tag': bool(point['tags']['values']),
                    'local_source_sha_matches': bool(sourced['sha256'] and
                                                     facts._hash(source_file) == sourced['sha256']),
                    'has_supplemental_source_metadata': bool(point['supplemental_sources']),
                }
                found = facts.place(city, point['id'], kind)
                checks['id_and_coordinates_consistent'] = (found['status'] == 'found' and
                    found['records'][0]['name'] == point['name'] and
                    found['records'][0]['location'] == point['location'])
                audits.append({'city': city, 'kind': kind, 'point': point, 'checks': checks})
    summary = {
        city: {field: sum(row['checks'][field] is True for row in audits if row['city'] == city)
               for field in audits[0]['checks']}
        for city in ('西安', '厦门')
    }
    save(folder / 'E4_SNAPSHOT_AUDIT60.json', {'seed': 20261123, 'snapshot': facts.version,
         'scope': 'catalog to stable-ID lookup and local file digest; no web or browser evidence',
         'summary': summary, 'records': audits})
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('demo', 'interpret', 'catalog'))
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    {'demo': demo, 'interpret': interpret, 'catalog': catalog}[args.mode](args.folder)
