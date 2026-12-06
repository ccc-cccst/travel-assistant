"""Read-only adapter for running the normal ShortTrip planner on the upstream sandbox."""
from functools import partial
from importlib.util import module_from_spec, spec_from_file_location
import os
import sys
from time import perf_counter

from run_ppt_external import DB, QWEN_PORT, ROOT, SOURCE, UPSTREAM, UPSTREAM_REVISION, load, save


def load_upstream_tool(name):
    location = UPSTREAM / 'chinatravel/environment/tools' / name / 'apis.py'
    spec = spec_from_file_location('p073_official_' + name, location)
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def raw_environment(folder, query):
    sys.path.insert(0, str(ROOT))
    os.environ['CHINATRAVEL_DATABASE_ROOT'] = str(DB)
    # The evidence directory contains only the explicit empty overlay for this trial.
    path = folder / 'static_profile'
    (path / 'data_integration').mkdir(parents=True)
    save(path / 'data_integration/dynamic_snapshot_v2.json', {
        'schema': 'chinatravel-dynamic-snapshot-v4.2', 'evidence_files': [], 'changed_direct_files': [],
        'attraction_prices': [], 'entity_overlays': [], 'provider_calls_used': 0, 'provider_budget': 0,
        'provider_stages': [], 'direct_trains': [],
    })
    save(path / 'install.json', {'source': {'commit': UPSTREAM_REVISION, 'profile': 'upstream_raw_zh',
                                            'archive': SOURCE.name}})
    os.environ['CT_SANDBOX_PROFILE_ROOT'] = str(path)
    from chinatravel.environment.tools.transportation import apis as transport_api
    from chinatravel.environment.world_env import WorldEnv
    from chinatravel.environment.sandbox.sandbox_adapter import Sandbox
    from chinatravel.personalization.world_facts import WorldFacts

    raw_route_module = load_upstream_tool('transportation')
    raw_route_module.Poi = load_upstream_tool('poi').Poi
    transport_api.Transportation = raw_route_module.Transportation
    transport = transport_api.Transportation(base_path=str(DB / 'transportation'), lang='zh')

    class StaticSandbox(Sandbox):
        def __init__(self):
            super().__init__('G3')
            self.cities.pop('西安')
            self.root = UPSTREAM
            self.tickets = WorldEnv(lang='zh', cities=[query['start_city'], query['target_city']],
                                    preload_transport=False).intercitytransport

        def intercity_search(self, from_city, to_city, mode='any', travel_date=None, seat_code=None):
            records = []
            for choice in ('train', 'airplane') if mode == 'any' else (mode,):
                frame = self.tickets.select(from_city, to_city, choice)
                for i, row in enumerate(frame.to_dict('records')):
                    name = row['TrainID' if choice == 'train' else 'FlightID']
                    records.append({'mode': choice, 'record': {
                        'record_id': f'{choice}:{i}:{name}', 'name': name,
                        'payload': {'data': row, 'static_budget_eligible': True,
                                    'freshness_status': 'static_benchmark_snapshot'}}})
            return {'records': records, 'errors': []}

        def goto(self, city, start, end, mode, departure):
            result = transport.goto(city, start, end, departure, mode)
            legs = result if isinstance(result, list) else []
            return {'city': city, 'start': start, 'end': end, 'mode': mode, 'departure': departure,
                    'available': bool(legs), 'legs': legs, 'error': None if legs else str(result),
                    'source': 'ChinaTravel upstream raw routing', 'real_world_route_proof': False}

    env = WorldEnv(lang='zh', cities=[query['start_city'], query['target_city']], preload_transport=False)
    env.transportation = transport
    facts = WorldFacts(StaticSandbox(), path)
    return env, facts


def run_shorttrip(provider, query, folder, until, started):
    env, facts = raw_environment(folder, query)
    from chinatravel.personalization.integrated_planning import run_trip_plan
    from chinatravel.personalization import local_model
    from chinatravel.personalization.tripspec import interpret, extract_api, request_deepseek_json

    usage = []
    response_log = folder / 'SHORTTRIP_USAGE.json'
    raw_replies = folder / 'SHORTTRIP_REPLIES.jsonl'

    def instrument(send):
        from dataclasses import asdict

        def call(prompt, payload, *, max_tokens, timeout=60):
            from run_ppt_external import Deadline

            remaining = until - perf_counter()
            if remaining <= 0:
                raise Deadline()
            tick = perf_counter()
            reply = send(prompt, payload, max_tokens=max_tokens, timeout=min(timeout, remaining))
            sample = {'seconds': perf_counter() - tick, 'input_tokens': reply.usage.get('prompt_tokens'),
                      'output_tokens': reply.usage.get('completion_tokens'), 'error': reply.error,
                      'model': reply.model}
            usage.extend([{'input_tokens': None, 'output_tokens': None, 'error': 'unreported_retry'}]
                         * max(reply.attempts - 1, 0))
            if reply.attempts > 0:
                usage.append(sample)
            save(response_log, usage)
            with raw_replies.open('a', encoding='utf-8') as fp:
                import json
                fp.write(json.dumps(asdict(reply), ensure_ascii=False, default=str) + '\n')
            return reply

        return call

    local = provider == 'qwen'
    local_model.LOCAL_PORT = QWEN_PORT
    extract = instrument(local_model.request_local_json if local else partial(request_deepseek_json, capture_invalid=True))
    sketch = instrument(local_model.request_local_sketch if local else partial(request_deepseek_json, capture_invalid=True))
    form = {k: query[k] for k in ('start_city', 'target_city', 'days', 'people_number', 'start_date')}
    spec = interpret({'raw_text': query['nature_language'], 'form': form}, env.support_cities,
                     provider=partial(extract_api, provider=extract), reference_date=query['start_date'])
    spec['model_provider'] = provider
    save(folder / 'SPEC.json', spec)
    run = folder / 'planner'
    run.mkdir()
    tick = perf_counter()
    status = run_trip_plan(spec, run, env, facts, model=True, sketch_provider=sketch,
                           seconds=max(1, until - tick - 1), candidates=15, search_deadline=until - 1)
    save(folder / 'PLANNER_STATUS.json', status)
    first = run / 'WORKBENCH_FIRST.json'
    if first.exists():
        save(folder / 'FIRST_RAW.json', load(first)['candidate']['itinerary'])
        save(folder / 'FIRST_SECONDS.json', {'seconds': tick - started + load(run / 'FIRST_VIEW.json')['elapsed_seconds']})
    if status.get('state') != 'complete':
        return None, status['state']
    selected = load(run / 'PLAN_VIEW.json')['recommended_id']
    archive = load(run / 'CANDIDATE_ARCHIVE.json')['archive']
    return next(entry['itinerary'] for entry in archive if entry['id'] == selected), 'returned'
