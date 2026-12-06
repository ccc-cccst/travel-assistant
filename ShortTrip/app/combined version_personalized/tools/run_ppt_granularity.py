"""Compare one-call and per-place core suggestions against the same ShortTrip completer."""
import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chinatravel.personalization.cli import DATA, environment, read, save
from chinatravel.personalization.integrated_planning import run_trip_plan
from chinatravel.personalization.trip_sketch import propose_trip_sketches
from chinatravel.personalization.tripspec import ModelReply, normalize_saved_spec, request_deepseek_json
from chinatravel.personalization.world_facts import WorldFacts

ARMS = ('program', 'batch_core', 'step_core')
SECONDS = 90
CANDIDATES = 12


def provider_for(mode, layout, snapshot, records, output, deadline):
    calls = []
    selected = {}
    locked = {(lock['day'], lock['id']) for lock in records['fixed_appointments']}
    reserved = {ref for _, ref in locked}
    slots = [(day['day'], index, ref) for day in layout for index, ref in enumerate(day['core_ids'])
             if (day['day'], ref) not in locked]
    options = {f'P{i}': place['id'] for i, place in enumerate(snapshot['attraction'], 1)
               if place['id'] not in reserved}
    candidate_rows = {short: [next(p['name'] for p in snapshot['attraction'] if p['id'] == ref),
                              next(p['tags']['values'] for p in snapshot['attraction'] if p['id'] == ref)]
                      for short, ref in options.items()}

    def send(prompt, payload, cap):
        limit = deadline - perf_counter()
        reply = (request_deepseek_json(prompt, payload, max_tokens=cap, timeout=min(12, limit),
                                       capture_invalid=True) if limit > 0 else ModelReply(error='outer_timeout'))
        calls.append(asdict(reply))
        save(output / 'GRANULARITY_CALLS.json', calls)
        return reply

    def provide(_prompt, payload, **_options):
        if not slots or not options:
            return ModelReply(error='no_unlocked_core_slots')
        locked_names = [[day, ref] for day, ref in sorted(locked)]
        common = {'destination': payload['destination'], 'preferences': payload['requirements'],
                  'places': candidate_rows, 'fixed_appointments': locked_names,
                  'slot_days': [day for day, _, _ in slots]}
        prefix = '使用 places 中的景点短编号，为每个空位选一个景点，参考偏好，避免重复。'
        error = None
        if mode == 'batch_core':
            reply = send(prefix + '一次返回所有空位。输出 JSON {"picks":["P1","P3"]}。', common, 512)
            picks = (reply.draft or {}).get('picks')
            if not reply.error and isinstance(picks, list) and len(picks) == len(slots):
                selected.update(enumerate(picks))
            else:
                error = reply.error or 'incorrect_pick_count'
        else:
            for i in range(len(slots)):
                reply = send(prefix + '只选当前空位，保留之前选择。输出 JSON {"pick":"P1"}。',
                             {**common, 'current_slot': i, 'previous_picks': list(selected.values())}, 128)
                pick = (reply.draft or {}).get('pick')
                if reply.error or not isinstance(pick, str) or pick not in options or pick in selected.values():
                    error = reply.error or 'invalid_step_pick'
                    break
                selected[i] = pick
        picks = list(selected.values())
        if not error and (any(not isinstance(pick, str) or pick not in options for pick in picks)
                          or len(set(picks)) != len(picks)):
            error = 'invalid_or_repeated_picks'
        result = deepcopy(layout)
        if not error:
            by_day = {d['day']: d for d in result}
            for i, (day, position, _) in enumerate(slots):
                by_day[day]['core_ids'][position] = options[selected[i]]
            for entry in result:
                entry['alternative_ids'] = [ref for ref in entry['alternative_ids'] if ref not in entry['core_ids']]
        usage = Counter()
        for call in calls:
            usage.update(call.get('usage', {}))
        return ModelReply(draft=None if error else {'layouts': [result]}, usage=dict(usage),
                          attempts=sum(call['attempts'] for call in calls), model='deepseek-flash',
                          elapsed_seconds=sum(call['elapsed_seconds'] for call in calls), error=error)
    return provide


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    out = args.root / 'E5_granularity'
    out.mkdir()
    env = environment(DATA)
    facts = WorldFacts.configured(DATA)
    sources = args.root / 'e1_shorttrip_pilot_deepseek'
    cases = [(case, sources / case) for case in ('easy_299', 'easy_195', 'medium_57', 'medium_128', 'human_13')]
    cases.append(('human_25', ROOT / 'result/experiments/P063_edit_coverage/frozen_live/human_25'))
    results = []
    for index, (case, source) in enumerate(cases):
        spec = normalize_saved_spec(read(source / 'SPEC.json'))
        assert spec['ready'], case
        snapshot = facts.trip_snapshot(spec)
        sketches = propose_trip_sketches(snapshot)
        template = sketches['sketches'][0]['days']
        for arm in ARMS[index % len(ARMS):] + ARMS[:index % len(ARMS)]:
            folder = out / case / arm
            tick = perf_counter()
            deadline = tick + SECONDS
            provider = None if arm == 'program' else provider_for(
                arm, template, snapshot['candidates'], sketches, folder, deadline)
            outcome = run_trip_plan(spec, folder, env, facts, model=bool(provider), saved_snapshot=snapshot,
                                    sketch_provider=provider, seconds=SECONDS, candidates=CANDIDATES,
                                    search_deadline=deadline)
            view_file = folder / 'PLAN_VIEW.json'
            view = read(view_file) if view_file.is_file() else {}
            choice = next((c for c in view.get('candidates', []) if c['id'] == view.get('recommended_id')), {})
            row = {'case': case, 'arm': arm, 'outcome': outcome, 'verified_candidates': view.get('verified_count', 0),
                   'recommended': {key: choice.get(key) for key in ('id', 'source', 'metrics', 'goals')}}
            results.append(row)
            save(out / 'SUMMARY.json', results)
            print(case, arm, outcome['state'], outcome.get('model', {}).get('requests', 0), flush=True)


if __name__ == '__main__':
    main()
