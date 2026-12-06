"""Offline checks for experimental controls; fake replies are never benchmark data."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
from run_ppt_e5_v2 import provider_for
from chinatravel.personalization.tripspec import ModelReply

frozen={'slots':[{'day':1,'index':0},{'day':2,'index':0}], 'options':{'P1':'a','P2':'b'},
        'context':{'places':{'P1':{'name':'甲'},'P2':{'name':'乙'}},'requirements':[], 'slots':[1,2]},
        'template':[{'day':1,'core_ids':['a'],'alternative_ids':['b']},{'day':2,'core_ids':['b'],'alternative_ids':['a']}]}
with TemporaryDirectory() as d:
    root=Path(d); records={}
    for arm in ('batch_core','step_core'):
        seen=[]
        def send(prompt,payload,**kwargs):
            seen.append((payload,kwargs))
            return ModelReply(draft={'picks':['P2','P1']} if arm=='batch_core' else {'pick':['P2','P1'][len(seen)-1]},
                              attempts=1,usage={'prompt_tokens':11,'completion_tokens':3},elapsed_seconds=.1)
        reply=provider_for(arm,frozen,root/arm,perf_counter()+100,send)('',{})
        assert reply.error is None
        assert reply.draft['layouts'][0][0]['core_ids']==['b']
        assert reply.draft['layouts'][0][1]['core_ids']==['a']
        assert all(0<kw['timeout']<=45 for _,kw in seen)
        assert all(all(p[k]==v for k,v in frozen['context'].items()) for p,_ in seen)
        records[arm]={'calls':len(seen),'slots':2,'timeout_bounded':True,'context_preserved':True}
    assert records['batch_core']['calls']==1 and records['step_core']['calls']==2
    duplicate=provider_for('batch_core',frozen,root/'duplicate',perf_counter()+100,
        lambda *a,**k:ModelReply(draft={'picks':['P1','P1']},attempts=1))('',{})
    assert duplicate.error=='invalid_or_repeated_picks' and duplicate.draft is None
    timeout=provider_for('step_core',frozen,root/'timeout',perf_counter()-1,
        lambda *a,**k:(_ for _ in ()).throw(AssertionError('must not call after deadline')))('',{})
    assert timeout.error=='model_budget_exhausted'
    assert frozen['template'][0]['core_ids']==['a']
    result={'type':'offline control check, synthetic model replies, not experiment measurements',
            'arms':records,'reject_duplicate':True,'stop_at_deadline':True,'template_unchanged':True}
    output=Path(sys.argv[1]);output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
