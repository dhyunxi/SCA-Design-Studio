"""Compose only the same SCA constructors that are available to a normal parametric part.
All fastener lengths are measured from the contact datum, positive toward the receiver.
"""
from math import sqrt

def num(x):return str(round(x,7)) if isinstance(x,(float,int)) else str(x)
def tup(seq):return '('+','.join(num(x) for x in seq)+')'
def combine(op,*args):return 'scad.'+op+'_rsolid('+','.join(args)+')'

def translate(base,axis,u,value):
    out=base.copy()
    x=num(value)
    out[axis]=f'({out[axis]})+({x})' if u==1 else f'({out[axis]})-({x})'
    return out

def box(origin,axis,u,z,length,widths):
    """The SDK's box origin is the centre of the lower Z face regardless of extrusion axis."""
    loc=translate(origin,axis,u,f'({z})+({length})/2')
    sizes=widths.copy();sizes[axis]=length
    loc=translate(loc,2,-1,f'({sizes[2]})/2')
    return f'scad.make_box_rsolid({",".join(map(num,sizes))},{tup(loc)})'

def construct(d,parts,existing,item,key,anchor,relative):
    axis=item['axis']
    u=-item['sign'] if item.get('reverse') else item['sign']
    direction=tuple(u if i==axis else 0 for i in range(3))
    h,t=(item['b'],item['a']) if item.get('reverse') else (item['a'],item['b'])
    kind=item['kind']
    origin=['0']*3
    def ref(pos):
        return [relative(anchor[i],pos[i],item['offsets'][0][i]) for i in range(3)]
    zero=ref(origin)
    def feature(name,label,expr):
        while name in existing:name+='x'
        existing.add(name)
        d['features'].append(dict(id=name,label=label[:85],expr=expr))
        return name
    def alter(k,suffix,label,op,tools):
        part=parts[k]
        expr=combine(op,part['body'],*tools)
        part['body']=feature(key+'_'+suffix,part['label']+' · '+label,expr)
    if kind=='key':
        for k,extra,z,length,mode in ((h,0,-.25,item['length']+.25,'union'),(t,item['gap'],-.15,item['length']+.50,'cut')):
            widths=[num(x+2*extra) for x in item['widths']]
            tool=box(ref(parts[k]['position']),axis,u,z,length,widths)
            alter(k,'tongue' if k==h else 'mortise','矩形榫头' if k==h else '盲榫槽',mode,[tool])
        return
    r=item['size'];rc=item['recess'];code=r['code']
    thin=kind in ('flat','flatbolt')
    through=rc.get('through',bool(rc['back']))
    slotted=kind=='slot'
    rivet=kind=='rivet'
    if rivet:code='Ø'+str(r['d'])
    ht='('+item['head_wall']+')';tt='('+item['tail_wall']+')'
    head_pos=ref(parts[h]['position'])
    tail_pos=ref(parts[t]['position'])
    def cyl(p,z,diam,height):
        return f'scad.make_cylinder_rsolid({num(diam/2)},{num(height)},{tup(translate(p,axis,u,z))},{direction})'
    def cone(p,z,large,small):
        return (f'scad.make_cone_rsolid({num(large/2)},{num((large-small)/2)},{num(small/2)},'
                f'{tup(translate(p,axis,u,z))},{direction})')
    def capsule(p,z,diam,height):
        if not slotted:return cyl(p,z,diam,height)
        j=item['slot_axis'];s=item['slot']
        sides=[diam]*3;sides[j]=s*2
        return combine('union',box(p,axis,u,z,height,sides),
            *(cyl(translate(p,j,v,s),z,diam,height) for v in (-1,1)))
    def hexa(z,across,length):
        i,j=(axis+1)%3,(axis+2)%3
        x=across/sqrt(3);y=across/2
        points=[]
        for a,b in ((x,0),(x/2,y),(-x/2,y),(-x,0),(-x/2,-y),(x/2,-y)):
            p=[0,0,0];p[i]=a;p[j]=u*b;p[axis]=f'({z})*{u}'
            points.append(tup(p))
        wire='scad.make_polyline_rwire(['+','.join(points)+'],closed=True)'
        return f'scad.extrude_rsolid(scad.make_face_from_wire_rface({wire},normal={direction}),{direction},{num(length)})'
    clearance=capsule(head_pos,'-'+ht+'-.12',r['hole'],ht+'+.24')
    entrance=cone(head_pos,'-'+ht+'-.12',rc['entrance']+.24,r['hole']-.04) if thin else (
        capsule(head_pos,'-'+ht+'-.12',rc['entrance'],rc['seat']+.12))
    label='90° 沉孔' if thin else '长圆过孔和沉槽' if slotted else '过孔和柱形沉孔'
    if rc.get('exposed'):label='长圆通孔' if slotted else '通孔'
    alter(h,'entry',code+' '+label,'cut',[clearance,entrance] if rc['seat'] else [clearance])
    if through:
        back_tools=[cyl(tail_pos,-.1,r['hole'],tt+'+.2')]
        if rc['back']:back_tools.append(cyl(tail_pos,tt+'-'+num(rc['back']),rc['exit'],rc['back']+.12))
        back_name=(' 铆接沉孔' if rivet else ' 通孔和螺母沉窝') if rc['back'] else ' 通孔'
        alter(t,'outlet',code+back_name,'cut',back_tools)
    else:
        # Nominal cylindrical thread envelope, ending in a smaller, unthreaded pilot.
        alter(t,'tapped',code+' 简化螺纹盲孔和底孔','cut',
            [cyl(tail_pos,-.1,r['d'],tt+'+.1'),cyl(tail_pos,-.1,r['pilot'],tt+'+'+num(.1+item['pilot_extra']))])
    hw=item.setdefault('hardware',{})
    def component(role,k,name,expr,z):
        pid=hw.get(role,key+'_'+role)
        while pid in parts:pid+='x'
        hw[role]=pid
        title=code+' '+name
        body=feature(pid+'_body',title,expr)
        o=dict(id=pid,label=title,position=zero,contact=translate(zero,axis,u,z),parent=k,body=body,
               joint='固定在父件 · '+title+' · 随动',axis='fixed',travel='0')
        parts[pid]=o
        d['components'].append(o)
    def washer(role,k,z):
        expr=combine('cut',cyl(origin,z,r['washer_od'],r['washer']),cyl(origin,z+'-.1',r['washer_id'],r['washer']+.2))
        component(role,k,'平垫圈',expr,z)
    head_bearing='-'+ht+'+'+num(rc['seat'])
    end_bearing=tt+'-'+num(rc['back'])
    if slotted:
        washer('front_washer',h,head_bearing+'-'+num(r['washer']))
        head_bearing+='-'+num(r['washer'])
    if rivet:
        shaft=cyl(origin,head_bearing,r['d'],end_bearing+'-('+head_bearing+')')
        head=cyl(origin,head_bearing+'-'+num(r['d']*.42),r['d']*1.7,r['d']*.42)
        tail=cyl(origin,end_bearing,r['d']*1.7,r['d']*.42)
        component('rivet',h,'双头铆钉（成形态）',combine('union',head,shaft,tail),head_bearing)
        return
    if thin:
        top='-'+ht+'+'+num((rc['entrance']-r['flat'])/2)
        neck='-'+ht+'+'+num((rc['entrance']-r['d'])/2)
        head=cone(origin,top,r['flat'],r['d'])
        driver,depth=r['flat_driver'],r['flat_depth']
    else:
        top=head_bearing+'-'+num(r['height'])
        neck=head_bearing
        head=cyl(origin,top,r['head'],r['height'])
        driver,depth=r['driver'],r['drive_depth']
    end=end_bearing+'+'+num(r['nut']+r['washer']+r['pitch']) if through else tt
    shaft=cyl(origin,neck,r['d'],end+'-('+neck+')')
    # Hex tool uses a top-local coordinate system to keep long formulae out of the six vertices.
    tool=hexa('-.1',driver,depth+.1)
    tool='scad.translate_shape('+tool+','+tup(translate(origin,axis,u,top))+')'
    hardware=combine('cut',combine('union',head,shaft),tool)
    component('bolt' if through else 'screw',hw.get('front_washer',h),('沉头' if thin else '内六角')+
              ('螺栓' if through else '螺钉'),hardware,head_bearing)
    if through:
        washer('washer',t,end_bearing)
        z=end_bearing+'+'+num(r['washer'])
        raw=hexa('0',r['across'],r['nut'])
        ring=combine('cut',raw,cyl(origin,-.1,r['d'],r['nut']+.2))
        component('nut',hw['washer'],'六角螺母','scad.translate_shape('+ring+','+tup(translate(origin,axis,u,z))+')',z)
