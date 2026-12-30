"""User-supplied API access. Only this module reads the encrypted local settings."""
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlsplit, unquote
import ctypes
from ctypes import wintypes
import hashlib, json, os, re, threading, time, uuid
from datetime import datetime

RELEASE='1.17.0'
PORT=18760
FORMATS=('chat','responses','messages')
DEEPSEEK='deepseek'
MODELS=('deepseek-flash','deepseek-v4-pro')
LOCK=threading.RLock()
# Only these fixed routes may share the official key. Custom endpoints stay bound separately.
OFFICIAL={
    'chat':('/chat/completions','bearer'),
    'responses':('/responses','bearer'),
    'messages':('/anthropic/v1/messages','x-api-key'),
}
_pending_probe=None

def home():
    return Path(os.environ.get('SCA_API_HOME') or (Path(os.environ['LOCALAPPDATA'])/'SCAStudio-API')).resolve()

def path():
    return home()/'settings'/'providers.dat'

class Blob(ctypes.Structure):
    _fields_=[('size',wintypes.DWORD),('data',ctypes.c_void_p)]

def protect(data,write):
    """Use the current Windows identity. Keep both the endpoint binding and key in the same protected blob."""
    if os.name!='nt':
        raise RuntimeError('此版本需要 Windows 的本地凭据保护功能。')
    lib=ctypes.WinDLL('crypt32',use_last_error=True)
    func=lib.CryptProtectData if write else lib.CryptUnprotectData
    ptr=ctypes.POINTER(Blob)
    func.argtypes=[ptr,ctypes.c_void_p,ptr,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ptr]
    func.restype=wintypes.BOOL
    buf=ctypes.create_string_buffer(data)
    src=Blob(len(data),ctypes.addressof(buf))
    out=Blob()
    try:
        if not func(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)):
            raise RuntimeError('Windows 未能保护或读取本机凭据。')
        try:
            return ctypes.string_at(out.data,out.size)
        finally:
            free=ctypes.WinDLL('kernel32').LocalFree
            free.argtypes=[ctypes.c_void_p];free.restype=ctypes.c_void_p
            ctypes.memset(out.data,0,out.size)
            free(out.data)
    finally:
        ctypes.memset(buf,0,len(data))

def require(condition,message):
    if not condition:raise ValueError(message)

def endpoint(base,route):
    guide='请填写 HTTPS 服务地址，或使用本机的 http://127.0.0.1。'
    require(0<len(base)<=400 and 0<len(route)<=400,'请填写服务地址和请求路径。')
    require(route.startswith('/') and not route.startswith('//'),'请求路径应以一个 / 开头。')
    require(all(32<ord(c)<127 and c not in "\\#@" for c in base+route),guide)
    require('?' not in base and ('?' not in route or re.fullmatch(r'[^?]+\?api-version=[A-Za-z0-9._-]+',route)),
            '地址中不应包含密钥或查询参数。版本号可在路径末尾用 ?api-version= 指定。')
    try:
        url=urlsplit(base)
        host=url.hostname or ''
        port=url.port
    except ValueError:
        raise ValueError(guide) from None
    local=host in ('localhost','127.0.0.1','::1')
    require(url.scheme=='https' or (url.scheme=='http' and local),guide)
    require((host=='::1' or re.fullmatch(r'[a-z0-9][a-z0-9.-]*',host)) and port!=0 and not url.netloc.endswith(':'),guide)
    full=url.path.rstrip('/')+route
    require(not any(seg in ('.','..') for seg in unquote(full).split('/')) and '://' not in full,'请检查请求路径。')
    return url,full,local

@dataclass(frozen=True)
class Profile:
    id:str='deepseek'
    name:str='DeepSeek 官方'
    base:str='https://api.deepseek.com'
    path:str='/chat/completions'
    format:str='chat'
    auth:str='bearer'
    model:str=MODELS[0]
    stream:bool=True
    json_mode:bool=True
    limit:int=24576
    key:str=field(default='',repr=False)
    effort:str='low'

    def public(self):
        return dict(id=self.id,name=self.name,base=self.base,path=self.path,format=self.format,
            auth=self.auth,model=self.model,stream=self.stream,json_mode=self.json_mode,limit=self.limit,
            has_key=bool(self.key),suffix=self.key[-4:] if len(self.key)>=12 else '',
            effort=self.effort,configured=bool(self.key) or self.auth=='none',media=self.media_capability())

    def binding(self):
        return self.base,self.path,self.format,self.auth

    def media_capability(self):
        blocked=self.id==DEEPSEEK and self.model=='deepseek-v4-pro'
        return dict(policy='blocked' if blocked else 'allowed_unverified',basis='project_configuration',
                    formats=['png','jpeg','webp'],recognition='unverified',
                    note='当前项目配置禁止该模型携图。' if blocked else '当前配置允许尝试携图；服务端接受和识别能力仍需实测。')

    def check_media(self,images):
        require(not (images and self.media_capability()['policy']=='blocked'),
                '当前项目配置不允许 DeepSeek Pro 携图。请切换允许图片的模型或移除图片；文本连接测试不验证视觉能力。')

    def check(self):
        require(self.key or self.auth=='none','请先在模型设置中填写密钥。')
        return self

def parse(entry,previous=None):
    require(isinstance(entry,dict),'请检查模型配置。')
    def label(k,size=120):
        s=entry.get(k,'')
        require(type(s)==str and len(s.strip())<=size and not any(ord(c)<32 for c in s.strip()),'请检查配置内容的长度和换行。')
        return s.strip()
    token=label('key',4096)
    require(not token or (token.isascii() and re.fullmatch(r'[!-~]+',token)),'密钥含空格或无效字符，请仅粘贴密钥本身。')
    ident=label('id',32)
    require(ident in ('',DEEPSEEK) or re.fullmatch('[0-9a-f]{32}',ident),'找不到此供应商。')
    model=label('model',180)
    require(model and re.fullmatch(r'[a-zA-Z0-9_./:@+-]+',model),'请填写供应商提供的模型 ID。')
    if ident==DEEPSEEK:
        require(model in MODELS,'请重新选择官方模型。')
        # The official profile has no user-controlled network or authentication parameters.
        fmt=label('format') if 'format' in entry else 'chat'
        require(fmt in OFFICIAL,'请选择官方支持的请求格式。')
        route,auth=OFFICIAL[fmt]
        effort=label('effort') if 'effort' in entry else 'low'
        require(effort in ('none','low','high'),'请重新选择思考强度。')
        new=Profile(model=model,format=fmt,path=route,auth=auth,json_mode=fmt!='messages',effort=effort)
    else:
        name=label('name',48)
        require(name and name.casefold() not in ('deepseek 官方','deepseek官方'),'请给自定义供应商起一个便于辨认的名称。')
        base=label('base',400).rstrip('/')
        route=label('path',400)
        fmt=label('format');auth=label('auth')
        require(fmt in FORMATS and auth in ('bearer','x-api-key','api-key','none'),'请选择支持的请求格式和认证方式。')
        url,full,local=endpoint(base,route)
        require(auth!='none' or local,'无密钥模式仅适用于本机服务。')
        require(not token or auth!='none','无认证模式不保存密钥。')
        limit=entry.get('limit',8192)
        require(type(limit)==int and 512<=limit<=262144,'输出上限请填写 512 到 262144 之间的整数。')
        stream=entry.get('stream',True)
        structured=entry.get('json_mode',False)
        require(type(stream)==bool and type(structured)==bool,'请检查流式输出和 JSON 设置。')
        new=Profile(ident or uuid.uuid4().hex,name,base,route,fmt,auth,model,stream,structured and fmt!='messages',limit)
    if previous and not token and previous.key and new.auth!='none':
        require((new.id==previous.id==DEEPSEEK and new.base==previous.base==Profile.base)
                or new.binding()==previous.binding(),'地址、格式或认证方式已变，请重新填写密钥。')
        token=previous.key
    if token and len(token)>=10:
        require(not any(token in v for v in (new.name,new.model,new.base,new.path)),'密钥只能放在密钥输入框。')
    return replace(new,key=token)

@dataclass
class Settings:
    profiles:dict
    active:str=DEEPSEEK
    revision:str='initial'
    notice:str=''
    receipts:dict=field(default_factory=dict)

    def public(self):
        item=self.profiles[self.active].public()
        return dict(active=self.active,revision=self.revision,notice=self.notice,
                    profiles=[dict(p.public(),receipt=self.receipts.get(p.id)) for p in self.profiles.values()],
                    official_formats={k:dict(path=path,auth=auth) for k,(path,auth) in OFFICIAL.items()},model=item['model'],
                    account=item['name'],configured=item['configured'],version=RELEASE)

def read():
    f=path()
    if not f.exists():return Settings({DEEPSEEK:Profile()})
    try:
        raw=json.loads(protect(f.read_bytes(),False))
        require(raw['schema']==1,'版本不符')
        items={p.id:p for p in map(parse,raw['profiles'])}
        require(raw['active'] in items and DEEPSEEK in items,'供应商配置不完整。')
        return Settings(items,raw['active'],raw['revision'],receipts=raw.get('receipts',{}))
    except (ValueError,UnicodeError,KeyError,OSError,RuntimeError,TypeError):
        return Settings({DEEPSEEK:Profile()},revision='unreadable',notice='无法读取本机原配置，请重新设置。保存时会为原文件保留加密副本。')

def write(settings,advance=True):
    f=path()
    if advance:settings.revision=uuid.uuid4().hex
    data=json.dumps(dict(schema=1,active=settings.active,revision=settings.revision,
                      profiles=[vars(p) for p in settings.profiles.values()],receipts=settings.receipts),ensure_ascii=False).encode()
    secured=protect(data,True)
    tmp=f.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    try:
        f.parent.mkdir(parents=True,exist_ok=True)
        if settings.notice and f.exists():
            f.with_suffix('.'+uuid.uuid4().hex+'.bak').write_bytes(f.read_bytes())
        tmp.write_bytes(secured)
        os.replace(tmp,f)
        settings.notice=''
        if advance:
            require(read()==settings,'无法确认新配置已保存。请重新打开模型设置，检查磁盘空间和写入权限。')
    except OSError:
        raise RuntimeError('无法保存到当前 Windows 用户的设置目录，请检查磁盘空间和写入权限。') from None
    finally:
        try:tmp.unlink(missing_ok=True)
        except OSError:pass

def reveal(ident,revision):
    """Private to an explicitly authorized local reveal request. Never part of status or a project."""
    with LOCK:
        cfg=read()
        require(revision==cfg.revision,'设置已更新，请重新打开模型设置。')
        item=cfg.profiles.get(ident)
        require(item and item.key,'没有可显示的已保存密钥。')
        return item.key

def probe_binding(profile):
    # A new custom provider receives its permanent id only when saved.
    data=dict(vars(profile),id=DEEPSEEK if profile.id==DEEPSEEK else '')
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).digest()

def record(profile,purpose,outcome,code=None,started=None):
    """Keep only transport facts for the exact saved configuration. No prompts or response bodies."""
    global _pending_probe
    fact=dict(purpose=purpose,outcome=outcome,http=code,at=datetime.now().isoformat(timespec='seconds'),started=started or time.time())
    try:
        with LOCK:
            cfg=read()
            if purpose=='test':
                _pending_probe=(probe_binding(profile),fact,time.monotonic()+600) if outcome=='ok' else None
            previous=cfg.receipts.get(profile.id,{})
            if previous.get('started')==fact['started'] and previous.get('outcome') in ('stopped','timeout'):
                return previous
            if not cfg.notice and profile==cfg.profiles.get(profile.id) and previous.get('started',0)<=fact['started']:
                cfg.receipts[profile.id]=fact
                write(cfg,advance=False)
    except (OSError,RuntimeError,ValueError):
        # A failed status update must never retry a paid request or discard its response.
        pass
    return fact

def status():
    with LOCK:return read().public()

def selected(revision=None):
    with LOCK:
        cfg=read()
        require(revision is None or cfg.revision==revision,'模型设置已更新。请确认当前供应商后再发送。')
        return cfg.profiles[cfg.active].check()

def configure(action,body):
    """Test returns a private in-memory snapshot. Save/delete return only public metadata."""
    global _pending_probe
    with LOCK:
        settings=read()
        require(settings.revision==body.get('revision'),'设置已更新。请关闭后重新打开模型设置。')
        entry=body.get('profile')
        require(type(entry)==dict and type(entry.get('id'))==str,'未指定供应商。')
        ident=entry['id']
        previous=settings.profiles.get(ident)
        require(previous or ident=='','此供应商已移除，请重新选择。')
        if action=='remove':
            require(previous,'请先选择已保存的供应商。')
            settings.receipts.pop(ident,None)
            _pending_probe=None
            if ident==DEEPSEEK:settings.profiles[ident]=Profile()
            else:del settings.profiles[ident]
            if settings.active==ident:settings.active=DEEPSEEK
        else:
            item=parse(entry,previous).check()
            if action=='test':return item
            require(action=='save','不支持此操作。')
            require(previous or len(settings.profiles)<30,'最多保存 30 个供应商，请先移除不再使用的配置。')
            require(not any(other.name.casefold()==item.name.casefold() and other.id!=item.id for other in settings.profiles.values()),
                    '已有同名配置，请更换名称。')
            if previous!=item:
                settings.receipts.pop(item.id,None)
                if _pending_probe and _pending_probe[2]>=time.monotonic() and _pending_probe[0]==probe_binding(item):
                    settings.receipts[item.id]=_pending_probe[1]
            _pending_probe=None
            settings.profiles[item.id]=item
            settings.active=item.id
        write(settings)
        return settings.public()
