"""Audit the pinned snapshot offline. --upstream additionally verifies original files, without installing anything."""
import hashlib, json, csv, zipfile, io, sys
from pathlib import Path
from decimal import Decimal
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'需求工作台'/'design_kit'))
import handbook as h
B=h.BASE
def sha(raw):return hashlib.sha256(raw).hexdigest()
def rawrows(raw):
    rows=csv.reader(io.StringIO(raw.decode('utf-8-sig')))
    hd=[k.strip() for k in next(rows)]
    return {(r[0],k):v.strip() for r in rows if r for k,v in zip(hd[1:],r[1:]) if v.strip()}

def verify():
    db=h.MANIFEST
    sdk=h.SCA
    def require(ok,message):
        if not ok: raise ValueError(message)
    files=db['files']
    for name,row in files.items():
        require(sha((B/name).read_bytes())==row['sha256'],name)
    for name,expected in sdk['files'].items():
        require(sha((HERE.parents[2]/sdk['location']/name).read_bytes())==expected,name)
    for entry in h.METHODS.values():
        for ref in entry['source']:
            p=h.source_path(ref)
            if isinstance(p,str):continue
            require(p.is_file(),ref)
            if ref.startswith('sca:'):
                require(p.relative_to(HERE.parents[2]/sdk['location']).as_posix() in sdk['files'],ref)
            else:require(p.relative_to(B).as_posix() in files,ref)
    differences=h.read(HERE/'release-diff.json')
    for file,report in differences.items():
        if report['byte_equal']:
            require(sha((B/'sources/bd'/file).read_bytes())==report['wheel_sha256']==report['git_sha256'],file)
        else:
            raw1,raw2=[(B/'sources/quarantine'/tag/file).read_bytes() for tag in ('0.4.0','git')]
            require(sha(raw1)==report['wheel_sha256'] and sha(raw2)==report['git_sha256'],file)
            x,y=rawrows(raw1),rawrows(raw2)
            diff=[dict(key=k[0],column=k[1],release=x[k],snapshot=y[k]) for k in sorted(x.keys()&y.keys()) if x[k]!=y[k]]
            require(diff==report['changes'] and len(diff)==report['unlike'] and len(y.keys()-x.keys())==report['added'] and len(x.keys()-y.keys())==report['removed'],file)
    # Compare independently published suggestions, not implied standards. Tap comparison assumes the listed pitch.
    rows=[]
    pitches={'M3':'0.5','M4':'0.7','M5':'0.8','M6':'1','M8':'1.25','M10':'1.5','M12':'1.75'}
    guide='sources/barati/parametric-part-cad/references/design_defaults.md'
    for n,line in enumerate((B/guide).read_text(encoding='utf8').splitlines(),1):
        if not line.startswith('| M'):continue
        name,a,b,c,d,cb=(v.strip() for v in line.strip('|').split('|'))
        if name not in pitches: continue
        size=name+'-'+pitches[name]
        clearance=h.lookup('clearance',name)
        tap=h.lookup('tap',size,'Soft')
        values=[*clearance['mm'].values(),tap['mm']['Soft']]
        rows.append(dict(key=size,guide_line=n,guide=[a,b,c,d],selected_bd=values,
                         lines=[clearance['line'],tap['line']],same=[Decimal(s)==Decimal(t) for s,t in zip([a,b,c,d],values)]))
    require(len(rows)==len(pitches),'missing comparison')
    report=dict(external=len(files),sdk=len(sdk['files']),local_methods=len(h.METHODS),
                snapshots_identical=sum(x['byte_equal'] for x in differences.values()),table_count=len(differences),
                metric_index={key:len(h.table(key)[2]) for key in h.TABLES},
                comparison=dict(guide=guide,headings=['Fine vs Close','Medium vs Normal','Coarse vs Loose','Tap drill vs Soft (pitch assumed)'],rows=rows))
    if '--upstream' in sys.argv:
        from urllib.request import urlopen
        def fetch(url):
            with urlopen(url,timeout=40) as conn:
                return conn.read()
        wheel=fetch(db['package']['url'])
        require(sha(wheel)==db['package']['digests']['sha256'],'wheel')
        with zipfile.ZipFile(io.BytesIO(wheel)) as z:
            for file,r in differences.items():
                require(sha(z.read('bd_warehouse/data/'+file))==r['wheel_sha256'],file)
                raw=r['git_url'].replace('github.com/','raw.githubusercontent.com/').replace('/blob/','/')
                require(sha(fetch(raw))==r['git_sha256'],raw)
            for name,r in files.items():
                if name.startswith(('sources/barati/','sources/agentcad/')):
                    raw=r['source'].replace('github.com/','raw.githubusercontent.com/').replace('/blob/','/')
                    require(sha(fetch(raw))==r['sha256'],raw)
        print('remote bytes match pinned files')
    return report
if __name__=='__main__':
    report=verify()
    print({k:v for k,v in report.items() if k!='comparison'})
    print('unequal',[(x['key'],x['guide'],x['selected_bd']) for x in report['comparison']['rows'] if not all(x['same'])])
    if '--write' in sys.argv:
        (HERE/'source-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    elif (HERE/'source-audit.json').is_file() and report!=h.read(HERE/'source-audit.json'):
        raise ValueError('baseline changed')
