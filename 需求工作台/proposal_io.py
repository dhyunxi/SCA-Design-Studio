"""Allow only public proposal fields into the live preview. Validate the final JSON before use."""
import json,math,re
from json.decoder import scanstring

class PublicPreview:
    """Read top-level fields only, even when a JSON string or escape is split across deltas."""
    sections={'requirements':'requirements','assumptions':'assumptions','questions':'questions',
              'parameters':'parameters','features':'features','probes':'probes','checks':'checks','strategies':'strategies'}
    def __init__(self):
        self.raw='';self.fields={};self.offset=0;self.decode=json.JSONDecoder().raw_decode
        self.opened=False
    def partial(self,s,first):
        # Return only a valid prefix. Wait for a split escape/surrogate rather than printing it.
        if s[first:first+1]!='"':return
        tail=s[first:]
        try:return self.decode(tail)[0]
        except ValueError:pass
        for cut in range(7):
            try:
                chunk=tail[:len(tail)-cut]+'"'
                val,end=self.decode(chunk)
                if end==len(chunk) and isinstance(val,str):
                    return val.encode('utf-8','ignore').decode('utf-8')
            except ValueError:pass
    def feed(self,chunk):
        if len(self.raw)>1500000:raise ValueError('本轮提案过长，请缩小任务范围。')
        self.raw+=chunk
        s=self.raw;n=len(s)
        def skip(i):
            while i<n and s[i].isspace():i+=1
            return i
        if not self.opened:
            first=skip(0)
            if first>=n or s[first]!='{':return dict(self.fields)
            self.opened=True;self.offset=first+1
        while self.offset<n:
            i=skip(self.offset)
            if i<n and s[i]==',':i=skip(i+1)
            if i>=n or s[i]!='"':break
            try:
                key,i=scanstring(s,i+1,True);i=skip(i)
                if i>=n or s[i]!=':':break
                i=skip(i+1)
                if i>=n:break
            except (ValueError,IndexError):break
            try:value,end=self.decode(s,i)
            except ValueError:
                if key in ('summary','title'):
                    part=self.partial(s,i)
                    if part:self.fields[key]=part[:1800 if key=='summary' else 110]
                elif key in self.sections and s[i]=='[':
                    j=skip(i+1);total=0
                    while j<n and total<256:
                        try:_,end=self.decode(s,j)
                        except ValueError:break
                        total+=1;j=skip(end)
                        if j>=n or s[j]!=',':break
                        j=skip(j+1)
                    self.fields[key]=total
                break
            if key in ('summary','title') and isinstance(value,str):
                self.fields[key]=value[:1800 if key=='summary' else 110]
            if key in self.sections and isinstance(value,list):self.fields[key]=len(value)
            self.offset=end
        return dict(self.fields)

def notify(watch,phase,**details):
    sink=getattr(watch,'announce',None)
    if sink:sink(phase,**details)

class ResponseError(ValueError):
    def __init__(self,note,usage=None):
        super().__init__(note)
        self.usage=usage or {}

def schema_hint(node):
    kind=node['type']
    if kind=='object':return {k:schema_hint(v) for k,v in node['properties'].items()}
    if kind=='array':return [schema_hint(node['items'])]
    if node.get('enum'):return ' | '.join(node['enum'])
    return {'string':'文本','number':0,'boolean':False}[kind]

def decode(raw,schema):
    try:
        def unique(pairs):
            obj={}
            for k,v in pairs:
                if k in obj:raise ResponseError('有重复字段 '+k[:30])
                obj[k]=v
            return obj
        root=json.loads(raw,object_pairs_hook=unique)
    except (json.JSONDecodeError,RecursionError):
        raise ResponseError('未收到完整的 JSON 提案。') from None
    changes=[]
    def validate(value,node,path='',parent=''):
        kind=node['type']
        if kind=='object':
            if type(value)!=dict:raise ResponseError(path+' 应为对象。')
            allowed=node['properties']
            extra=value.keys()-allowed.keys()
            # Some providers echo the read-only measurement map sent with a
            # part request. Discard it. Only fresh kernel measurements enter
            # the next group or its acceptance checks.
            if (not path and extra and set(allowed)-{'work'}=={'summary','read','features','parameters','components','probes'}):
                # These fields describe *inputs* to a segment. None constitutes
                # a proposed operation, acceptance result or writable state.
                echoed=extra.intersection({'local_bounds_mm','needed_features','available_ids','read_back','relevant_manuals','capacity'})
                extra.difference_update(echoed)
                changes.extend('ignored '+key for key in sorted(echoed))
            if extra:raise ResponseError(path+' 包含未知字段 '+str(sorted(extra)[0])[:60])
            record={}
            for key,contract in allowed.items():
                if key in value:v=value[key]
                elif not path and key in ('assumptions','strategies','updates','probes','clarifications','mounts','tools','bindings','work','extents','additions','reuse','read','function_notes','function_updates'):
                    v=[];changes.append(key)
                elif parent=='parameters' and key in ('trial_range','area','evidence'):
                    v=[] if key=='trial_range' else '';changes.append(path+'.'+key)
                elif parent=='probes' and key=='subject':
                    v='';changes.append(path+'.'+key)
                elif parent=='features' and key=='after':
                    v='';changes.append(path+'.'+key)
                elif parent=='mounts' and key in ('axis','travel'):
                    v='keep' if key=='axis' else '';changes.append(path+'.'+key)
                elif parent=='components' and key=='rotation_axis':
                    v='none';changes.append(path+'.'+key)
                elif parent=='probes' and key=='option':
                    v='';changes.append(path+'.'+key)
                else:raise ResponseError(path+' 缺少字段 '+key)
                record[key]=validate(v,contract,path+'.'+key,key)
            return record
        if kind=='array':
            if type(value)!=list or len(value)>250:raise ResponseError(path+' 需要一个长度合适的列表。')
            return [validate(v,node['items'],path+'['+str(i)+']',parent) for i,v in enumerate(value)]
        if kind=='string':
            if type(value) in (int,float) and math.isfinite(value) and parent in ('travel','contact','position','target','values'):
                changes.append(path);value=str(value)
            if type(value)!=str or len(value)>16000:raise ResponseError(path+' 需要简短文本。')
            if node.get('enum') and value not in node['enum']:raise ResponseError(path+' 不在支持的范围内。')
        if kind=='number':
            if type(value)==str and re.fullmatch(r'-?(?:\d+|\d*\.\d+)',value.strip()):
                changes.append(path);value=float(value)
            if type(value) not in (float,int) or not math.isfinite(value):raise ResponseError(path+' 需要有限数值。')
        if kind=='boolean' and type(value)!=bool:raise ResponseError(path+' 需要 true 或 false。')
        return value
    return validate(root,schema),changes
