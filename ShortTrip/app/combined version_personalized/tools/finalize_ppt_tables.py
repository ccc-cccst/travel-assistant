"""Wait for authorized measurements, score offline, and write text/table deliverables."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from time import sleep

ROOT=Path(__file__).resolve().parents[1];WORKSPACE=ROOT.parents[1]
P075=WORKSPACE/'experiment/ShortTrip_P075';OUT=WORKSPACE/'experiment/汇报材料'
E1=WORKSPACE/'experiment/ShortTrip_P073/Campaign';E5=P075/'E5'
PACKAGE=WORKSPACE/'shorttrip_scoring_package_20261120'
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    while True:
        progress={suite:read(root/'PROGRESS.json') if (root/'PROGRESS.json').exists() else {} for suite,root in [('E1',E1),('E5',E5)]}
        save(P075/'DELIVERY_PROGRESS.json',{'state':'waiting_for_measurements','progress':progress})
        if progress['E1'].get('done')==72 and progress['E5'].get('done')==36:break
        sleep(15)
    for suite,root,n in [('E1',E1,72),('E5',E5,36)]:
        folder=P075/('E6_'+suite)
        if not folder.exists():
            save(P075/'DELIVERY_PROGRESS.json',{'state':'scoring','suite':suite})
            with (P075/('E6_'+suite+'.log')).open('w',encoding='utf-8') as log:
                subprocess.run([sys.executable,'-u','-B','-X','utf8',str(ROOT/'tools/score_ppt_experience.py'),
                    '--campaign',str(root),'--package',str(PACKAGE),'--out',str(folder),'--suite',suite],stdout=log,stderr=log,check=True)
        assert len(read(folder/'SCORES.json'))==n
    subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/audit_ppt_paired.py')],check=True)
    subprocess.run([sys.executable,'-X','utf8',str(ROOT/'tools/write_ppt_tables.py')],check=True)
    checks={};warnings=[]
    for suite,root,n in [('E1',E1,72),('E5',E5,36)]:
        rows=read(root/'ROWS.json');assert len(rows)==n and len({(r['provider'],r['uid'],r['method']) for r in rows})==n
        manifest=read(P075/('E6_'+suite)/'MANIFEST.json')
        changed=[p for p,h in manifest['source_hashes'].items() if sha(Path(p))!=h]
        package_changed=[p for p,h in manifest['package_hashes'].items() if sha(PACKAGE/p)!=h]
        assert not changed and not package_changed
        checks[suite]={'rows':n,'unique_trials':True,'scoring_sources_unchanged':True,'scoring_package_unchanged':True,
                       'usage_incomplete':sum(r.get('usage_incomplete',False) for r in rows)}
        if checks[suite]['usage_incomplete']:warnings.append(f'{suite} 部分 usage 不完整，已排除其 token 汇总，原记录保留。')
    rows=read(E5/'ROWS.json')
    for uid in {r['uid'] for r in rows}:
        rr=[r for r in rows if r['uid']==uid]
        for key in ('input_sha256','snapshot_sha256','context_sha256'):
            values={r[key] for r in rr if key in r};assert len(values)<=1
            if len([r for r in rr if key in r])!=3:warnings.append(uid+' 有异常臂未写完整输入标记；见 frozen 输入和 WORKER.log。')
    checks['E5']['common_inputs_verified']=True
    save(OUT/'交付核查.json',{'completed_at':datetime.now().astimezone().isoformat(),'checks':checks,'warnings':warnings,
         'format':'text_and_tables','real_measurements_only':True,'presentation_claim':'use measured tradeoffs; no claim of universal superiority'})
    save(P075/'DELIVERY_PROGRESS.json',{'state':'text_tables_ready_for_final_review','checks':checks,'warnings':warnings})
    print('Text/table material produced and integrity checked.',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as e:
        save(P075/'DELIVERY_ERROR.json',{'type':type(e).__name__,'message':str(e)})
        raise
