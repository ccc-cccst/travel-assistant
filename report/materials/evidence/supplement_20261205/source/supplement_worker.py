"""One isolated supplementary experiment task; credentials never enter artifacts."""
import argparse
import ast
from contextlib import redirect_stdout, redirect_stderr
from dataclasses import asdict
from datetime import date
from hashlib import sha256
import inspect
import io
import json
import os
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tools')]
parser = argparse.ArgumentParser()
parser.add_argument('mode', choices=['prepare', 'ours', 'direct_model', 'chinatravel', 'no_model', 'no_extension', 'no_meal', 'no_visit', 'evaluate'])
parser.add_argument('case')
parser.add_argument('--out', type=Path, required=True)
parser.add_argument('--arms', nargs='+', default=['ours','direct_model','chinatravel'])
args = parser.parse_args()
ARMS = args.arms
SHORTTRIP_ARMS = {'ours','no_model','no_extension','no_meal','no_visit'}
BASE = args.out.resolve()
CASE = BASE/args.case
CASE.mkdir(parents=True, exist_ok=True)

# OS-owned locks prevent two resumable batch schedulers from repeating a task.
# Locks are released automatically even if the watchdog terminates the process.
import atexit
import msvcrt
import time
lock_folder = CASE/args.mode
lock_folder.mkdir(parents=True, exist_ok=True)
task_lock = (lock_folder/'TASK.lock').open('a+b')
task_lock.write(b'0')
task_lock.flush()
while True:
    task_lock.seek(0)
    try:
        msvcrt.locking(task_lock.fileno(), msvcrt.LK_NBLCK, 1)
        break
    except OSError:
        time.sleep(.1)
atexit.register(task_lock.close)
previous_outcome = lock_folder/'OUTCOME.json'
if previous_outcome.exists():
    previous = json.loads(previous_outcome.read_text(encoding='utf-8-sig'))
    if previous.get('state') != 'running':
        print(json.dumps({'case':args.case,'mode':args.mode,'state':'already_completed'}),flush=True)
        raise SystemExit(0)

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix+'.tmp')
    def encode(value):
        return value.tolist() if hasattr(value,'tolist') else str(value)
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=encode), encoding='utf-8')
    temporary.replace(path)

def credentials():
    config = ROOT.parent/'ChinaTravel-main/.env.local'
    settings = {}
    for line in config.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            settings[key.strip()] = value.strip().strip('"\'')
    key = settings.get('DEEPSEEK_API_KEY') or settings.get('CHINATRAVEL_OPENAI_API_KEY')
    if not key:
        raise RuntimeError('No configured credentials')
    os.environ.update(DEEPSEEK_API_KEY=key, CHINATRAVEL_OPENAI_API_KEY=key,
                      CHINATRAVEL_OPENAI_BASE_URL='https://api.deepseek.com',
                      CHINATRAVEL_OPENAI_MODEL='deepseek-flash', CHINATRAVEL_OPENAI_WIRE_API='chat',
                      CHINATRAVEL_OPENAI_RAISE_ERRORS='1', PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    os.environ.pop('CT_PRESERVE_HOST_IMPORTS', None)

def public_query():
    full = read(BASE/'inputs'/f'{args.case}.json')
    q = {key: full[key] for key in ('uid', 'start_city', 'target_city', 'days',
                                   'people_number', 'nature_language')}
    for key in ('days', 'people_number'):
        q[key] = int(q[key])
    for key in ('limit_rooms', 'limits_room_type'):
        q[key] = str(full.get(key, 'false')).lower() == 'true'
    return q

credentials()
# Log SDK calls centrally, including original agent calls. Never record headers.
import openai.resources.chat.completions as completion_module
original_create = completion_module.Completions.create
CALLS = []
TASK_START = None
CALL_PATH = CASE/args.mode/'MODEL_CALLS.json'

def tracked_create(self, *values, **kwargs):
    started = perf_counter()
    if len(CALLS) >= 24:
        raise RuntimeError('Shared model-call budget of 24 exceeded')
    if TASK_START is not None:
        remaining = 90-(started-TASK_START)
        if remaining <= 0:
            raise TimeoutError('Shared wall limit expired')
        kwargs['timeout'] = min(float(kwargs.get('timeout', 60)), max(1, remaining))
    call = {'index': len(CALLS)+1, 'model': kwargs.get('model'), 'state': 'started'}
    CALLS.append(call)
    save(CALL_PATH, CALLS)
    trace = CALL_PATH.parent/'MODEL_TRACE.jsonl'
    with trace.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'index':call['index'],'event':'request','messages':kwargs.get('messages')},
                                ensure_ascii=False, default=str)+'\n')
    try:
        response = original_create(self, *values, **kwargs)
        usage = getattr(response, 'usage', None)
        call.update(state='complete', usage=usage.model_dump() if usage is not None else {})
        with trace.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps({'index':call['index'],'event':'response',
                         'content':response.choices[0].message.content},ensure_ascii=False)+'\n')
        return response
    except Exception as error:
        call.update(state='error', error_type=type(error).__name__)
        raise
    finally:
        call['seconds'] = perf_counter()-started
        save(CALL_PATH, CALLS)

completion_module.Completions.create = tracked_create

from chinatravel.personalization.cli import DATA, environment
env = environment(DATA)
from chinatravel.personalization.world_facts import WorldFacts
facts = WorldFacts.configured(DATA)
q = public_query()

def make_spec(raw):
    from chinatravel.personalization.tripspec import interpret
    spec = interpret({'raw_text': raw, 'form': {k:q[k] for k in
                     ('start_city','target_city','days','people_number')}},
                     env.support_cities, reference_date=date(2026,12,5))
    spec.update(request_id=sha256(q['uid'].encode()).hexdigest()[:32], request_revision=1)
    return spec

def evaluate():
    from chinatravel.personalization.plan_assessment import evaluate_archive
    spec, snapshot = read(CASE/'spec.json'), read(CASE/'snapshot.json')
    full = read(BASE/'inputs'/f'{args.case}.json')
    raw = full.get('hard_logic_py', '[]')
    refs = ast.literal_eval(raw) if isinstance(raw, str) else raw
    result = {}
    for arm in ARMS:
        audit_started = perf_counter()
        folder = CASE/arm
        outcome = read(folder/'OUTCOME.json')
        path = folder/'PLAN.json'
        entry = {'outcome':outcome, 'has_plan':path.is_file(), 'common_pass':False,
                 'official_hard_pass':False, 'official_common_pass':False,
                 'official_schema_pass':False, 'official_final_pass':False, 'qualified':False}
        entry['within_budget'] = (outcome['state'] not in ('timeout','running','worker_error')
                                  and outcome.get('generation_seconds',float('inf')) <= 90)
        entry['delivered_plan'] = entry['has_plan'] and entry['within_budget']
        if path.is_file():
            plan = read(path)
            from jsonschema import Draft7Validator
            schema = read(ROOT/'chinatravel/evaluation/output_schema.json')
            raw_errors = list(Draft7Validator(schema).iter_errors(plan))
            entry['raw_schema_errors'] = [{'path':list(e.path),'message':e.message} for e in raw_errors]
            changes = []
            for error in raw_errors:
                if (error.validator == 'type' and error.validator_value == 'integer'
                        and isinstance(error.instance,str) and error.instance.isdecimal()):
                    keys = list(error.path)
                    parent = plan
                    for key in keys[:-1]:
                        parent = parent[key]
                    parent[keys[-1]] = int(error.instance)
                    changes.append({'path':keys,'before':error.instance,'after':int(error.instance)})
            entry['representation_changes'] = changes
            save(folder/'PLAN_CANONICAL.json',plan)
            entry['official_schema_pass'] = not list(Draft7Validator(schema).iter_errors(plan))
            try:
                from chinatravel.soft_constraints.scoring import score_plan
                diagnostic = score_plan(plan)
                save(folder/'SOFT_DIAGNOSTICS.json', diagnostic)
                entry['soft_penalty'] = diagnostic['total_penalty']
                entry['soft_penalty_coverage'] = diagnostic['coverage']
            except Exception as error:
                entry['soft_score_error'] = type(error).__name__
            try:
                archive = {'schema_version':'sketch_trial_v1', 'snapshot_id':snapshot['snapshot_id'],
                           'archive':[{'id':arm, 'source':arm, 'itinerary':plan}]}
                assessment = evaluate_archive(spec, snapshot, archive, env, facts)
                save(folder/'COMMON_ASSESSMENT.json', assessment)
                cand = assessment['candidates'][0]
                entry.update(common_pass=bool(assessment['verified_count']),
                             violations=cand['validation_report']['issues'],
                             metrics=cand.get('quality_vector'), goals=cand.get('goals'))
            except Exception as error:
                entry['evaluation_error'] = type(error).__name__+': '+str(error)[:250]
            try:
                from chinatravel.symbol_verification.hard_constraint import evaluate_constraints_py
                passed = evaluate_constraints_py(refs, plan)
                entry.update(official_checks=passed, official_hard_pass=bool(refs) and len(passed)==len(refs) and all(passed))
                entry['failed_reference_checks'] = [{'index':i,'dsl':ref} for i,(ref,ok) in
                                                     enumerate(zip(refs,passed)) if not ok]
            except Exception as error:
                entry['official_evaluation_error'] = type(error).__name__
            if entry['official_schema_pass']:
                captured = io.StringIO()
                try:
                    from chinatravel.symbol_verification.commonsense_constraint import func_commonsense_constraints
                    with redirect_stdout(captured), redirect_stderr(captured):
                        entry['official_common_pass'] = bool(func_commonsense_constraints(q, plan, lang='zh'))
                    entry['official_common_diagnostics'] = captured.getvalue()[-5000:]
                except Exception as error:
                    entry['official_common_error'] = type(error).__name__+': '+str(error)[:250]
            entry['official_final_pass_raw'] = (entry['official_schema_pass'] and
                                           entry['official_common_pass'] and entry['official_hard_pass'])
            entry['official_final_pass'] = entry['official_final_pass_raw'] and entry['within_budget']
            entry['qualified'] = entry['common_pass'] and entry['official_hard_pass'] and entry['within_budget']
        entry['evaluation_seconds'] = perf_counter()-audit_started
        calls = read(folder/'MODEL_CALLS.json') if (folder/'MODEL_CALLS.json').is_file() else []
        if arm in SHORTTRIP_ARMS:
            prep_calls = CASE/'prepare/MODEL_CALLS.json'
            calls = (read(prep_calls) if prep_calls.exists() else [])+calls
        entry['preparation_seconds'] = read(CASE/'prepare/OUTCOME.json').get('generation_seconds', 0) if arm in SHORTTRIP_ARMS else 0
        entry['end_to_end_seconds'] = outcome.get('generation_seconds', 90) + entry['preparation_seconds']
        entry['model_calls'] = len(calls)
        entry['tokens'] = {k:sum(c.get('usage',{}).get(k,0) or 0 for c in calls)
                          for k in ('prompt_tokens','completion_tokens','total_tokens')}
        result[arm] = entry
    save(CASE/'EVALUATION.json', result)
    print(args.case, {k:v['qualified'] for k,v in result.items()}, flush=True)

if args.mode == 'evaluate':
    evaluate()
    save(CASE/'evaluate/OUTCOME.json', {'state':'evaluated', 'case':args.case, 'mode':'evaluate'})
    raise SystemExit(0)

folder = CASE/args.mode
folder.mkdir(parents=True, exist_ok=True)
started = perf_counter()
TASK_START = started
status = {'state':'running', 'mode':args.mode, 'case':args.case}
save(folder/'OUTCOME.json', status)
try:
    if args.mode == 'prepare':
        full_input = read(BASE/'inputs'/f'{args.case}.json')
        if full_input.get('tag') == 'controlled_budget':
            # Isolate budget sensitivity from natural-language extraction noise.
            # Both controlled-experiment arms receive this identical typed input.
            from chinatravel.personalization.tripspec import label_tuple
            spec = make_spec('')
            spec['raw_text'] = q['nature_language']
            amount = full_input['controlled_budget']
            quote = f'总预算{amount}元'
            offset = spec['raw_text'].index(quote)
            spec['items'].append(label_tuple('budget','lte','CNY/group','total_trip','hard',amount,
                {'type':'original_text','text':quote,'start':offset,'end':offset+len(quote)}))
            spec['experiment_input'] = 'controlled confirmed budget; no model extraction'
        else:
            spec = make_spec(q['nature_language'])
        save(CASE/'spec.json', spec)
        save(CASE/'public-query.json', q)
        neutral = make_spec('')
        # The direct baseline gets neutral facts and the original public request,
        # never P042's extracted preferences or the official reference answers.
        save(CASE/'neutral-spec.json', neutral)
        save(CASE/'neutral-snapshot.json', facts.trip_snapshot(neutral, limit=100))
        if spec['ready']:
            save(CASE/'snapshot.json', facts.trip_snapshot(spec))
        else:
            save(CASE/'snapshot.json', read(CASE/'neutral-snapshot.json'))
        status.update(state='prepared', ready=spec['ready'], model=spec['model'])
    elif args.mode in SHORTTRIP_ARMS:
        from chinatravel.personalization.trip_recovery import run_trip_with_recovery
        spec = read(CASE/'spec.json')
        native = run_trip_with_recovery(spec, folder/'native', env, facts, model=args.mode != 'no_model',
                    seconds=24, candidates=15, quality_seconds=0 if args.mode == 'no_visit' else 30,
                    improve_meals=args.mode != 'no_meal', extend_search=args.mode != 'no_extension',
                    search_deadline=perf_counter()+60)
        status.update(state=native['state'], native=native)
        native_folder = folder/'native'
        recovery_path = native_folder/'RECOVERY.json'
        if recovery_path.exists() and read(recovery_path).get('restored'):
            native_folder = native_folder/read(recovery_path)['restored']
            status['recovered_original_requirements'] = True
        view_path = native_folder/'PLAN_VIEW.json'
        if view_path.is_file():
            view = read(view_path)
            archive = read(native_folder/'CANDIDATE_ARCHIVE.json')['archive']
            chosen = next(c for c in archive if c['id']==view['recommended_id'])
            save(folder/'PLAN.json', chosen['itinerary'])
            status.update(candidate_count=len(archive), visible_count=len(view['candidates']),
                          first_seconds=native.get('first_visible_seconds'))
    elif args.mode == 'direct_model':
        from compare_planning_models import model_facts, normalize_direct, DIRECT_PROMPT
        from chinatravel.personalization.planning_compat import constructor_input, prepare_snapshot_routes
        from chinatravel.personalization.tripspec import request_deepseek_json
        from chinatravel.planning.engine import Constructor
        neutral, snapshot = read(CASE/'neutral-spec.json'), read(CASE/'neutral-snapshot.json')
        request, _ = constructor_input(neutral, snapshot=snapshot)
        prepare_snapshot_routes(request, env, facts)
        traveler = Constructor(request, env, 90, 1)
        packet, records, outbound, inbound = model_facts(snapshot, traveler)
        packet['original_public_request'] = q
        save(folder/'MODEL_FACTS.json', packet)
        prompt = DIRECT_PROMPT+'\n必须同时满足 original_public_request 中原文的要求。只输出一套完整方案。'
        reply = request_deepseek_json(prompt, packet, max_tokens=4096, timeout=60, capture_invalid=True)
        save(folder/'MODEL_REPLY.json', asdict(reply))
        if reply.error:
            status.update(state='model_error', error=reply.error)
        else:
            traveler.deadline = started+90
            save(folder/'PLAN.json', normalize_direct(reply.draft,records,outbound,inbound,traveler))
            status.update(state='generated', first_seconds=perf_counter()-started, candidate_count=1)
    else:
        from chinatravel.agent.nesy_agent.llm_driven_rec import LLMDrivenAgent
        source = Path(inspect.getfile(LLMDrivenAgent))
        legacy_modules = {name:module for name,module in sys.modules.copy().items()
                          if (name == 'chinatravel' or name.startswith('chinatravel.'))
                          and not (name == 'chinatravel.environment' or name.startswith('chinatravel.environment.'))}
        from chinatravel.personalization.planning_compat import prepare_snapshot_routes
        prepare_snapshot_routes(q, env, facts)
        from chinatravel.environment.world_env import WorldEnv
        env = WorldEnv(lang='zh')
        # The sandbox activation replaces chinatravel imports. Keep the baseline
        # agent and all its compiler helpers together, while using V20 tools.
        sys.modules.update(legacy_modules)
        for name,module in legacy_modules.items():
            if hasattr(module,'__path__'):
                relative=Path(*name.split('.'))
                module.__path__ = [str(ROOT/relative),str(facts.sandbox.root/relative)]
        import chinatravel.soft_constraints.time_preferences
        import chinatravel.symbol_verification.local_route_replay
        from chinatravel.agent.llms import create_llm
        status['baseline_source'] = str(source)
        status['baseline_sha256'] = sha256(source.read_bytes()).hexdigest()
        llm = create_llm('deepseek-flash', max_tokens=4096)
        llm.default_request_args.update(temperature=0, extra_body={'thinking':{'type':'disabled'}})
        llm._client_kwargs.update(timeout=60, max_retries=0)
        agent = LLMDrivenAgent(method='LLMNeSy', env=env, backbone_llm=llm,
                              cache_dir=str(folder/'cache'), log_dir=str(folder/'cache'),
                              debug=False, lang='zh')
        # Adapt the baseline's tool instances to the SAME activated snapshot.
        # Keep its translation, rankings, search and stop behavior unchanged.
        legacy_check = agent.run.__globals__['func_commonsense_constraints']
        tool_globals = legacy_check.__globals__
        tool_globals['_TOOLS_BY_LANG']['zh'] = (env.accommodations, env.restaurants,
                    env.attractions, env.intercitytransport, env.transportation)
        tool_globals['_set_tool_lang']('zh')
        status['route_tool_source'] = inspect.getfile(type(env.transportation))
        status['environment_alignment'] = 'fresh activated V20 WorldEnv and shared verification tool instances'
        agent.TIME_CUT = 60
        save(folder/'OUTCOME.json', status)
        success, plan = agent.run(q, load_cache=False, oralce_translation=False, preference_search=False)
        if isinstance(plan,dict) and plan.get('itinerary'):
            save(folder/'PLAN.json', plan)
        status.update(state='generated' if success else 'no_solution', self_reported_success=bool(success),
                      first_seconds=perf_counter()-started if success else None, candidate_count=int(bool(success)))
except Exception as error:
    status.update(state='error', error_type=type(error).__name__, error=str(error)[:400])
    import traceback
    traceback.print_exc()
finally:
    status['generation_seconds'] = perf_counter()-started
    save(folder/'OUTCOME.json', status)
print(json.dumps({k:status[k] for k in ('case','mode','state','generation_seconds')},ensure_ascii=False),flush=True)
