"""Self-contained Windows launcher. No sibling-workspace or stored-key fallback."""
from pathlib import Path
import argparse, ctypes, hashlib, json, os, shutil, subprocess, sys, time
from urllib.request import ProxyHandler, build_opener
from resources import prepare_data

PROJECT = Path(__file__).resolve().parents[2]
ROOT = PROJECT / 'app'
PLANNER = ROOT / 'combined version_personalized'
RUNTIME = PROJECT / 'runtime'
ALLOWED = {'DEEPSEEK_API_KEY','AMAP_KEY','SHORTTRIP_QWEN_AUTOSTART','SHORTTRIP_GPU_LAYERS'}

def load_config():
    initial=set(os.environ)
    try:
        from credentials import read_credentials
        for k,v in read_credentials().items():
            if v:os.environ.setdefault(k,v)
    except Exception:
        print('Saved user credentials unavailable; config.env / environment variables can still be used.')
    p=PROJECT/'config/config.env'
    if not p.exists():p=PROJECT/'config.env'  # compatibility for an older personal configuration
    if not p.exists():return
    for line in p.read_text(encoding='utf-8-sig').splitlines():
        line=line.strip()
        if not line or line.startswith('#'):continue
        name,sep,value=line.partition('=')
        if not sep or name.strip() not in ALLOWED:raise ValueError('Unknown setting in config.env: '+name)
        value=value.strip().strip('\"\'')
        if value and name.strip() not in initial:os.environ[name.strip()]=value

def get(url):
    try:
        with build_opener(ProxyHandler({})).open(url,timeout=3) as r:return json.load(r)
    except Exception:return None

def signature(pid):
    from ctypes import wintypes as w
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.OpenProcess.restype=w.HANDLE
    api.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
    api.GetProcessTimes.argtypes=[w.HANDLE,*([ctypes.POINTER(w.FILETIME)]*4)]
    api.CloseHandle.argtypes=[w.HANDLE]
    handle=api.OpenProcess(0x1000,False,pid)
    if not handle:return None
    try:
        values=[w.FILETIME() for _ in range(4)]
        if not api.GetProcessTimes(handle,*map(ctypes.byref,values)):return None
        return (values[0].dwHighDateTime<<32)|values[0].dwLowDateTime
    finally:api.CloseHandle(handle)

def stop():
    from ctypes import wintypes as w
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.OpenProcess.restype=w.HANDLE
    api.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD]
    api.TerminateProcess.argtypes=[w.HANDLE,w.UINT]
    api.CloseHandle.argtypes=[w.HANDLE]
    state=RUNTIME/'services.json'
    if not state.exists():print('No services started by this folder.');return
    for row in json.loads(state.read_text(encoding='utf-8'))['processes']:
        if row.get('signature') is None or signature(row['pid'])!=row['signature']:continue
        handle=api.OpenProcess(1,False,row['pid'])
        if handle:
            try:api.TerminateProcess(handle,0)
            finally:api.CloseHandle(handle)
    print('Stopped this folder\'s web and planner services. Local model is managed separately.')

def stop_model():
    """Stop only the registered executable belonging to this application folder."""
    from ctypes import wintypes as w
    folder=ROOT/'ShortTrip/artifacts/local'
    marker=folder/'server.pid'
    if not marker.is_file():
        print('No local model registered by this folder.');return
    pid=int(marker.read_text(encoding='ascii').strip())
    api=ctypes.WinDLL('kernel32',use_last_error=True)
    api.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];api.OpenProcess.restype=w.HANDLE
    api.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)]
    api.TerminateProcess.argtypes=[w.HANDLE,w.UINT]
    api.WaitForSingleObject.argtypes=[w.HANDLE,w.DWORD]
    api.CloseHandle.argtypes=[w.HANDLE]
    handle=api.OpenProcess(0x101001,False,pid)
    if not handle:
        error=ctypes.get_last_error()
        if error not in (87,1168):raise ctypes.WinError(error)
        marker.unlink();print('Removed stale local-model registration.');return
    try:
        value=ctypes.create_unicode_buffer(32768);size=w.DWORD(len(value))
        if not api.QueryFullProcessImageNameW(handle,0,value,ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        expected=folder/'llama-b12211-cuda12.4/llama-server.exe'
        if Path(value.value).resolve()!=expected.resolve():
            raise RuntimeError('Local-model PID belongs to a different executable; left it running.')
        if not api.TerminateProcess(handle,0):raise ctypes.WinError(ctypes.get_last_error())
        if api.WaitForSingleObject(handle,10000)!=0:
            raise RuntimeError('Local model has not exited; retained its registration.')
        marker.unlink()
        print('Stopped this folder\'s local Qwen model.')
    finally:api.CloseHandle(handle)

def ensure_python():
    env=PLANNER/'.venv';python=env/'Scripts/python.exe'
    if env.exists():
        try:
            check=subprocess.run([str(python),'-X','utf8','-c',
                'import sys;print(sys.prefix);sys.exit(sys.version_info[:2]!=(3,12) or sys.maxsize<=2**32)'],
                capture_output=True,text=True,encoding='utf-8',timeout=15)
            usable=check.returncode==0 and bool(check.stdout) and Path(check.stdout.strip()).resolve()==env.resolve()
        except (OSError,subprocess.TimeoutExpired,ValueError):usable=False
        if not usable:
            # A copied Windows venv can still refer to the previous machine's Python.
            # Preserve it, then create an environment using this machine's interpreter.
            RUNTIME.mkdir(exist_ok=True)
            backup=RUNTIME/('previous-venv-'+str(time.time_ns()))
            if not env.resolve().is_relative_to(PROJECT.resolve()) or not backup.resolve().is_relative_to(PROJECT.resolve()):
                raise RuntimeError('Environment paths must stay within this project.')
            env.rename(backup)
            print('Rebuilding a copied Python environment; the previous environment is preserved in runtime.')
    if not python.exists():subprocess.run([sys.executable,'-m','venv',str(env)],check=True)
    requirements=PLANNER/'requirements.txt';stamp=env/'shorttrip-requirements.sha256'
    digest=hashlib.sha256(requirements.read_bytes()).hexdigest()
    if not stamp.exists() or stamp.read_text()!=digest:
        wheels=PROJECT/'vendor/wheels'
        extra=['--no-index','--find-links',str(wheels)] if (wheels/'COMPLETE').exists() else []
        subprocess.run([str(python),'-m','pip','install','--disable-pip-version-check',*extra,'-r',str(requirements)],check=True)
        stamp.write_text(digest)
    return str(python),env/'Lib/site-packages'

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,default=8795);p.add_argument('--planner-port',type=int,default=8781)
    p.add_argument('--no-browser',action='store_true');p.add_argument('--no-qwen',action='store_true')
    p.add_argument('--demo',action='store_true',help='Ignore cloud/map keys and skip model startup.')
    p.add_argument('--install-only',action='store_true');p.add_argument('--stop',action='store_true')
    p.add_argument('--stop-model',action='store_true',help='Stop only this folder\'s registered Qwen executable.')
    p.add_argument('--prepare-data-only',action='store_true',help='Restore compressed data without installing dependencies or starting services.')
    args=p.parse_args()
    if sys.platform!='win32' or sys.version_info[:2]!=(3,12) or sys.maxsize<=2**32:
        sys.exit('Please install 64-bit Python 3.12 on Windows, then run Start.cmd.')
    if args.stop:return stop()
    if args.stop_model:return stop_model()
    if args.prepare_data_only:
        print('Data resources ready: '+str(len(prepare_data(PROJECT)))+' restored.');return
    if args.port==args.planner_port:sys.exit('Web and planner ports must differ.')
    if not args.demo:load_config()
    if args.demo:
        for key in ['DEEPSEEK_API_KEY','AMAP_KEY']:os.environ.pop(key,None)
    native,site=ensure_python()
    if args.install_only:return
    for relative in prepare_data(PROJECT):print('Restored bundled data: '+relative)
    base=f'http://127.0.0.1:{args.port}';planner_base=f'http://127.0.0.1:{args.planner_port}'
    import socket
    for number in (args.port,args.planner_port):
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1',number))==0:
                health=get(base+'/api/workbench-status')
                if (health and health.get('workspace')==str(ROOT) and health.get('planner_port')==args.planner_port
                        and get(planner_base+'/options')):
                    print(base+'/atlas.html?new=1')
                    if not args.no_browser:os.startfile(base+'/atlas.html?new=1')
                    return
                sys.exit(f'Port {number} is occupied. Stop the other version or use --port / --planner-port.')
    want_local=not args.no_qwen and not args.demo and os.environ.get('SHORTTRIP_QWEN_AUTOSTART','1')=='1'
    model_files_ready=all((ROOT/path).is_file() for path in (
        'ShortTrip/artifacts/local/Qwen3.5-4B-Q8_0.gguf',
        'ShortTrip/artifacts/local/llama-b12211-cuda12.4/llama-server.exe'))
    if want_local and not model_files_ready:
        print('Local model resources are optional and not bundled. See docs/使用说明/本地模型下载与配置.md; continuing with available services.')
    if want_local and model_files_ready:
        ps=shutil.which('pwsh.exe') or 'powershell.exe'
        command=[ps,'-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'ShortTrip/Start-LocalQwen.ps1'),
                 '-GpuLayers',os.environ.get('SHORTTRIP_GPU_LAYERS','99')]
        if subprocess.run(command,cwd=ROOT).returncode:print('Local Qwen unavailable; starting workbench with other available modes.')
    RUNTIME.mkdir(exist_ok=True);processes=[]
    archive=PLANNER/'result/experiments/P042_search_budget/paired_release/shanghai_hangzhou/new'
    bootstrap='import site,sys,runpy;site.addsitedir(sys.argv.pop(1));runpy.run_module(sys.argv.pop(1),run_name="__main__")'
    web_bootstrap='import site,sys,runpy;site.addsitedir(sys.argv.pop(1));runpy.run_path(sys.argv.pop(1),run_name="__main__")'
    services=[('planner',[native,'-B','-X','utf8','-c',bootstrap,str(site),'chinatravel.personalization.web','--port',str(args.planner_port)],
               PLANNER,planner_base+'/options'),
              ('web',[native,'-B','-X','utf8','-c',web_bootstrap,str(site),str(ROOT/'shorttrip-webui/shorttrip-webui/webui/backend/server.py'),
                '--demo-routes','--port',str(args.port),'--personalized-port',str(args.planner_port),
                '--personalized-archive',str(archive),'--planner-root',str(PLANNER),'--snapshot-roots',str(ROOT/'ShortTrip/artifacts/data')],ROOT,base+'/api/workbench-status')]
    try:
        for name,cmd,cwd,health in services:
            with (RUNTIME/(name+'.stdout.log')).open('ab') as out,(RUNTIME/(name+'.stderr.log')).open('ab') as err:
                process=subprocess.Popen(cmd,cwd=cwd,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
            processes.append({'pid':process.pid,'signature':signature(process.pid),'name':name})
            (RUNTIME/'services.json').write_text(json.dumps({'workspace':str(ROOT),'processes':processes},ensure_ascii=False),encoding='utf-8')
            began=time.monotonic()
            while not get(health):
                if process.poll() is not None:raise RuntimeError(f'{name} failed; see runtime/{name}.stderr.log')
                if time.monotonic()-began>90:raise RuntimeError(f'{name} did not start within 90 seconds.')
                time.sleep(.4)
    except Exception:
        stop();raise
    print('ShortTrip: '+base+'/atlas.html?new=1')
    print('Saved trips: '+base+'/archive-library.html')
    print('Models: '+json.dumps(get(planner_base+'/options').get('model_providers',{})))
    if not args.no_browser:os.startfile(base+'/atlas.html?new=1')

if __name__=='__main__':main()
