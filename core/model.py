"""RenderWare exchange. Column major affine matrices, Z up."""
from .gtaLib import dff as r
from .archive import check
from copy import deepcopy
from math import dist,isfinite
I=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
VERSIONS={'SA':0x36003,'VC3':0x34003,'VC5':0x34005}
def flat(rows):return [a for row in rows for a in row]
def groups(seq,n):
    check(len(seq)%n==0)
    return [seq[i:i+n] for i in range(0,len(seq),n)]
def mul(a,b):
    return [sum(a[k*4+i]*b[j*4+k] for k in range(4)) for j in range(4) for i in range(4)]
def inverse(m):
    a=[[m[i+j*4] for j in range(4)]+[int(i==j) for j in range(4)] for i in range(4)]
    for i in range(4):
        p=max(range(i,4),key=lambda j:abs(a[j][i]))
        a[p],a[i]=a[i],a[p]
        check(abs(a[i][i])>1e-10,'Нулевой масштаб')
        a[i]=[x/a[i][i] for x in a[i]]
        for j in range(4):
            if j!=i:a[j]=[x-a[j][i]*y for x,y in zip(a[j],a[i])]
    return [a[i][4+j] for j in range(4) for i in range(4)]
def point(m,p):
    return [m[i]*p[0]+m[i+4]*p[1]+m[i+8]*p[2]+m[i+12] for i in range(3)]
def normal(inv,n):
    z=[sum(n[j]*inv[4*i+j] for j in range(3)) for i in range(3)]
    d=sum(x*x for x in z)**.5 or 1
    return [x/d for x in z]
def transform(f,m):
    check(len(m)==16 and all(map(isfinite,m)))
    f.rotation_matrix=r.Matrix(*(r.Vector(*m[i:i+3]) for i in (0,4,8)))
    f.position=r.Vector(*m[12:15])
def frame(name,parent=-1,m=I):
    f=r.Frame();f.name=name;f.parent=parent;transform(f,m)
    return f
def matrix(f):
    return flat([list(v)+[0] for v in f.rotation_matrix])+list(f.position)+[1]
def world(frames,i):
    seen=set();m=I
    while i!=-1:
        check(i not in seen and 0<=i<len(frames),'Повреждённое дерево Frame')
        seen.add(i);m=mul(matrix(frames[i]),m);i=frames[i].parent
    return m
def new_atomic(frame_id,geom):
    a=r.Atomic();a.frame=frame_id;a.geometry=geom;a.flags=5
    return a
def describe(m):
    s=m.surface_properties
    refl=m.plugins.get('refl')
    return dict(color=list(m.color),tex=m.textures[0].name if m.textures else '',
        spec=s.specular if s else 0,refl=refl[0].intensity if refl else 0)
def apply_material(m,d):
    m.flags=m.flags or 0
    m.color=r.RGBA(*d['color'])
    m.surface_properties=(m.surface_properties or r.GeomSurfPro(1,0,1))._replace(specular=d['spec'])
    if d['tex']:
        if not m.textures:
            x=r.Texture();x.filters=2;x.uv_addressing=17;m.textures=[x]
        m.textures[0].name=d['tex']
    else:m.textures=[]
    m.is_textured=int(bool(m.textures))
    if d['refl'] or 'refl' in m.plugins:
        old=m.plugins.get('refl',[r.ReflMat(1,1,0,0,0)])[0]
        m.plugins['refl']=[old._replace(intensity=d['refl'])]
    return m
def update(g,d,m):
    v=groups(d['v'],3);n=len(v)
    check(0<n<=65535,'Лимит 65 535 вершин на меш')
    check(all(map(isfinite,d['v'])) and len(d['f'])==len(d['ids'])*3 and d['f'] and min(d['f'])>=0 and max(d['f'])<n,'Проверьте треугольники')
    check(0<=min(d['ids']) and max(d['ids'])<len(d['mats']),'Номер материала вне диапазона')
    inv=inverse(m)
    g.vertices=[r.Vector(*point(m,x)) for x in v]
    center=[sum(p[i] for p in g.vertices)/n for i in range(3)]
    g.bounding_sphere=r.Sphere(*center,max(dist(center,x) for x in g.vertices))
    ns=d.get('normals',[])
    check(len(ns) in (0,n*3))
    g.normals=[r.Vector(*normal(inv,x)) for x in groups(ns,3)]
    g.triangles=[r.Triangle(b,a,mid,c) for (a,b,c),mid in zip(groups(d['f'],3),d['ids'])]
    check(len(d['uv'])<=8 and all(len(x)==n*2 for x in d['uv']))
    g.uv_layers=[[r.TexCoords(*p) for p in groups(layer,2)] for layer in d['uv']]
    for k in ('day','night'):
        check(len(d.get(k,[])) in (0,n*4))
    g.prelit_colors=[r.RGBA(*p) for p in groups(d.get('day',[]),4)]
    if d.get('night'):g.extensions['extra_vert_color']=r.ExtraVertColorExtension([r.RGBA(*p) for p in groups(d['night'],4)])
    g.surface_properties=g.surface_properties or r.GeomSurfPro(1,0,1)
    g.materials=[apply_material(g.materials[i] if i<len(g.materials) else r.Material(),mat) for i,mat in enumerate(d['mats'])]
    if 'skin' in g.extensions:check(len(g.extensions['skin'].vertex_bone_weights)==n,'Нельзя менять топологию скина')
    return g
class Model:
    def __init__(self,data=None):
        self.model=r.dff()
        if data:
            self.model.load_memory(data)
            check(self.model.clumps,'В DFF нет Clump')
        else:
            c=r.Clump();c.frame_list=[frame('Root')];self.model.clumps=[c]
        self.c=self.model.clumps[0]
    def view(self):
        frames=[dict(name=f.name or 'Frame '+str(i),parent=f.parent,m=matrix(f),
            bone=f.bone_data.header.id if f.bone_data else None) for i,f in enumerate(self.c.frame_list)]
        for i in range(len(frames)): world(self.c.frame_list,i)
        by_id={f['bone']:i for i,f in enumerate(frames) if f['bone'] is not None}
        table={b.index:by_id.get(b.id) for f in self.c.frame_list if f.bone_data for b in f.bone_data.bones}
        meshes=[]
        for i,a in enumerate(self.c.atomic_list):
            g=self.c.geometry_list[a.geometry]
            if not g.triangles and g.extensions.get('mat_split'):
                g.triangles=list(g.extensions['mat_split'])
            check(not g.native_platform_type and g.vertices and g.triangles,'Требуется ненативный треугольный PC DFF')
            night=g.extensions.get('extra_vert_color')
            sk=g.extensions.get('skin')
            rig=None
            if sk and all(table.get(j) is not None for j in range(sk.num_bones)):
                rig=dict(indices=flat(sk.vertex_bone_indices),weights=flat(sk.vertex_bone_weights),
                    frames=[table[j] for j in range(sk.num_bones)],
                    bind=[flat(x) for x in sk.bone_matrices])
            meshes.append(dict(rig=rig,name=frames[a.frame]['name'],atomic=i,frame=a.frame,
                skin='skin' in g.extensions,v=flat(g.vertices),normals=flat(g.normals),
                f=flat((t.a,t.b,t.c) for t in g.triangles),ids=[t.material for t in g.triangles],
                uv=[flat(l) for l in g.uv_layers],day=flat(g.prelit_colors),
                night=flat(night.colors) if night and night.colors else [],mats=[describe(m) for m in g.materials]))
        return dict(frames=frames,meshes=meshes,clumps=len(self.model.clumps))
    def write(self,scene,version):
        out=deepcopy(self.model);c=out.clumps[0];fs=c.frame_list
        check(len(fs)==len(scene['frames']))
        for f,d in zip(fs,scene['frames']):
            transform(f,d['m']);f.name=d['name'];f.parent=d['parent']
        for i in range(len(fs)):world(fs,i)
        old=list(c.atomic_list);original=list(c.geometry_list)
        c.atomic_list=[];c.geometry_list=[]
        for d in scene['meshes']:
            i=d.get('atomic')
            w=d.get('world')
            tgt=d.get('attach')
            skin=None
            if i is not None:
                a=deepcopy(old[i]);g=deepcopy(original[a.geometry])
                local=mul(inverse(world(fs,a.frame)),w) if w else I
            else:
                g=r.Geometry();a=new_atomic(0,0)
                parent=0;w=w or I
                if tgt:
                    parent=tgt['frame'];bf=fs[parent]
                    check(bf.bone_data,'Выберите кость HAnim')
                    if tgt['mode']=='skin':
                        bone_id=bf.bone_data.header.id
                        candidates=[b.index for f in fs if f.bone_data for b in f.bone_data.bones if b.id==bone_id]
                        check(len(candidates)==1,'Неоднозначная таблица HAnim')
                        idx=candidates[0]
                        hosts=[at for at in old if 'skin' in original[at.geometry].extensions and 0<=idx<original[at.geometry].extensions['skin'].num_bones]
                        check(hosts,'В исходном DFF нет Skin PLG')
                        host=hosts[0];skin=deepcopy(original[host.geometry].extensions['skin'])
                        check(0<=idx<skin.num_bones<=255 and len(skin.bone_matrices)==skin.num_bones,'Неверный индекс кости')
                        n=len(d['v'])//3
                        skin.vertex_bone_indices=[(idx,0,0,0)]*n;skin.vertex_bone_weights=[(1.,0.,0.,0.)]*n
                        g.extensions['skin']=skin
                        a.frame=host.frame
                        # World -> bone-local -> inverse(inverse-bind) -> Skin bind space.
                        bind=flat(skin.bone_matrices[idx])
                        for j in (3,7,11):bind[j]=0
                        bind[15]=1
                        local=mul(inverse(bind),mul(inverse(world(fs,parent)),w))
                if skin is None:
                    offset=mul(inverse(world(fs,parent)),w)
                    a.frame=len(fs);fs.append(frame(d['name'][:31],parent,offset));local=I
            a.geometry=len(c.geometry_list)
            c.geometry_list.append(update(g,d,local));c.atomic_list.append(a)
        check(c.atomic_list,'Сцена пустая')
        data=bytes(out.write_memory(VERSIONS[version]))
        again=Model(data)
        check(len(again.c.atomic_list)==len(c.atomic_list) and len(again.c.frame_list)==len(fs),'Ошибка проверки экспорта')
        return data

