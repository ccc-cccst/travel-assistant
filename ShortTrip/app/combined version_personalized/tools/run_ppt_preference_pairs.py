"""Replay six single-preference pairs on the same P071 snapshot and compare a shared archive."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chinatravel.personalization.cli import DATA, environment, read, save
from chinatravel.personalization.integrated_planning import run_trip_plan
from chinatravel.personalization.plan_assessment import evaluate_archive
from chinatravel.personalization.tripspec import label_tuple
from chinatravel.personalization.world_facts import WorldFacts


PAIRS = (
    ('interest_red_culture', 'e1_shorttrip_pilot_deepseek/easy_195', 'experience_theme', 'local_experience', '红色景点'),
    ('interest_nature', 'e1_shorttrip_pilot_deepseek/medium_128', 'experience_theme', 'local_experience', '自然风光'),
    ('cuisine_local', 'demo_deepseek/demo_relaxed', 'cuisine', 'food', '本帮菜'),
    ('cuisine_halal', 'e1_shorttrip_pilot_deepseek/medium_57', 'cuisine', 'food', '清真菜'),
    ('pace_relaxed', 'e1_shorttrip_pilot_deepseek/human_13', 'pace', 'local_experience', '舒缓'),
    ('pace_full', 'e1_shorttrip_pilot_deepseek/easy_299', 'pace', 'local_experience', '充实'),
)


def variant(spec, field, scope, value=None):
    revised = deepcopy(spec)
    revised['items'] = [a for a in revised['items'] if a['field'] != field]
    if value is not None:
        revised['items'].append(label_tuple(field, 'prefer', None, scope, 'soft', value,
                                            {'type': 'form', 'path': 'test_profile.' + field}))
    return revised


def selection(assessment, field):
    chosen = assessment['selection']['recommended_id']
    selected = next((c for c in assessment['candidates'] if c['id'] == chosen), None)
    return {'candidate': chosen, 'verified': assessment['verified_count'],
            'metrics': selected['quality_vector'] if selected else {},
            'goal': [g for g in selected['goals'] if g['field'] == field] if selected else [],
            'places': [{'day': p['day'], 'name': p['name'], 'start': p['start_time'], 'end': p['end_time']}
                       for p in selected['places']] if selected else []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    out = args.root / 'E3_program_pairs'
    out.mkdir()
    env = environment(DATA)
    facts = WorldFacts.configured(DATA)
    results = []
    for name, source, field, scope, value in PAIRS:
        baseline = read(args.root / source / 'SPEC.json')
        pair = out / name
        pair.mkdir()
        specs = {key: variant(baseline, field, scope, value if key == 'with_preference' else None)
                 for key in ('without_preference', 'with_preference')}
        rows, snapshots, union = {}, {}, {}
        for key, spec in specs.items():
            target = pair / key
            tick = perf_counter()
            status = run_trip_plan(spec, target, env, facts, model=False, seconds=40, candidates=12)
            elapsed = perf_counter() - tick
            rows[key] = {'state': status['state'], 'seconds': round(elapsed, 3)}
            report = target / 'PLAN_ASSESSMENT.json'
            if report.is_file():
                rows[key].update(selection(read(report), field))
            archive = target / 'CANDIDATE_ARCHIVE.json'
            if not archive.is_file():
                continue
            snapshots[key] = read(target / 'WORLD_FACTS.json')
            for item in read(archive)['archive']:
                plan = json.dumps(item['itinerary'], ensure_ascii=False, sort_keys=True)
                code = sha256(plan.encode()).hexdigest()[:24]
                union.setdefault(code, {**item, 'id': code})
        shared = {}
        for key, spec in specs.items():
            if key not in snapshots or not union:
                continue
            snapshot = snapshots[key]
            archive = {'schema_version': 'sketch_trial_v1', 'snapshot_id': snapshot['snapshot_id'],
                       'archive': list(union.values())}
            assessment = evaluate_archive(spec, snapshot, archive, env, facts)
            save(pair / f'{key}_SHARED_POOL_ASSESSMENT.json', assessment)
            shared[key] = selection(assessment, field)
        result = {'name': name, 'field': field, 'value': value, 'source': source, 'independent_search': rows,
                  'shared_pool_size': len(union), 'shared_pool': shared}
        results.append(result)
        save(out / 'SUMMARY.json', results)
        print(name, {k: (v['state'], v.get('verified')) for k, v in rows.items()}, flush=True)


if __name__ == '__main__':
    main()
