"""Check archived cloud outputs against the ChinaTravel public schema, without regenerating plans."""
import argparse
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def submitted_plan(folder, method):
    if method in ('direct', 'repair'):
        attempt = 'repair' if method == 'repair' and (folder / 'repair').is_dir() else 'draft'
        path = folder / attempt / 'CANDIDATE_ARCHIVE.json'
        archive = read(path)['archive'] if path.exists() else []
        return archive[0]['itinerary'] if archive else {}
    if method == 'chinatravel':
        path = folder / 'PLAN.json'
        return read(path) if path.is_file() else {}
    path = folder / 'RESULT.json'
    group = (read(path).get('group') or {}) if path.exists() else {}
    return next((v['plan'] for v in group.get('versions', []) if v['id'] == group.get('recommendedId')), {})


def normalize_rooms(plan):
    plan = deepcopy(plan)
    for day in plan.get('itinerary', []):
        for stop in day['activities']:
            value = stop.get('room_type')
            if stop.get('type') == 'accommodation' and isinstance(value, str) and value.isdecimal():
                stop['room_type'] = int(value)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('archive', 'upstream', 'output'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    evaluation = args.upstream / 'chinatravel/evaluation'
    schema_path = evaluation / 'output_schema.json'
    source = spec_from_file_location('upstream_schema', evaluation / 'schema_constraint.py')
    module = module_from_spec(source)
    source.loader.exec_module(module)
    schema = read(schema_path)
    ids = [c['case'] for c in read(args.archive / 'CASES.json')['cases']]
    report = {'scope': 'Cloud P071 archived outputs; upstream structure only; raw and lossless digit-only room-type conversion for all arms',
              'schema_sha256': hashlib.sha256(schema_path.read_bytes()).hexdigest(), 'groups': {}}
    for method in ('direct', 'repair', 'chinatravel', 'shorttrip'):
        base = args.archive / 'E1_v2_campaign' / (method + '_deepseek')
        plans = {i: submitted_plan(base / i, method) for i in ids}
        _, _, passed = module.evaluate_schema_constraints(ids, plans, schema)
        normalized = {i: normalize_rooms(plan) for i, plan in plans.items()}
        _, _, normalized_passed = module.evaluate_schema_constraints(ids, normalized, schema)
        with_itinerary = [i for i in ids if plans[i].get('itinerary')]
        report['groups'][method] = {'n': len(ids), 'with_itinerary': len(with_itinerary),
                                    'pass': len(passed), 'pass_ids': passed,
                                    'with_itinerary_ids': with_itinerary,
                                    'normalized_pass': len(normalized_passed), 'normalized_pass_ids': normalized_passed}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


if __name__ == '__main__':
    main()
