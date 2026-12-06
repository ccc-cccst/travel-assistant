"""Exercise the shared snapshot verifier and export human review material."""
import argparse
from copy import deepcopy
from pathlib import Path
from random import Random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chinatravel.personalization.cli import DATA, environment, read, save
from chinatravel.personalization.planning_compat import audit, constructor_input, prepare_snapshot_routes
from chinatravel.personalization.world_facts import WorldFacts, clock_minutes
from chinatravel.planning.engine import Constructor
from experiments.evaluation.features import score_plan


def published(folder):
    for item in sorted(folder.glob('*/row.json')):
        row = read(item)
        if row['outcome'] != 'complete':
            continue
        versions = read(item.parent / 'RESULT.json')['group']['versions']
        card = next(v for v in versions if v['id'] == row['candidate'])
        yield row['case'], card['plan'], row['job']


def hm(value):
    return f'{value // 60:02d}:{value % 60:02d}'


def verify(root):
    out = root / 'E6_known_errors'
    out.mkdir()
    env = environment(DATA)
    facts = WorldFacts.configured(DATA)
    results = []
    inputs = list(published(root / 'e1_shorttrip_pilot_deepseek'))
    inputs += [entry for entry in published(root / 'demo_deepseek') if entry[0] == 'demo_appointment']
    for name, plan, job in inputs[:6]:
        folder = ROOT / 'result/manual' / job
        spec, snapshot = read(folder / 'request.json'), read(folder / 'WORLD_FACTS.json')
        request, _ = constructor_input(spec, snapshot=snapshot)
        prepare_snapshot_routes(request, env, facts)
        initial = audit(plan, request, env, facts)[0]
        if not initial['passed']:
            results.append({'case': name, 'normal_passed': False, 'control_issues': initial['issues']})
            continue

        cost_request = {**request, 'budget': round(initial['total_cost'] - 1, 2)}
        cases = [('budget_cap_lowered', plan, cost_request, {'budget'})]
        opening = deepcopy(plan)
        visit = next(a for d in opening['itinerary'] for a in d['activities'] if a['type'] == 'attraction')
        visit.update(start_time='00:15', end_time='00:30')
        cases.append(('outside_opening', opening, request, {'opening_hours', 'opening_segments'}))

        timing = deepcopy(plan)
        a = next(a for d in timing['itinerary'] for a in d['activities']
                 if a['transports'] and clock_minutes(a['start_time']) < 1438)
        a['transports'][-1]['end_time'] = hm(clock_minutes(a['start_time']) + 1)
        cases.append(('route_overlaps_activity', timing, request, {'activity_timeline', 'transport_timeline'}))

        if request.get('appointments'):
            appointment = request['appointments'][0]
            fixed = deepcopy(plan)
            a = next(a for d in fixed['itinerary'] if d['day'] == appointment['day'] for a in d['activities']
                     if a['type'] == 'attraction' and a['position'] == appointment['place']
                     and a['start_time'] == appointment['start_time'])
            a['end_time'] = hm(clock_minutes(a['end_time']) + 1)
            cases.append(('locked_appointment_shift', fixed, request, {'appointment_time'}))
        else:
            fixed = deepcopy(plan)
            fixed['itinerary'][-1]['activities'].pop()
            cases.append(('return_removed', fixed, request, {'roundtrip', 'roundtrip_position'}))

        records = []
        for variant, invalid, condition, expected in cases:
            report = audit(invalid, condition, env, facts)[0]
            codes = {item['code'] for item in report['issues']}
            records.append({'variant': variant, 'expected_codes': sorted(expected), 'detected': not report['passed'],
                            'target_detected': bool(codes & expected), 'actual_codes': sorted(codes)})
            save(out / name / f'{variant}.json', {'plan': invalid, 'request': condition, 'verification': report})
        results.append({'case': name, 'normal_passed': True, 'mutations': records})
        save(out / 'SUMMARY.json', results)
        print(name, sum(v['target_detected'] for v in records), '/', len(records), flush=True)


def sensitivity(root):
    out = root / 'E6_sensitivity'
    out.mkdir()
    env = environment(DATA)
    facts = WorldFacts.configured(DATA)
    sources = list(published(root / 'e1_shorttrip_pilot_deepseek'))
    sources += [entry for entry in published(root / 'demo_deepseek') if entry[0] == 'demo_appointment']
    results = []
    for case, plan, job in sources[:6]:
        folder = ROOT / 'result/manual' / job
        spec, snapshot = read(folder / 'request.json'), read(folder / 'WORLD_FACTS.json')
        request, _ = constructor_input(spec, snapshot=snapshot)
        prepare_snapshot_routes(request, env, facts)
        traveler = Constructor(request, env, 40, 1)
        base_report = audit(plan, request, env, facts)[0]
        if not base_report['passed']:
            continue
        base = score_plan(plan, request, requirements={'reviewed': True, 'items': []})
        changed = {}
        locks = {(item['day'], item['place']) for item in request.get('appointments', [])}
        for d, day in enumerate(plan['itinerary']):
            for i, (first, second) in enumerate(zip(day['activities'], day['activities'][1:])):
                if first.get('position') and second.get('position') and second['transports'] and 'slower_route' not in changed:
                    previous = sum(clock_minutes(leg['end_time']) - clock_minutes(leg['start_time'])
                                   for leg in second['transports'])
                    for mode in request.get('local_modes', ('metro', 'taxi', 'walk')):
                        legs = traveler.route(first['position'], second['position'], clock_minutes(first['end_time']), mode)
                        if not legs or clock_minutes(legs[-1]['end_time']) > clock_minutes(second['start_time']):
                            continue
                        duration = sum(clock_minutes(leg['end_time']) - clock_minutes(leg['start_time']) for leg in legs)
                        if duration <= previous:
                            continue
                        variant = deepcopy(plan)
                        variant['itinerary'][d]['activities'][i+1]['transports'] = legs
                        if audit(variant, request, env, facts)[0]['passed']:
                            changed['slower_route'] = (variant, {'added_transit_min': duration - previous, 'day': day['day']})
                            break
                if first['type'] == 'attraction' and (day['day'], first['position']) not in locks and 'compressed_slack' not in changed:
                    current = clock_minutes(first['end_time'])
                    next_start = clock_minutes(second['transports'][0]['start_time'] if second['transports']
                                               else second['start_time'])
                    gap = next_start - current
                    for added in (min(60, gap), min(30, gap), min(15, gap)):
                        if added < 10:
                            continue
                        variant = deepcopy(plan)
                        variant['itinerary'][d]['activities'][i]['end_time'] = hm(current + added)
                        if audit(variant, request, env, facts)[0]['passed']:
                            changed['compressed_slack'] = (variant, {'removed_slack_min': added, 'day': day['day']})
                            break
        items = {}
        for name, (variant, delta) in changed.items():
            value = score_plan(variant, request, requirements={'reviewed': True, 'items': []})
            key = 'T' if name == 'slower_route' else 'R'
            start, finish = base['components'][key]['score'], value['components'][key]['score']
            items[name] = {**delta, 'component': key, 'before': start, 'after': finish,
                           'direction': None if start is None or finish is None else
                           'decreased' if finish < start else 'unchanged' if finish == start else 'increased'}
            save(out / case / f'{name}.json', {'plan': variant, 'score': value})
        results.append({'case': case, 'available_legal_variants': items,
                        'missing_legal_variants': sorted({'slower_route', 'compressed_slack'} - items.keys())})
        save(out / case / 'BASE.json', {'plan': plan, 'score': base})
        save(out / 'SUMMARY.json', results)
        print(case, items, flush=True)


def blind(root):
    out = root / 'E6_blind_pairs'
    out.mkdir()
    corpus = read(root / 'CASES.json')['cases']
    archive = ROOT / 'result/experiments/P063_edit_coverage/frozen_live'
    rng = Random(20261123)
    pairs = []
    for case in corpus:
        source = archive / case['case'] / 'RESULT.json'
        if not source.is_file():
            continue
        group = read(source).get('group') or {}
        versions = [v for v in group.get('versions', []) if v['archive']['validation']['passed']]
        chosen = next((v for v in versions if v['id'] == group.get('recommendedId')), None)
        alt = next((v for v in versions if v['archive'].get('alternative') and v['id'] != group.get('recommendedId')), None)
        if not chosen or not alt:
            continue
        sides = [chosen, alt]
        rng.shuffle(sides)
        pairs.append((case, sides))
    rng.shuffle(pairs)
    keys, cards = [], []
    for index, (case, sides) in enumerate(pairs[:12], 1):
        label = f'P{index:02}'
        keys.append({'id': label, 'case': case['case'], 'split': 'calibration' if index <= 6 else 'holdout',
                     'A': sides[0]['id'], 'B': sides[1]['id']})
        cards += ['', f'## {label}', '', '> ' + case['raw_text'].replace('\n', ' ')]
        for letter, card in zip('AB', sides):
            q = card['archive']['metrics']
            cards += ['', f'### 方案 {letter}', '',
                      f"整团参考费用 ¥{q['total_cost_cny']:,.2f}，市内接驳 {q['city_transit_minutes']} 分钟，"
                      f"接驳步行 {q['access_walk_minutes']} 分钟，游览 {q['visit_minutes']} 分钟。", '']
            for day in card['plan']['itinerary']:
                timeline = ' → '.join(f"{a['start_time']}–{a['end_time']} {a.get('position', a.get('end', a['type']))}"
                                      for a in day['activities'])
                cards += [f"- 第 {day['day']} 天　{timeline}"]
    header = '# ShortTrip 行程盲选\n\n根据需求选择 A、B、相近或信息不足，写一句理由。费用与时刻采用同一批测试快照。\n'
    (out / 'CARDS.md').write_text(header + '\n'.join(cards) + '\n', encoding='utf-8')
    save(out / 'HOST_KEY.json', keys)
    save(out / 'ANSWERS_TEMPLATE.json', [{'participant': '', 'pair': key['id'], 'choice': None, 'reason': ''}
                                        for key in keys])
    print('Blind pairs:', len(keys))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('verify', 'blind', 'sensitivity'))
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    {'verify': verify, 'blind': blind, 'sensitivity': sensitivity}[args.mode](args.root)
