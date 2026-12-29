"""Small, versioned metric presets. The source of each number is independent of the LLM.
No geometry kernel here. The same data feeds the agent, the worker and the saved design.
"""
import hashlib,json,math,re
from functools import lru_cache
from pathlib import Path
from . import handbook

RAW=(Path(__file__).parent/'connections'/'metric.json').read_bytes()
CATALOG=json.loads(RAW)
PIN=hashlib.sha256(RAW).hexdigest()[:16]
ROWS={r[0]:dict(zip(CATALOG['fields'],r,strict=True)) for r in CATALOG['rows']}
GAUGES=tuple(ROWS)
HARDWARE={'cap','flat','bolt','slot','rivet','flatbolt'}
NAMES={'cap':'内六角螺钉','flat':'沉头螺钉','bolt':'螺栓和螺母','flatbolt':'沉头螺栓和螺母','slot':'长圆孔和螺栓',
       'rivet':'铆接','key':'方榫与榫槽','pegs':'圆榫与定位孔','screw':'螺钉'}
PATTERNS={
    'slot':r'长圆孔|腰[形型]孔|长条孔|调节长孔|滑槽螺栓|slotted hole',
    'rivet':r'铆接|铆钉|rivet',
    'flat':r'沉头(?!座)|平头螺|埋头螺|锥形沉孔|锥沉孔|counters[ui]nk|flat.head',
    'bolt':r'螺栓|螺母|螺帽|通栓|对穿螺|贯穿螺|穿透螺|through.bolt|\bbolt\b|\bnut\b',
    'cap':r'圆柱头|杯头|柱形沉孔|柱沉孔|圆柱沉孔|内六角|counterbore|socket.head',
    'key':r'方榫|扁榫|直榫|矩形榫|榫槽|榫卯|mortise|tenon',
    'pegs':r'圆榫|木榫|圆柱榫|圆木销|dowel',
    'screw':r'螺钉|螺丝|拧入|攻丝|攻牙|螺纹连接|螺纹孔|screw',
}
NEG=r'(?:不要|不用|别|不需要|禁止|无需|没有|不加|去掉|取消|免|无|不使用|不采用|不)(?:加|做|用|采用|使用|任何|装)?\s*(?:[mM]\s*\d+\s*的?\s*)?$'
def intents(text):
    found=[]
    for k,pat in PATTERNS.items():
        if any(not re.search(NEG,text[:m.start()]) for m in re.finditer(pat,text,re.I)):found.append(k)
    if 'flat' in found and 'bolt' in found and re.search(r'沉头螺栓|沉头.{0,9}螺母|flat.head bolt',text,re.I):return ['flatbolt']
    if 'slot' in found and 'bolt' in found:found.remove('bolt')
    if 'bolt' in found and 'cap' in found:found.remove('cap')
    if len(found)>1 and 'screw' in found:found.remove('screw')
    if len(found)>1 and 'flat' in found and 'cap' in found and '内六角' in text:found.remove('cap')
    return found

@lru_cache(None)
def size(d,fit='Normal'):
    if d not in ROWS or fit not in ('Normal','Close','Loose'):raise ValueError('未收录这个紧固件规格。')
    entry=ROWS[d]
    ref=handbook.lookup('clearance','M'+str(d),fit)
    if ref['state']!='reference':raise ValueError('找不到匹配的过孔尺寸，未替换规格。')
    hole=float(ref['mm'][fit])
    if not (entry['pilot']<d<hole<entry['head']<entry['bore'] and
            entry['height']<entry['bore_depth'] and d<entry['washer_id']<entry['washer_od'] and
            hole<entry['flat']<entry['sink']):raise ValueError('紧固件尺寸表的关系不成立。')
    return dict(entry,hole=hole,fit=fit,code='M'+str(d),version=CATALOG['revision'],source=PIN,
                holes_source=ref['sha256'][:16])

def gauges(text):
    return list(dict.fromkeys(handbook.threads(text)))

def requested(text):
    types=intents(text)
    keys=gauges(re.sub(r'(?:不要|不装|禁止|不需要|无需|不用|别用|不使用|取消|去掉)\s*[mM]\s*\d+(?:[×xX*-]\d+(?:\.\d+)?)?', '',text))
    reply={}
    if len(types)==1:reply['kind']=types[0]
    if len(keys)==1:reply['metric']=keys[0]
    # Count fasteners only, never "two plates", six holes or the 6 in M6.
    counts=[]
    for m in re.finditer(r'(?<![mM.\d])([一两二三四五六七八九十]|[1-9]\d?)\s*(?:颗|个|枚|组|套|根|只|处)\s*(?:(?:[mM]\s*\d+\s*的?|贯穿|圆柱头|内六角|沉头|六角|固定|连接|平头)\s*){0,4}(?:螺栓|通栓|螺钉|螺丝|铆钉)',text):
        if re.search(NEG,text[:m.start()]):continue
        counts.append(int(m[1]) if m[1].isdigit() else '一二三四五六七八九十'.index(m[1].replace('两','二'))+1)
    if re.search('四角.{0,15}(?:螺栓|通栓|螺钉|螺丝|铆钉)',text):counts=[4]
    if len(counts)==1:reply['count']=counts[0]
    if re.search('(?:不得|不许|不|不要|不能|不可|不允许)(?:有|让)?(?:头部)?(?:外露|突出|凸出|露出)',text):reply['flush']=True
    elif re.search('外露|不(?:要|做|用|需要)?沉(?:入|头|孔)|平面通孔|普通通孔',text):reply['proud']=True
    elif re.search('沉孔|齐平|平齐|内藏',text):reply['flush']=True
    if re.search('较紧|紧系列|精装配|小间隙|close fit',text,re.I):reply['fit']='Close'
    if re.search('较宽|宽松|松系列|大间隙|loose fit',text,re.I):reply['fit']='Loose'
    if re.search('不用螺母|不要螺母|背面不可达|盲装|单侧安装|单面安装|只能从一侧',text):reply['one_side']=True
    if re.search('不用螺丝|不要螺丝|不[用要]螺[栓钉]|免螺[丝钉]|不用五金|不要五金|不加五金|无五金|不增加零件',text):reply['integral']=True
    return reply

def decode(key):
    n,_,p=key[1:].partition('-')
    d=int(n) if n.isdigit() else 0
    if d in ROWS and p and float(p)>3:
        raise ValueError('请把直径和长度分开写，例如 M'+str(d)+'。当前长度按两件实际厚度计算，不自动匹配成品长度。')
    if d not in ROWS or p and float(p)!=ROWS[d]['pitch']:
        raise ValueError('当前连接库不支持 '+key+'。支持 M3、M4、M5、M6、M8、M10 粗牙，未替换成其他规格。')
    return d

def guide(text):
    """Keep the complete table local. Only explicitly named sizes go into the model context."""
    rows=[]
    for key in gauges(text)[:4]:
        try:d=decode(key)
        except ValueError:
            rows.append(dict(request=key,state='outside_catalog'));continue
        r=size(d,requested(text).get('fit','Normal'))
        rows.append(dict(request=key,series='公制粗牙参考 · mm',pitch=r['pitch'],clearance=r['hole'],
            tap_drill=r['pilot'],counterbore=[r['bore'],r['bore_depth']],countersink90=r['sink'],
            nut_across=r['across'],nut_height=r['nut'],washer=[r['washer_id'],r['washer_od'],r['washer']]))
    return dict(revision=CATALOG['revision'],source=PIN,rows=rows)

def choices(spec,width):
    if spec.get('metric'):return [decode(spec['metric'])]
    # Size preference is a layout heuristic, not a load calculation. Try smaller if walls are thin.
    goal=min(10,max(3,width/5.8))
    top=min(GAUGES,key=lambda d:abs(d-goal))
    return [d for d in reversed(GAUGES) if d<=top]

def seats(kind,r,proud=False):
    """Axial seating offsets from both outer faces. Keep the design envelope unchanged."""
    d=r['d']
    if kind in ('flat','flatbolt'):
        # Both radii taper at 45 degrees. The physical head bears against the cone.
        entrance=r['sink'];head_room=(entrance-r['hole'])/2
    elif kind=='slot':
        entrance=r['washer_od']+max(.6,d*.12)
        head_room=r['bore_depth']+r['washer']
    elif kind=='rivet':
        entrance=round(1.85*d,4);head_room=round(.42*d+.12,4)
    else:
        entrance=r['bore'];head_room=r['bore_depth']
    if kind in ('bolt','flatbolt','slot'):
        # A round service recess must fit the corners of a hex nut as well as the washer.
        exit_d=round(max(r['across']/math.cos(math.pi/6),r['washer_od'])+max(1.,.4*d),4)
        tail_room=round(r['nut']+r['washer']+r['pitch']+.2,4)
    elif kind=='rivet':
        exit_d=entrance;tail_room=head_room
    else:
        exit_d=d;tail_room=0.
    exposed=proud and kind not in ('flat','flatbolt')
    through=bool(tail_room)
    return dict(entrance=entrance,seat=0. if exposed else round(head_room,5),exit=exit_d,back=0. if proud else tail_room,
        through=through,exposed=exposed,outer_nut=through and proud)

def installation_notes(links,names):
    rows=[p for p in links if p.get('hardware')]
    if not rows:return []
    notes=['','## 接头、孔型与紧固件','','尺寸单位为 mm。每行对应一个已核对的部位。Ø 表示直径，圆沉孔按直径 × 深度记录。长圆孔与长圆沉槽按宽 × 总长记录。','',
           '| 部位（入口侧 → 接收侧） | 数量与规格 | 入口 | 接收侧 |',
           '|---|---|---|---|']
    def label(k):return names[k].replace('|','/').replace('\n',' ')
    for q in rows:
        part=label(q['entry'])+' → '+label(q['receiver'])
        desc=str(q['count'])+' 组 '+q['metric']+' '+NAMES[q['kind']]
        if q.get('pitch_mm'):desc+=f"（螺距 {q['pitch_mm']:g}，长度 {q['length_mm']:g}）"
        first=f"过孔 Ø{q['hole_mm']:g}"
        if q.get('slot_mm'):first=f"长圆孔 {q['hole_mm']:g} × {q['slot_mm']:g}"
        if q.get('slot_mm') and q.get('seat_mm'):
            span=q['recess_mm']+q['slot_mm']-q['hole_mm']
            first+=f"，{q['slot_axis']} 向长圆沉槽 {q['recess_mm']:g} × {span:g}，深 {q['seat_mm']:g}"
        elif q.get('seat_mm'):first+=f"，{q['entrance']} Ø{q['recess_mm']:g} × {q['seat_mm']:g}"
        else:first+='，头部外露'
        if q.get('pilot_mm'):
            last=f"简化螺纹 {q['metric']}，底孔 Ø{q['pilot_mm']:g}，总深 {q['bore_depth_mm']:g}"
        elif q.get('nut_mm'):
            last=f"通孔 Ø{q['hole_mm']:g}，平垫 Ø{q['washer_mm']:g}，螺母对边 {q['nut_mm']:g}"
            if q['hardware'].get('front_washer'):first+=f"，平垫 Ø{q['washer_mm']:g}"
            if q.get('exit_depth_mm'):last+=f"，沉窝 Ø{q['exit_mm']:g} × {q['exit_depth_mm']:g}"
        else:last=f"通孔 Ø{q['hole_mm']:g}，铆钉按成形状态建模"
        if q.get('install_before'):
            last+='。先装此处的螺钉，再装'+'、'.join(label(k) for k in q['install_before'])
        notes.append(f'| {part} | {desc} | {first} | {last} |')
    notes+=['','螺纹按公称包络简化，攻丝底孔只保留在盲孔末段。长度按模型实际几何算，沉头从头顶计，其余从头下计。此表用于查看几何配合，不作采购和承载依据。']
    return notes
