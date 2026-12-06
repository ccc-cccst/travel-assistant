"""Finalize only after all scheduled trials have independent evaluations."""
from datetime import datetime,timezone
import hashlib
import importlib.metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile
from supplement_run import DEFAULT_OUT,ROOT,read,save

def finalize(out):
    manifest=read(out/'MANIFEST.json')
    issues=[];runs=0;checks={'no_model':0,'no_extension':0,'no_meal':0,'no_visit':0}
    for case in manifest['cases']:
        path=out/case['case']
        evaluation=read(path/'EVALUATION.json')
        if set(evaluation)!=set(case['arms']):issues.append([case['case'],'missing evaluated arms'])
        runs+=len(evaluation)
        for arm,result in evaluation.items():
            if result['outcome']['state'] in ['running','worker_error']:
                issues.append([case['case'],arm,result['outcome']['state']])
            if case['experiment']=='difficulty' and result.get('qualified'):
                cost=(result.get('metrics') or {}).get('total_cost_cny')
                if cost is None or cost>case['budget']+.01:issues.append([case['case'],arm,'budget mismatch'])
            folder=path/arm/'native'
            if arm=='no_model' and (folder/'TRIP_SKETCHES.json').exists():
                checks[arm]+=1
                if read(folder/'TRIP_SKETCHES.json')['model']['attempts']!=0:issues.append([case['case'],arm,'model called'])
            if arm=='no_extension' and (folder/'CANDIDATE_ARCHIVE.json').exists():
                checks[arm]+=1
                if 'extended_search' in read(folder/'CANDIDATE_ARCHIVE.json'):issues.append([case['case'],arm,'extension enabled'])
            for removed,filename in [('no_meal','MEAL_REFINEMENT.json'),('no_visit','VISIT_REFINEMENT.json')]:
                if arm==removed:
                    checks[arm]+=1
                    if (folder/filename).exists():issues.append([case['case'],arm,'removed stage executed'])
    if runs!=manifest['generation_jobs']:issues.append(['run count',runs,manifest['generation_jobs']])
    for split,digest in manifest['source_sha256'].items():
        p=ROOT.parent/'ChinaTravel-main/reproduction/data'/f'{split}.csv'
        if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:issues.append(['source changed',split])
    packages={}
    for name in ['openai','httpx','httpx2','numpy','pandas','jsonschema','socksio']:
        try:packages[name]=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:pass
    save(out/'COMPLETION_AUDIT.json',dict(completed_utc=datetime.now(timezone.utc).isoformat(),
        scheduled_runs=manifest['generation_jobs'],evaluated_runs=runs,issues=issues,
        module_switch_checks=checks,packages=packages,python=sys.version,
        pass_status='passed' if not issues else 'needs_review'))
    if issues:
        print('AUDIT_REQUIRES_REVIEW',json.dumps(issues,ensure_ascii=False),flush=True);return
    subprocess.run(['python','-X','utf8',str(ROOT/'tools/supplement_report.py'),'--out',str(out)],check=True)
    source=out/'source';source.mkdir(exist_ok=True)
    for name in ['supplement_worker','supplement_run','supplement_budget_run','supplement_tail_run','supplement_report','supplement_finalize']:
        shutil.copy2(ROOT/'tools'/f'{name}.py',source/f'{name}_final.py')
    shutil.copy2(ROOT/'tests/test_supplement_protocol.py',source/'test_supplement_protocol.py')
    save(out/'FINAL_SOURCE_HASHES.json',{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source.glob('*.py')})
    members=[p for pattern in ['*.csv','*.md','*.json','charts/*.png','charts/*.svg','source/*.py','inputs/*.json',
                '*/EVALUATION.json','*/*/PLAN.json','*/*/OUTCOME.json','*/*/MODEL_CALLS.json','*/spec.json','*/snapshot.json']
             for p in out.glob(pattern) if p.name not in ['FINALIZED.json','ARTIFACT_HASHES.json','LIBRARY_RECEIPTS.json']]
    save(out/'ARTIFACT_HASHES.json',{p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in members})
    members.append(out/'ARTIFACT_HASHES.json')
    package=out/'ShortTrip_Supplementary_Experiments.zip'
    with zipfile.ZipFile(package,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        for p in members:archive.write(p,p.relative_to(out))
    with zipfile.ZipFile(package) as archive:
        if archive.testzip() is not None:raise RuntimeError('ZIP integrity check failed')
    save(out/'FINALIZED.json',dict(completed_utc=datetime.now(timezone.utc).isoformat(),
        runs=runs,package=str(package),package_bytes=package.stat().st_size,
        package_sha256=hashlib.sha256(package.read_bytes()).hexdigest()))
    print('FINALIZED',runs,str(package),flush=True)

if __name__=='__main__':
    out=DEFAULT_OUT
    manifest=read(out/'MANIFEST.json')
    while not all((out/c['case']/'EVALUATION.json').exists() for c in manifest['cases']):
        time.sleep(10)
    finalize(out)
