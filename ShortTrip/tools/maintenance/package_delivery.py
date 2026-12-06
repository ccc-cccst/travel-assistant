"""Package the independent folder, omitting machine-local state and credentials."""
from pathlib import Path
import argparse, hashlib, json, os, re, sys, time, zipfile

ROOT=Path(__file__).resolve().parents[2]
EXCLUDE={'.venv','.git','.secrets','node_modules','__pycache__','.pytest_cache','runtime','.playwright-cli'}
TEXT={'.py','.js','.html','.css','.md','.txt','.json','.jsonl','.csv','.xml','.rels','.ps1','.cmd','.yaml','.yml','.toml','.ini','.cfg','.env'}
TOKEN=re.compile(rb'(?:sk-[A-Za-z0-9_-]{18,}|gh[pousr]_[A-Za-z0-9]{32,})')

def files():
    for parent,dirs,names in os.walk(ROOT):
        dirs[:]=[d for d in dirs if d not in EXCLUDE]
        for name in names:
            p=Path(parent)/name
            if name=='config.env' or (name.startswith('.env') and not name.endswith('.example')):continue
            if p.suffix.lower() in {'.pyc','.pyo','.pid','.dpapi','.key','.log'}:continue
            yield p

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--scan-only',action='store_true');args=parser.parse_args()
    sys.path.insert(0,str(ROOT/'tools/launcher'));known=[]
    try:
        from credentials import read_credentials
        known=[v.encode() for v in read_credentials().values() if isinstance(v,str) and len(v)>15]
    except Exception:pass
    entries=sorted(files());issues=[];checked=0
    def scan(data,label):
        nonlocal checked
        checked+=1
        if TOKEN.search(data) or any(value in data for value in known):issues.append(label)
    for p in entries:
        rel=str(p.relative_to(ROOT))
        if p.suffix.lower() in TEXT:scan(p.read_bytes(),rel)
        elif p.suffix.lower() in {'.pptx','.docx','.xlsx','.zip'}:
            try:
                with zipfile.ZipFile(p) as z:
                    for item in z.infolist():
                        if Path(item.filename).suffix.lower() in TEXT and item.file_size<50_000_000:
                            scan(z.read(item),rel+'!'+item.filename)
            except zipfile.BadZipFile:issues.append(rel+' (unreadable archive)')
    report={'date':time.strftime('%Y-%m-%d %H:%M:%S'),'files':len(entries),'uncompressed_bytes':sum(p.stat().st_size for p in entries),
            'text_or_archive_entries_checked':checked,'known_credentials_checked':len(known),'credential_findings':issues,
            'exclusions':sorted(EXCLUDE)+['config.env','actual .env files','*.dpapi','*.key','*.pid','*.log']}
    (ROOT/'docs/构建记录/PACKAGE_CHECK.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False),flush=True)
    if issues:raise SystemExit('Packaging stopped; inspect credential findings without publishing key values.')
    if args.scan_only:return
    output=ROOT.parent/(ROOT.name+'.zip')
    if output.exists():raise SystemExit('ZIP exists; preserve it and choose a new package path.')
    stored={'.gguf','.whl','.zip','.7z','.mp4','.pptx','.docx','.xlsx','.png','.jpg','.jpeg','.pdf','.gz'}
    with zipfile.ZipFile(output,'w',allowZip64=True,compression=zipfile.ZIP_DEFLATED,compresslevel=1) as z:
        for i,p in enumerate(sorted(files())):
            z.write(p,ROOT.name+'/'+p.relative_to(ROOT).as_posix(),compress_type=zipfile.ZIP_STORED if p.suffix.lower() in stored else zipfile.ZIP_DEFLATED)
            if i and i%5000==0:print('Packed '+str(i)+' files',flush=True)
    h=hashlib.sha256()
    with output.open('rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
    output.with_suffix('.zip.sha256').write_text(h.hexdigest()+'  '+output.name+'\n',encoding='utf-8')
    with zipfile.ZipFile(output) as z:
        names=z.namelist()
        assert len(names)>1000
        assert not any('/.venv/' in n or '/.secrets/' in n or n.endswith('/config.env') for n in names)
        assert ROOT.name+'/Start.cmd' in names
    print(json.dumps({'zip':str(output),'bytes':output.stat().st_size,'entries':len(names),'sha256':h.hexdigest()},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
