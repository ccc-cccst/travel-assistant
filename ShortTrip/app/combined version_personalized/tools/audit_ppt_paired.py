"""Read frozen measurements; never generate or alter planning outputs."""
import json
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1].parents[1]
E1 = ROOT / 'experiment/ShortTrip_P073/Campaign'
P075 = ROOT / 'experiment/ShortTrip_P075'
E5 = P075 / 'E5'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    rr = read(E5 / 'ROWS.json')
    by = {(r['uid'], r['method']): r for r in rr}
    paired = []
    for uid in dict.fromkeys(r['uid'] for r in rr):
        a, b = [by[(uid, m)] for m in ('step_core', 'batch_core')]
        same = read(E5 / 'deepseek' / uid / 'step_core/PLAN_RAW.json') == read(E5 / 'deepseek' / uid / 'batch_core/PLAN_RAW.json')
        paired.append({'uid': uid, 'same_final_plan': same,
                       'step_seconds': a['elapsed_s'], 'batch_seconds': b['elapsed_s'],
                       'seconds_saved': a['elapsed_s'] - b['elapsed_s'],
                       'percent_saved': 100 * (1 - b['elapsed_s'] / a['elapsed_s']),
                       'step_input_tokens': a['input_tokens_observed'], 'batch_input_tokens': b['input_tokens_observed'],
                       'step_official': a['grades']['PLAN_RAW.json']['pass'],
                       'batch_official': b['grades']['PLAN_RAW.json']['pass']})
    rows = read(E1 / 'ROWS.json')
    cloud = {(r['uid'], r['method']): r for r in rows if r['provider'] == 'deepseek'}
    ids = list(dict.fromkeys(r['uid'] for r in rows if r['provider'] == 'deepseek'))
    good = lambda r: r.get('first_eligible_s') is not None and r['first_eligible_s'] <= 300
    shared, gained, lost, neither = [], [], [], []
    for uid in ids:
        a, b = [cloud[(uid, m)] for m in ('nesy', 'shorttrip')]
        if good(a) and good(b):
            shared.append({'uid': uid, 'nesy_first_seconds': a['first_eligible_s'], 'shorttrip_first_seconds': b['first_eligible_s'],
                           'nesy_input_tokens': a['input_tokens_observed'], 'shorttrip_input_tokens': b['input_tokens_observed'],
                           'complete_usage_both': not (a['usage_incomplete'] or b['usage_incomplete'])})
        elif good(b): gained.append(uid)
        elif good(a): lost.append(uid)
        else: neither.append(uid)
    result = {'E5': {'n': len(paired), 'identical_final_plans': sum(p['same_final_plan'] for p in paired),
                      'batch_faster': sum(p['seconds_saved'] > 0 for p in paired),
                      'paired_percent_saved_median': median(p['percent_saved'] for p in paired),
                      'paired_seconds_saved_median': median(p['seconds_saved'] for p in paired), 'pairs': paired},
              'E1': {'joint_valid_n': len(shared), 'shorttrip_only': gained, 'nesy_only': lost, 'neither': neither,
                      'joint_first_seconds_median': {m: median(p[m + '_first_seconds'] for p in shared) for m in ('nesy', 'shorttrip')},
                      'joint_input_tokens_median': {m: median(p[m + '_input_tokens'] for p in shared if p['complete_usage_both']) for m in ('nesy', 'shorttrip')},
                      'pairs': shared}}
    for suite in ('E1', 'E5'):
        scores = read(P075 / ('E6_' + suite) / 'SCORES.json')
        errors = list((P075 / ('E6_' + suite)).rglob('*ERROR*'))
        result.setdefault('scoring_audit', {})[suite] = {'rows': len(scores), 'scorable': sum(r['Q'] is not None for r in scores),
            'plan_present': sum(r['plan_present'] for r in scores), 'error_files': [str(p) for p in errors]}
    (P075 / 'PAIRED_REVIEW.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != 'pairs'} for k, v in result.items()}, ensure_ascii=False))


if __name__ == '__main__':
    main()
