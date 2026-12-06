"""Score an itinerary with the current experiment policy or the repository gate."""
import argparse
import json
from pathlib import Path

from experiments.evaluation.common import read_json, write_json
from experiments.evaluation.features import score_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--query', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--resources', type=Path)
    parser.add_argument('--requirements', type=Path)
    parser.add_argument('--gate', action='store_true', help='Use independent feasibility validation')
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    plan, query = read_json(args.plan), read_json(args.query)
    resources = read_json(args.resources) if args.resources else {}
    requirements = read_json(args.requirements) if args.requirements else None
    if args.gate:
        from experiments.evaluation.common import digest
        from experiments.evaluation.run import Evaluator, resolved_config
        evaluator = Evaluator(resolved_config({'profile': 'tripscore_rules_v1'}),
                              cache_dir=args.out.parent / 'judge_cache')
        result = evaluator.score(plan, {'query': query, 'resources': resources,
                                       'resource_sha256': digest(resources),
                                       'requirements': requirements})
    else:
        result = {'validation': {'status': 'not_checked', 'checks': []},
                  'scores': score_plan(plan, query, profile='tripscore_rules_v1',
                                       resources=resources, requirements=requirements)}
        # User's final experiment convention overrides the total only.
        scores = result['scores']
        has_activities = any(day.get('activities') for day in plan.get('itinerary', []))
        if has_activities and scores['metrics']['attraction_minutes'] == 0:
            result['zero_sightseeing_override'] = {
                'previous_quality_score': scores['quality_score'],
                'reason': 'Zero sightseeing minutes receives zero total quality score',
            }
            scores.update(quality_score=0.0, quality_status='known')
            preference = scores['preference_score']
            status = scores['preference_status']
            composite = 0.0 if status == 'not_applicable' else preference / 2 if status == 'known' else None
            scores.update(composite_score=composite,
                          composite_status='known' if composite is not None else 'unknown')
    result['policy'] = 'repository_gated' if args.gate else 'experiment_direct_zero_sightseeing_v1'
    write_json(args.out, result)
    print(json.dumps({'output': str(args.out),
                      'quality_score': result['scores'].get('quality_score')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
