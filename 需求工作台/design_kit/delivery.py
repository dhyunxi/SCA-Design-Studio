"""Portable delivery inventory. No project paths, provider settings or SDK import."""
from copy import deepcopy
import hashlib,io,json,re,zipfile

REV=1
MANIFEST='delivery-manifest.json'
CORE={'model.py','model.step','model.scadpkg','verification.json','design.json','model-reference.json','requirements.txt'}


def names(archive):
    values=archive.namelist()
    if (len(values)!=len(set(values)) or any(not n or '/' in n or '\\' in n or ':' in n or n in ('.','..') for n in values)):
        raise ValueError('交付包含重复或非平铺文件名。')
    return set(values)


def add_manifest(package,saved,reference):
    runtime=saved.get('software') or {}
    sdk=runtime.get('simplecadapi') or (saved.get('report',{}).get('execution') or {}).get('sdk')
    if not isinstance(sdk,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.!+_-]*',sdk):
        raise ValueError('交付版本缺少有效的SimpleCADAPI版本记录。')
    buffer=io.BytesIO(package)
    with zipfile.ZipFile(buffer,'a',compression=zipfile.ZIP_DEFLATED) as archive:
        existing=names(archive)
        if MANIFEST in existing or 'requirements.txt' in existing:raise ValueError('交付清单已存在。')
        archive.writestr('requirements.txt','simplecadapi=='+sdk+'\n')
        inventory={}
        for name in sorted(names(archive)):
            data=archive.read(name)
            role=('source' if name=='model.py' or re.fullmatch(r'unit[0-9]+\.py',name) else
                  'artifact' if name in ('model.step','model.scadpkg') else 'evidence' if name=='verification.json' else 'metadata')
            inventory[name]=dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),role=role)
        manifest=dict(schema_version=REV,model_reference=deepcopy(reference),files=inventory,
                      source_files=[n for n,v in inventory.items() if v['role']=='source'],
                      runtime=dict(simplecadapi=sdk,python=runtime.get('python'),requirements='requirements.txt'),
                      verification=dict(pair=deepcopy(saved.get('report',{}).get('pair')),
                                        required=deepcopy(saved.get('report',{}).get('criteria',{}).get('required')),
                                        scope='Original exported parameters only; changed sources require new geometry checks.'),
                      inventory_scope='All payload files except delivery-manifest.json itself.')
        archive.writestr(MANIFEST,json.dumps(manifest,ensure_ascii=False,indent=2))
    result=buffer.getvalue()
    verify(result,reference)
    return result


def verify(package,reference=None):
    with zipfile.ZipFile(io.BytesIO(package)) as archive:
        members=names(archive)
        if not CORE|{MANIFEST}<=members:raise ValueError('交付包缺少必要文件。')
        manifest=json.loads(archive.read(MANIFEST))
        if manifest.get('schema_version')!=REV or set(manifest.get('files',{}))!=members-{MANIFEST}:
            raise ValueError('交付文件与清单不一致。')
        for name,row in manifest['files'].items():
            data=archive.read(name)
            if row.get('bytes')!=len(data) or row.get('sha256')!=hashlib.sha256(data).hexdigest():
                raise ValueError('交付文件摘要不一致：'+name)
        token=json.loads(archive.read('model-reference.json'))
        if token!=manifest.get('model_reference') or reference is not None and token!=reference:
            raise ValueError('交付模型版本引用不一致。')
        saved=json.loads(archive.read('design.json'))
        if token.get('build')!=saved.get('build') or token.get('step_sha256')!=manifest['files']['model.step']['sha256']:
            raise ValueError('交付版本与STEP不一致。')
        sources=sorted(n for n in members if n=='model.py' or re.fullmatch(r'unit[0-9]+\.py',n))
        if manifest.get('source_files')!=sources:raise ValueError('源码清单不完整。')
        expected={'model.py','model.step','model.scadpkg','verification.json'}|{
            n for n in saved.get('hashes',{}) if re.fullmatch(r'unit[0-9]+\.py',n)}
        for name in expected:
            if name not in manifest['files'] or saved.get('hashes',{}).get(name)!=manifest['files'][name]['sha256']:
                raise ValueError('交付文件与保存版本不一致：'+name)
        sdk=manifest.get('runtime',{}).get('simplecadapi')
        if archive.read('requirements.txt').decode('utf8')!='simplecadapi=='+str(sdk)+'\n':
            raise ValueError('依赖版本与交付清单不一致。')
        return manifest
