"""Read mobile TexDB indexes lazily. Original data is never overwritten."""
import re,struct,base64
from .archive import check,dimensions,pic
formats={0x83f0:'Bc1',0x83f1:'Bc1',0x83f2:'Bc2',0x83f3:'Bc3',0x8d64:'Etc1',0x9274:'Etc2',0x9278:'Etc2A8',
         0x8c00:'Pvrtc',0x8c01:'Pvrtc2',0x8c02:'Pvrtc',0x8c03:'Pvrtc2',0x1401:'rgba',0x8363:'565',0x8033:'4444',0x8034:'5551'}
def unpack(data,n,marker,unit):
    if not marker:
        check(len(data)>=n,'Обрезанные пиксели')
        return data[:n]
    buf=bytearray();i=0
    while len(buf)<n and i<len(data):
        count=1
        if data[i]==marker:
            check(i+2<=len(data))
            count=data[i+1];i+=2
        check(count and i+unit<=len(data),'Ошибка RLE')
        buf+=data[i:i+unit]*count;i+=unit
    check(len(buf)>=n,'Недостаточно данных RLE')
    return buf[:n]
def image(w,h,code,payload,marker=0):
    dimensions(w,h)
    check(code in formats,f'Код 0x{code:X} пока не поддерживается')
    fmt=formats[code]
    unit=4
    if fmt in ('rgba','565','4444','5551'):n=w*h*(4 if fmt=='rgba' else 2)
    elif fmt.startswith('Pvrtc'):
        check(not w&(w-1) and not h&(h-1),'PVRTC требует степени двойки')
        two=fmt=='Pvrtc2';unit=8;n=max(w,16 if two else 8)*max(h,8)//(4 if two else 2)
    else:
        unit=16 if fmt in ('Bc2','Bc3','Etc2A8') else 8
        n=((w+3)//4)*((h+3)//4)*unit
    data=unpack(payload,n,marker,unit)
    if fmt=='rgba':return pic(w,h,data)
    if unit==4:
        bits={'565':(5,6,5,0),'4444':(4,4,4,4),'5551':(5,5,5,1)}[fmt]
        out=bytearray()
        for (v,) in struct.iter_unpack('<H',data):
            shift=16
            for size in bits:
                shift-=size;mask=(1<<size)-1
                out.append(((v>>shift)&mask)*255//mask if size else 255)
        return pic(w,h,out)
    return dict(pic(w,h,data),codec=fmt)
class Mobile:
    def __init__(self,files):
        self.items={};names=[];aliases={}
        def one(ext):
            a=[p for p in files if p.suffix.lower() in ext]
            check(len(a)<=1,'Откройте один комплект TexDB за раз')
            return a[0] if a else None
        txt=one(['.txt']);toc=one(['.toc']);p=one(['.dat','.dxt','.etc','.unc','.pvr']) or one(['.tmb'])
        if txt:
            check(txt.stat().st_size<32*1024**2)
            for line in txt.read_text('utf-8-sig',errors='replace').splitlines():
                k=re.match(r'\s*"([^"]+)"',line)
                if not k:continue
                names.append(k[1])
                a=re.search(r'affiliate=([^"\s]+)',line)
                if a:aliases[k[1]]=a[1]
        offsets=[]
        if toc and (not p or p.suffix.lower()!='.tmb'):
            check(toc.stat().st_size<=4000004)
            offsets=[v[0] for v in struct.iter_unpack('<I',toc.read_bytes())]
            if offsets and (not p or offsets[0]==p.stat().st_size):offsets.pop(0)
        self.path=p
        if not p:
            for i in range(max(len(names),len(offsets))):
                self.items[names[i] if i<len(names) else str(i)]=offsets[i] if i<len(offsets) else None
        else:
            size=p.stat().st_size
            with p.open('rb') as f:
                magic=f.read(4)
                if magic in (b'DDS ',b'PVR\x03',b'PKM '):
                    self.items[re.sub(r'^[0-9a-f]{12}_','',p.stem)]=magic
                elif offsets:
                    for i,pos in enumerate(offsets):
                        if pos!=0xffffffff:
                            check(pos+16<=size,'TOC не совпадает с DAT')
                            self.items[names[i] if i<len(names) else f'tex_{i}']=pos
                else:
                    names=[k for k in names if k not in aliases]
                    pos=0
                    while pos+16<=size:
                        f.seek(pos);code,w,h,n=struct.unpack('<IHHI',f.read(12))
                        check(w and h and n>=4 and pos+12+n<=size and len(self.items)<1000000,'Нужен заголовок TexDB, DDS, PKM или PVR v3')
                        i=len(self.items);self.items[names[i] if i<len(names) else f'tex_{i}']=pos
                        pos+=12+n
            for k,v in aliases.items():
                if v in self.items:self.items[k]=self.items[v]
        check(self.items,'Нет записей в индексе')
    def read(self,k):
        pos=self.items[k]
        check(self.path,'Только индекс. Добавьте DAT или TMB. Смещение: '+str(pos))
        with self.path.open('rb') as f:
            if isinstance(pos,bytes):
                check(self.path.stat().st_size<=96*1024**2)
                d=f.read()
                if pos==b'DDS ':
                    from .archive import dds
                    return pic(*dds(d))
                if pos==b'PKM ':
                    typ,_,_,w,h=struct.unpack_from('>5H',d,6)
                    return image(w,h,{0:0x8d64,1:0x9274,3:0x9278}.get(typ,0),d[16:])
                fmt=struct.unpack_from('<Q',d,8)[0];h,w=struct.unpack_from('<II',d,24)
                return image(w,h,{0:0x8c01,1:0x8c03,2:0x8c00,3:0x8c02,6:0x8d64,7:0x83f0,11:0x83f3}.get(fmt,0),d[52+struct.unpack_from('<I',d,48)[0]:])
            f.seek(pos);flags,w,h,n,marker=struct.unpack('<IHHII',f.read(16))
            check(4<=n<=96*1024**2)
            return image(w,h&32767,flags>>16,f.read(n-4),marker)
