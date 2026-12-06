"""Check live map data and missing edit scenarios against local workbench APIs."""
import argparse
import json
from pathlib import Path
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chinatravel.personalization.cli import read, save


def api(port, route, body=None, **query):
    url = f'http://127.0.0.1:{port}{route}'
    if query:
        url += '?' + urlencode(query)
    data = json.dumps(body, ensure_ascii=False).encode('utf-8') if body is not None else None
    request = Request(url, data=data, headers={'Content-Type': 'application/json'})
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=20) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def catalog(root, *, tag=''):
    source = read(root / 'E4_SNAPSHOT_AUDIT60.json')
    out = root / ('E4_workbench' + tag)
    out.mkdir()
    results = []
    version = source['snapshot']
    for city in ('西安', '厦门'):
        for kind, map_kind in (('attraction', 'attraction'), ('restaurant', 'restaurant'), ('accommodation', 'hotel')):
            sample = next(row for row in source['records'] if row['city'] == city and row['kind'] == kind
                          and row['checks']['catalog_routable'])
            point = sample['point']
            code, resolved = api(8781, '/facts', {'action': 'place', 'city': city, 'kind': kind, 'text': point['id']})
            map_code, entries = api(8795, '/api/pois', city=city, kind=map_kind,
                                    commit=version['commit'], profile=version['profile'])
            candidates = [entry for entry in entries if entry['name'] == point['name']] if map_code == 200 else []
            coordinates = [point['location']['lat'], point['location']['lon']]
            identical = [entry for entry in candidates
                         if all(abs(a - b) <= 0.00001 for a, b in zip(entry['pos'], coordinates))]
            result = {'city': city, 'kind': kind, 'name': point['name'], 'catalog_id': point['id'],
                      'catalog_pos': coordinates, 'map_candidates': candidates, 'map_status': map_code,
                      'detail_status': code, 'detail_matches': code == 200 and resolved['status'] == 'found'
                      and resolved['records'][0]['location'] == point['location'],
                      'map_matches': bool(identical)}
            results.append(result)
            save(out / 'MAPPING.json', results)
            print(city, kind, point['name'], result['detail_matches'], result['map_matches'], flush=True)
    # This documented snapshot listing has a closed interval between two opening windows.
    code, detail = api(8781, '/facts', {'action': 'place', 'city': '厦门',
                                       'kind': 'restaurant', 'text': '香遇巴厘(新中林店)'})
    record = detail['records'][0] if code == 200 and detail.get('status') == 'found' else None
    windows = record['opening']['windows_minutes'] if record else []
    contains = lambda minute: any(start <= minute < end for start, end in windows)
    save(out / 'OPENING_GAP.json', {'status': code, 'detail': detail, 'sample_open_12': contains(720),
                                   'sample_closed_15': bool(windows) and not contains(900)})


def preview(base, operation):
    tick = monotonic()
    status, result = api(8795, '/api/itinerary-edits/preview', {**base, **operation})
    if status != 202:
        return status, result, monotonic() - tick
    while monotonic() - tick < 75:
        code, response = api(8795, '/api/itinerary-edits/state', id=result['id'])
        if code != 200 or response.get('state') not in ('planning', 'starting'):
            return code, response, monotonic() - tick
        sleep(.45)
    return 504, {'state': 'client_timeout', 'id': result['id']}, monotonic() - tick


def locks(plan):
    return [(day['day'], a['type'], a.get('position'), a.get('TrainID') or a.get('FlightID'),
             a['start_time'], a['end_time'])
            for day in plan['itinerary'] for a in day['activities']
            if a.get('_lock') or a['type'] in ('train', 'airplane')]


def edits(root, *, tag=''):
    out = root / ('E7_additional_checks' + tag)
    out.mkdir()
    demo = read(root / 'demo_deepseek/demo_appointment/row.json')
    base = {'job': demo['job'], 'candidate': demo['candidate']}

    def current():
        code, body = api(8795, '/api/personalized/job', id=base['job'])
        if code != 200:
            raise RuntimeError('Missing demo job')
        return next(v for v in body['group']['versions'] if v['id'] == base['candidate'])

    card = current()
    initial = card['plan']
    schedule = initial['itinerary']
    results = []

    def record(name, op, expected):
        code, result, elapsed = preview(base, op)
        revised = next(iter((result.get('group') or {}).get('versions', [])), None)
        record = {'operation': op, 'result': result, 'http': code, 'elapsed_s': elapsed}
        if revised:
            record.update(lock_preserved=locks(revised['plan']) == locks(initial),
                          verified=revised['archive']['validation']['passed'])
        passed = expected(code, result, revised) and (revised is None or
                                                       record['lock_preserved'] and record['verified'])
        record.update(passed=passed, original_unchanged=current()['plan'] == initial)
        save(out / f'{name}.json', record)
        results.append({'task': name, 'passed': passed and record['original_unchanged'],
                        'state': result.get('state', 'http_' + str(code)), 'note': result.get('message'),
                        'plan_returned': revised is not None})
        save(out / 'SUMMARY.json', results)
        print(name, results[-1]['state'], results[-1]['passed'], flush=True)
        return passed

    for name, day, index in (('replace_attraction', 2, 1), ('replace_meal', 2, 3), ('replace_hotel', 1, 5)):
        activity = schedule[day - 1]['activities'][index]
        status, alternatives = api(8795, '/api/itinerary-edits/places', {**base, 'activity': activity['_uid'], 'q': ''})
        save(out / f'{name}_OPTIONS.json', {'http': status, 'options': alternatives})
        if status != 200 or not alternatives:
            results.append({'task': name, 'passed': False, 'state': 'no_options'})
            continue
        for option_index, option in enumerate(alternatives[:4], 1):
            new_name = option['name']
            if record(f'{name}_{option_index}', {'action': 'replace', 'activity': activity['_uid'], 'place': new_name},
                      lambda _, result, v: result['state'] == 'complete' and
                      v['plan']['itinerary'][day-1]['activities'][index]['position'] == new_name):
                break
    record('optimize', {'action': 'optimize', 'day': 3},
           lambda _, result, v: result.get('state') in ('complete', 'no_route_improvement'))
    returning = schedule[-1]['activities'][-1]
    record('locked_return', {'action': 'time', 'activity': returning['_uid'],
                             'start': '18:00', 'end': '20:00'},
           lambda code, result, v: code == 409 or result.get('state') == 'edit_conflict')
    save(out / 'SUMMARY.json', results)


def clarify(root, *, tag=''):
    out = root / ('E7_edit_clarification' + tag)
    out.mkdir()
    demo = read(root / 'demo_deepseek/demo_appointment/row.json')
    request = {'job': demo['job'], 'candidate': demo['candidate'],
               'text': '帮我把午餐改到12点开始。', 'day': None, 'focus': None}
    code, result = api(8795, '/api/itinerary-edits/assist', request)
    no_edit = not result.get('operations') and not result.get('proposal')
    save(out / 'RESULT.json', {'request': request, 'http': code, 'result': result,
                               'requested_clarification': code == 200 and result.get('state') == 'clarify' and no_edit})
    print('ambiguous_lunch_day', code, result.get('state'), no_edit, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('catalog', 'edits', 'clarify'))
    parser.add_argument('root', type=Path)
    parser.add_argument('--tag', choices=('_r2',), default='')
    args = parser.parse_args()
    {'catalog': catalog, 'edits': edits, 'clarify': clarify}[args.mode](args.root, tag=args.tag)
