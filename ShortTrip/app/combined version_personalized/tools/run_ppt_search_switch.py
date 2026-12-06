"""Compare initial search with and without further candidate expansion on saved sketches."""
import argparse
from pathlib import Path
from statistics import median
from subprocess import run
import sys
from time import perf_counter, process_time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chinatravel.personalization.cli import DATA, environment, read, save
from chinatravel.personalization.integrated_planning import run_trip_plan
from chinatravel.personalization.world_facts import WorldFacts


def run_trial(source, target, env, facts, enabled):
    spec = read(source / 'request.json')
    snapshot = read(source / 'WORLD_FACTS.json')
    sketches = read(source / 'TRIP_SKETCHES.json')
    started, cpu_start = perf_counter(), process_time()
    status = run_trip_plan(spec, target, env, facts, saved_snapshot=snapshot, saved_layouts=sketches,
                           seconds=60, candidates=12, search_deadline=started + 60,
                           extend_search=enabled)
    cpu = process_time() - cpu_start
    assessment = read(target / 'PLAN_ASSESSMENT.json') if (target / 'PLAN_ASSESSMENT.json').is_file() else {}
    archive = read(target / 'CANDIDATE_ARCHIVE.json') if (target / 'CANDIDATE_ARCHIVE.json').is_file() else {}
    selection = assessment.get('selection', {})
    chosen = next((item for item in assessment.get('candidates', [])
                   if item['id'] == selection.get('recommended_id')), {})
    return {
        'enabled': enabled, 'snapshot_id': snapshot['snapshot_id'],
        'status': status, 'cpu_seconds': round(cpu, 4),
        'route_calls': archive.get('route_calls'), 'search_seconds': archive.get('search_seconds'),
        'extension': archive.get('extended_search'), 'verified': assessment.get('verified_count', 0),
        'alternative_count': len(selection.get('alternatives', [])),
        'candidate': chosen.get('id'), 'quality': chosen.get('quality_vector', {}),
        'goals': chosen.get('goals', []),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--isolated', action='store_true', help='Start a new process for each trial')
    parser.add_argument('--trial', nargs=2, metavar=('CASE', 'ARM'))
    args = parser.parse_args()
    out = args.root / ('E5_search_expansion_isolated' if args.isolated else 'E5_search_expansion')
    if args.trial:
        case, arm = args.trial
        source = args.root / 'E5_granularity' / case / 'program'
        target = out / case / arm
        record = run_trial(source, target, environment(DATA), WorldFacts.configured(DATA), arm == 'extended')
        save(target / 'RESULT.json', record)
        return
    out.mkdir()
    if not args.isolated:
        env = environment(DATA)
        facts = WorldFacts.configured(DATA)
    sources = sorted((args.root / 'E5_granularity').glob('*/program'))
    assert len(sources) == 6
    save(out / 'PROTOCOL.json', {'cases': [path.parent.name for path in sources], 'seconds': 60,
                               'candidate_cap': 12, 'repeat': 1, 'model_calls': 0,
                               'new_process_per_trial': args.isolated,
                               'change': 'extended_search only; both arms keep regional fallback and meal refinement'})
    rows = []
    for i, source in enumerate(sources):
        case = source.parent.name
        order = ('base', 'extended') if i % 2 == 0 else ('extended', 'base')
        record = {'case': case, 'order': order}
        for arm in order:
            target = out / case / arm
            if args.isolated:
                run([sys.executable, '-B', str(Path(__file__)), str(args.root), '--isolated', '--trial', case, arm],
                    check=True, timeout=150)
                record[arm] = read(target / 'RESULT.json')
            else:
                record[arm] = run_trial(source, target, env, facts, arm == 'extended')
        rows.append(record)
        save(out / 'SUMMARY.json', rows)
        print(case, [(arm, record[arm]['verified'], record[arm]['candidate']) for arm in order], flush=True)
    metrics = {}
    for arm in ('base', 'extended'):
        passed = [row[arm] for row in rows if row[arm]['verified']]
        first = [row['status']['first_visible_seconds'] for row in passed if 'first_visible_seconds' in row['status']]
        metrics[arm] = {
            'complete': len(passed), 'verified_total': sum(row['verified'] for row in passed),
            'route_calls_total': sum(row[arm]['route_calls'] or 0 for row in rows),
            'alternatives_total': sum(row['alternative_count'] for row in passed),
            'first_p50_s': median(first) if first else None,
            'final_p50_s': median([row[arm]['status']['elapsed_seconds'] for row in rows]),
            'cpu_p50_s': median([row[arm]['cpu_seconds'] for row in rows]),
        }
    save(out / 'METRICS.json', metrics)


if __name__ == '__main__':
    main()
