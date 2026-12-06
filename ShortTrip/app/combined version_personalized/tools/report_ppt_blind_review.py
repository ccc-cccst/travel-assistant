"""Compare one completed blind review with the archived recommendation and frozen rule score."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from chinatravel.personalization.planning_compat import constructor_input
from experiments.evaluation.features import score_plan


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('answers', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    keys = read(args.answers.with_name('HOST_KEY.json'))
    answers = read(args.answers)
    responses = {row['pair']: row['choice'] for row in answers}
    assert len(responses) == len(answers) == len(keys)
    assert set(responses) == {key['id'] for key in keys}
    config = read(ROOT / 'experiments/evaluation/config.v0.json')
    archive = ROOT / 'result/experiments/P063_edit_coverage/frozen_live'
    counters = {scope: Counter() for scope in ('all', 'calibration', 'holdout')}
    score_sides = ('A', 'B')

    for pair in keys:
        folder = archive / pair['case']
        group = read(folder / 'RESULT.json')['group']
        request, _ = constructor_input(read(folder / 'SPEC.json'))
        versions = {version['id']: version for version in group['versions']}
        recommended = next(side for side in score_sides if pair[side] == group['recommendedId'])
        qa, qb = (score_plan(versions[pair[side]]['plan'], request, config=config['quality'])['quality_score']
                  for side in score_sides)
        scored = None
        if qa is not None and qb is not None:
            margin = config['tie_margin']
            scored = 'A' if qa - qb > margin else 'B' if qb - qa > margin else '差不多'
        choice = responses[pair['id']]
        for scope in ('all', pair['split']):
            count = counters[scope]
            count['pairs'] += 1
            explicit = choice in score_sides
            count['human_explicit'] += explicit
            count['human_ties'] += choice == '差不多'
            count['recommended_matches_when_explicit'] += explicit and choice == recommended
            count['score_available'] += scored is not None
            count['score_comparable_when_explicit'] += explicit and scored is not None
            count['score_matches_when_explicit'] += explicit and choice == scored
            count['score_ties_when_explicit'] += explicit and scored == '差不多'
            count['score_matches_when_human_tied'] += choice == scored == '差不多'
    result = {
        'participants': 1, 'choices': Counter(responses.values()), 'scopes': counters,
        'rule_profile': config['profile'], 'rule_tie_margin': config['tie_margin'],
        'rule_score_scope': 'quality_score only, frozen configuration, no preference or semantic scoring',
    }
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
