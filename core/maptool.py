import struct,io,math
from .archive import check,Dictionary
from .model import Model
def content(img,key):
    check(img.files[key][3]<=64*1024**2,'Объект слишком большой')
    buf=io.BytesIO();img.extract(key,buf);b=buf.getvalue()
    if key.endswith(('.dff','.txd')):b=b[:12+struct.unpack_from('<I',b,4)[0]]
    return b
def lines(b):
    for s in b.rstrip(b'\0').decode('latin1').splitlines():
        a=s.split('#')[0].strip().lower()
        if a:yield [x.strip() for x in a.split(',')]
def instances(b):
    if b[:4]==b'bnry':
        count=struct.unpack_from('<I',b,4)[0];pos=struct.unpack_from('<I',b,32)[0]
        check(pos>=36 and pos+count*40<=len(b) or not count,'Повреждён binary IPL')
        for xyz in struct.iter_unpack('<7f3i',b[pos:pos+count*40]):
            yield xyz[7],'',list(xyz[:7])
    else:
        on=False
        for a in lines(b):
            if len(a)==1:on=a[0]=='inst';continue
            if not on or len(a)<11:continue
            try:yield int(a[0]),a[1],list(map(float,a[3:10] if len(a)==11 else a[-10:-7]+a[-4:]))
            except ValueError:continue
class Map:
    def __init__(self,img,extra):
        self.img=img;self.groups={};self.tex={};self.skipped=0
        ids={};allfiles=[k for k in img.files if k.endswith(('.ipl','.ide'))]
        def data(ext):
            for k in allfiles:
                if k.endswith(ext):yield content(img,k)
            for p in extra:
                if p.suffix.lower()==ext:
                    check(p.stat().st_size<=32*1024**2)
                    yield p.read_bytes()
        for b in data('.ide'):
            for row in lines(b):
                if len(row)>=3 and row[0].isdigit():ids[int(row[0])]=row[1];self.tex[row[1]]=row[2]
        self.missing=0
        count=0
        for b in data('.ipl'):
            for num,name,tr in instances(b):
                name=(name or ids.get(num,'')).removesuffix('.dff')
                if name+'.dff' not in img.files or not all(math.isfinite(x) for x in tr):
                    self.missing+=1;continue
                count+=1;check(count<=300000,'Слишком много объектов IPL')
                self.groups.setdefault(name,[]).append(tr)
        self.placed=bool(self.groups)
        if not self.placed:self.groups={k[:-4]:[] for k in img.files if k.endswith('.dff')}
        check(self.groups,'Нет DFF в IMG')
    def model(self,name):
        check(name in self.groups)
        view=Model(content(self.img,name+'.dff')).view()
        return dict(view,placements=self.groups[name])
    def dictionary(self,name):
        key=self.tex.get(name,name)+'.txd'
        if key in self.img.files:return Dictionary(content(self.img,key))
