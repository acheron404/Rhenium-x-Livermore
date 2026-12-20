from core.mobile import Mobile
from core.maptool import Map,instances
from core.archive import Archive
from test_editors import doll
import struct,base64,pytest
def record(code,data,marker=0):
    return struct.pack('<IHHII',code<<16,8,8,len(data)+4,marker)+data
def samples(path):
    b=record(0x83f0,bytes([0,248,0,0,0,0,0,0])*4)+record(0x8d64,bytes(32))+record(0x8c02,bytes(32))+record(0x1401,bytes([200,64,255,0,0,255]),200)
    (path/'db.txt').write_text('cat=0\n"skin" width=8\n"etc"\n"pv"\n"raw"')
    (path/'db.dxt.toc').write_bytes(struct.pack('<5I',len(b),0,48,96,144))
    (path/'db.dxt.dat').write_bytes(b)
    a=Archive();m=doll();a.put('player.dff',m.write(m.view(),'SA'))
    a.put('map.ipl',b'inst\n1, player, 0, 2, 3, 4, 0, 0, 0, 1, -1\nend')
    a.build(path/'map.img',2)
def test_db(tmp_path):
    samples(tmp_path)
    m=Mobile(list(tmp_path.glob('db*')))
    assert list(m.items)==['skin','etc','pv','raw']
    assert base64.b64decode(m.read('raw')['raw'])==bytes([255,0,0,255])*64
    assert m.read('pv')['codec']=='Pvrtc'
    assert m.read('etc')['codec']=='Etc1'
    assert m.read('skin')['codec']=='Bc1'
    for ext in ('tmb','unc','dxt','etc','pvr'):
        p=tmp_path/('a.'+ext);p.write_bytes(record(0x1401,bytes(256)))
        assert Mobile([p]).read('tex_0')['w']==8
    for ext in ('txt','dxt.toc'):
        m=Mobile([tmp_path/('db.'+ext)]);assert len(m.items)==4
        with pytest.raises(ValueError):m.read(next(iter(m.items)))
def test_map(tmp_path):
    samples(tmp_path);a=Archive(tmp_path/'map.img')
    m=Map(a,[]);assert m.model('player')['placements'][0][:3]==[2,3,4]
    del a.files['map.ipl'];assert not Map(a,[]).placed
    a.put('a.ipl',struct.pack('<4sI24xI40x7f3i',b'bnry',1,76,4,5,6,0,0,0,1,22,0,-1))
    a.put('a.ide',b'objs\n22, player, player, 1, 100, 0\nend')
    assert Map(a,[]).model('player')['placements'][0][:3]==[4,5,6]
