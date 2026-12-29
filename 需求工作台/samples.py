"""Built-in, offline proposals using exactly the same build and verification route as a generated one."""
def rule(label,kind,*values):
    return dict(label=label,kind=kind,axis='Z',values=[str(v) for v in values],option='')
def design(title,summary,requirements,params,features,checks,probes):
    return dict(title=title,summary=summary,requirements=requirements,assumptions=[],questions=[],
      parameters=[dict(id=k,label=name,value=v,unit='mm') for k,name,v in params],
      features=[dict(id=k,label=name,expr=expr) for k,name,expr in features],checks=[dict(metric=k,target=v) for k,v in checks.items()],
      probes=probes,strategies=[],updates=[])
def tray():
    d=design('双深度零件托','两个方槽对称移动，左槽深 5，右槽深 8。调整两格中心距时，体积不变。可在设计表里比较不同规格对隔筋和外壁的影响。',
        ['两格关于中心等距排列。','中间隔筋至少 4 mm，每侧外壁至少 3 mm。','左槽深 5 mm，右槽深 8 mm，底部保留 4 mm。'],
        [('width','总长',96),('pitch','两格中心距',42),('slot','方槽边长',32)],
        [('stock','底板','scad.make_box_rsolid(width,52,12)'),
         ('left','左格净空','scad.make_box_rsolid(slot,slot,6,(-pitch/2,0,7))'),
         ('right','右格净空','scad.make_box_rsolid(slot,slot,9,(pitch/2,0,4))'),
         ('tray','移除两个槽','scad.cut_rsolid(stock,left,right)')],
        dict(x='width',y='52',z='12',volume='width*52*12-slot*slot*13'),
        [rule('中间隔筋至少 4 mm','ge','pitch-slot',4),rule('长度方向两侧至少 3 mm','ge','(width-pitch-slot)/2',3),
         rule('前后壁至少 3 mm','ge','(52-slot)/2',3),
         rule('左格取放空间','clear_box','-pitch/2-slot/2','-slot/2',7,'-pitch/2+slot/2','slot/2',12),
         rule('右格取放空间','clear_box','pitch/2-slot/2','-slot/2',4,'pitch/2+slot/2','slot/2',12),
         rule('两格之间保留隔筋','keep_box',-2,-26,0,2,26,12),
         rule('完整底板','keep_box','-width/2',-26,0,'width/2',26,4),
         rule('左格支承面','keep_box','-pitch/2-slot/2','-slot/2',0,'-pitch/2+slot/2','slot/2',7)])
    return d,'窄距, pitch=38\n宽距, pitch=45\n间距不足, pitch=34\n大规格, width=112, pitch=56, slot=38'
def seat():
    d=design('带肩定位座','样件外径变化时，座孔保持单边间隙。底部通孔允许比穿过物更宽，台阶仍需完整。',
       ['外壳直径 36 mm，样件高 7 mm。','一根直径 14 mm 的杆能从中心穿过。','半径 8 mm 起保留完整支承环。'],
       [('diameter','样件外径',22),('bore','底部通孔直径',15),('gap','单侧间隙',.2)],
       [('stock','外圆坯','scad.make_cylinder_rsolid(18,10)'),
        ('pocket','样件座孔','scad.make_cylinder_rsolid(diameter/2+gap,8,(0,0,3))'),
        ('through','轴通道','scad.make_cylinder_rsolid(bore/2,12,(0,0,-1))'),
        ('seat','同轴台阶','scad.cut_rsolid(stock,pocket,through)')],
       dict(x='36',y='36',z='10',volume='math.pi*(18**2*10-(diameter/2+gap)**2*7-(bore/2)**2*3)'),
       [rule('轴可穿过','clear_cylinder',0,0,0,7,10),rule('样件净空','clear_cylinder',0,0,3,'diameter/2+gap',7),
        rule('止口支承','keep_ring',0,0,0,8,'diameter/2+gap',3),rule('孔的外壁','keep_ring',0,0,3,'diameter/2+gap','diameter/2+gap+1',7),
        rule('座孔有足够外壁','le','diameter/2+gap+1',18),rule('单边间隙不可为负','ge','gap',0)])
    return d,'小规格, diameter=20\n大规格, diameter=25\n孔太窄, bore=13\n台阶被削, bore=17'
SAMPLES={'tray':tray,'seat':seat}

# These are explicitly requested, offline examples. They never enter the model
# prompt, method selection, correction policy or a new natural-language task.
OFFLINE=('fittings','joined','armchair','roller','drawer','phone','clip')
def example(key):
    import json
    from pathlib import Path
    entry=json.loads(Path(__file__).with_name('sample_catalog.json').read_text(encoding='utf8'))[key]
    return entry,''
SAMPLES.update({key:(lambda k=key:example(k)) for key in OFFLINE})
