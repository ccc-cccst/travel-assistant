"""Reuse the eight budget slots for remaining main trials after budgets finish."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import time
from supplement_run import DEFAULT_OUT, read, run_case, save

if __name__=='__main__':
    out=DEFAULT_OUT
    while True:
        p=out/'BUDGET_PROGRESS.json'
        if p.exists():
            progress=read(p)
            if progress['completed']==progress['total']:break
        time.sleep(5)
    cases=[c for c in reversed(read(out/'MANIFEST.json')['cases']) if c['experiment']=='main']
    cases=[c for c in cases if not (out/c['case']/'EVALUATION.json').exists()]
    save(out/'TAIL_EXECUTION.json',dict(workers=8,other_queue_workers=6,
        started_utc=datetime.now(timezone.utc).isoformat(),cases=len(cases),
        scheduling='Budget slots reassigned to remaining main cases, reverse order; task locks prevent duplicate execution'))
    results=[]
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures={pool.submit(run_case,out,c):c for c in cases}
        for future in as_completed(futures):
            try:result=future.result()
            except Exception as e:result=dict(case=futures[future]['case'],state='orchestrator_error',error=repr(e))
            results.append(result)
            save(out/'TAIL_PROGRESS.json',dict(total=len(cases),completed=len(results),results=results))
            print(len(results),'/',len(cases),result,flush=True)
