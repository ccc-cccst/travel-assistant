"""Concurrent controlled-budget queue; shared OS locks make resume idempotent."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
from pathlib import Path
from supplement_run import DEFAULT_OUT, ROOT, read, run_case, save

if __name__=='__main__':
    out=DEFAULT_OUT
    manifest=read(out/'MANIFEST.json')
    cases=[c for c in manifest['cases'] if c['experiment']=='difficulty']
    save(out/'BUDGET_EXECUTION.json',dict(workers=8,other_queue_workers=6,
        started_utc=datetime.now(timezone.utc).isoformat(),
        scheduling='Concurrent controlled-budget queue, with per-task OS locks and completed-task reuse',
        worker_sha256=hashlib.sha256((ROOT/'tools/supplement_worker.py').read_bytes()).hexdigest()))
    results=[]
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures={pool.submit(run_case,out,c):c for c in cases}
        for future in as_completed(futures):
            try: result=future.result()
            except Exception as e:result=dict(case=futures[future]['case'],state='orchestrator_error',error=repr(e))
            results.append(result)
            save(out/'BUDGET_PROGRESS.json',dict(total=len(cases),completed=len(results),results=results))
            print(len(results),'/',len(cases),result,flush=True)
