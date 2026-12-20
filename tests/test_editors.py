import io,struct,subprocess,json
import pytest
from core.archive import Archive,Dictionary,dds,make_dds
from core.model import *
def tr(x,y,z):
    m=list(I);m[12:15]=[x,y,z];return m
def doll():
    model=Model();c=model.c
    c.frame_list=[frame('Root'),frame('Bip01 Spine1',0,tr(0,0,1.2))]
    for i,f in enumerate(c.frame_list):
        h=r.HAnimPLG();h.header=r.HAnimHeader(256,[0,23][i],2 if not i else 0)
        if not i:h.bones=[r.Bone(0,0,0),r.Bone(23,1,3)]
        f.bone_data=h
    g=update(r.Geometry(),dict(v=[0,0,0,0,1,0,0,0,2],normals=[1,0,0]*3,f=[0,1,2],
        ids=[0],day=[255]*12,night=[200]*12,uv=[[0,0,1,0,0,1]],
        mats=[dict(tex='skin',spec=.1,refl=.2,color=[230,180,100,255])]),I)
    sk=r.SkinPLG();sk.num_bones=2
    sk.vertex_bone_indices=[(0,0,0,0),(0,0,0,0),(1,0,0,0)]
    sk.vertex_bone_weights=[(1.,0.,0.,0.)]*3
    sk.bone_matrices=[groups(I,4),groups(tr(0,0,-1.2),4)]
    g.extensions['skin']=sk
    c.geometry_list=[g];c.atomic_list=[new_atomic(0,0)]
    return model
@pytest.mark.parametrize('mode',['skin','frame'])
@pytest.mark.parametrize('version',['SA','VC3','VC5'])
def test_binding(mode,version):
    m=doll();base=m.write(m.view(),'SA')
    m=Model(base)
    d=json.loads(subprocess.check_output(['node','tests/import.mjs','--json']))
    d['attach']=dict(mode=mode,frame=1)
    d['world']=tr(0,-.27,1.14)
    s=m.view();s['meshes'].append(d)
    out=m.write(s,version)
    assert struct.unpack_from('<I',out,8)[0]=={'SA':0x1803ffff,'VC3':0x1003ffff,'VC5':0x1005ffff}[version]
    read=Model(out)
    c=read.c
    assert len(c.atomic_list)==2 and c.frame_list[1].bone_data.header.id==23
    assert len(read.view()['meshes'][0]['night'])==12
    assert c.frame_list[0].bone_data.bones[1].index==1
    g=c.geometry_list[c.atomic_list[1].geometry]
    assert len(g.triangles)==2 and len(g.uv_layers[0])==6
    p=g.vertices[0]
    if mode=='skin':
        sk=g.extensions['skin']
        assert sk.max_weights_per_vertex==1
        assert all(row==(1.,0.,0.,0.) for row in map(tuple,sk.vertex_bone_weights))
        assert all(row[0]==1 for row in sk.vertex_bone_indices)
        bind=flat(sk.bone_matrices[1]);bind[3]=bind[7]=bind[11]=0;bind[15]=1
        local=point(bind,p)
    else:
        f=c.frame_list[c.atomic_list[1].frame]
        assert f.parent==1
        local=point(matrix(f),p)
    assert point(world(c.frame_list,1),local)==pytest.approx([-.15,-.27,1.14],abs=1e-5)
    rotated=[0,1,0,0,-1,0,0,0,0,0,1,0,.25,0,1.2,1]
    transform(c.frame_list[1],rotated)
    assert point(world(c.frame_list,1),local)==pytest.approx([.52,-.15,1.14],abs=1e-5)
@pytest.mark.parametrize('version',[1,2])
def test_files(version,tmp_path):
    raw=bytes(range(64))
    assert dds(make_dds(4,4,raw))==(4,4,raw)
    txd=Dictionary();txd.set('paint',4,4,raw)
    data=txd.build();img=Archive();img.put('car.txd',data);img.put('box.dff',b'xyz')
    p=tmp_path/'file.img';img.build(p,version)
    assert p.stat().st_size%2048==0
    r=Archive(p,p.with_suffix('.dir'));buf=io.BytesIO();r.extract('car.txd',buf)
    assert Dictionary(buf.getvalue()).read('paint')==(4,4,raw)
    r.put('box.dff',b'new',True);del r.files['car.txd']
    r.build(tmp_path/'edited.img',version)
    assert (tmp_path/'edited.img').read_bytes().endswith(b'new'+bytes(2045))

@pytest.mark.parametrize('four',[b'DXT1',b'DXT3',b'DXT5'])
def test_dds_compressed(four):
    data=bytearray(make_dds(4,4,bytes(64)));data[80:88]=struct.pack('<I',4)+four
    assert len(dds(data)[2])==64

def test_dictionary_and_name_safety():
    for platform in (8,9):
        t=Dictionary();t.platform=platform;t.set('glass',1,1,b'\x01\x02\x03\xfe')
        assert Dictionary(t.build()).read('glass')[2]==b'\x01\x02\x03\xfe'
    for n in ('','../index','C:\\path','name/../../a'):
        with pytest.raises(ValueError):Archive().put(n,b'bad')
