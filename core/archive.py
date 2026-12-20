"""Sector aligned IMG and RenderWare texture dictionary tools."""
import struct,math,io
from pathlib import Path
from base64 import b64encode,b64decode
from .gtaLib.txd import TextureNative
P=struct.pack
U=struct.unpack_from
S=2048
def check(ok,reason='Неверная структура файла'):
    if not ok:raise ValueError(reason)
def name(s,size=23):
    check(s not in ('','.','..') and not any(c in s for c in '\\/:*?"<>|\0') and len(s.encode('ascii'))<=size,'Проверьте имя файла и его длину')
    return s
def blocks(n):return (n+S-1)//S
class Archive:
    def __init__(self,img=None,directory=None):
        self.files={}
        self.v=2
        if img is None:return
        size=img.stat().st_size
        with img.open('rb') as f:
            h=f.read(8)
            if h[:4]==b'VER2':
                count=U('<I',h,4)[0]
                check(count<=min(1000000,size//32))
                data=f.read(32*count)
            else:
                self.v=1
                check(directory and directory.stat().st_size<=32000000,'Выберите вместе IMG и DIR')
                data=directory.read_bytes()
                count=len(data)//32
            check(len(data)==32*count)
            for i in range(count):
                off,n,raw=U('<II24s',data,32*i)
                if self.v==2:n=(n>>16) or (n&65535)
                key=name(raw.split(b'\0')[0].decode('ascii'),24)
                check(off*S+n*S<=size and key.lower() not in self.files,'Повтор имени или повреждение IMG')
                self.files[key.lower()]=(key,img,off*S,n*S)
    def put(self,key,src,replace=False):
        name(key,24)
        check((key.lower() in self.files)==replace,'Проверьте выбор и совпадение имени')
        self.files[key.lower()]=(key,src,0,len(src) if isinstance(src,bytes) else src.stat().st_size)
    def items(self):return dict(version=self.v,files=[[k,n] for k,src,start,n in self.files.values()])
    def extract(self,key,dest):
        k,src,start,n=self.files[key.lower()]
        with (io.BytesIO(src) if isinstance(src,bytes) else src.open('rb')) as f:
            f.seek(start)
            while n:
                buf=f.read(min(n,1024*1024))
                check(buf,'Исходный файл изменён')
                dest.write(buf)
                n-=len(buf)
    def build(self,out,v):
        check(v in (1,2))
        off=blocks(8+32*len(self.files)) if v==2 else 0
        header=bytearray(P('<4sI',b'VER2',len(self.files)) if v==2 else b'')
        for k,src,start,n in self.files.values():
            check(v==1 or blocks(n)<=65535,'Размер записи превышает лимит V2')
            header+=P('<II24s',off,blocks(n),k.encode('ascii'))
            off+=blocks(n)
        paths=[out]
        if v==1:
            paths.append(out.with_suffix('.dir'))
            paths[-1].write_bytes(header)
        with out.open('wb') as f:
            if v==2:f.write(header+bytes(-len(header)%S))
            for k,src,start,n in self.files.values():
                self.extract(k,f)
                f.write(bytes(-n%S))
        return [p.name for p in paths]
VER=0x1803ffff
def chunk(t,data,v=VER):return P('<III',t,len(data),v)+data
def chunks(data):
    pos=0
    while pos<len(data):
        t,n,v=U('<III',data,pos)
        check(pos+12+n<=len(data))
        yield t,data[pos+12:pos+12+n],v
        pos+=12+n
def swap(data):
    a=bytearray(data)
    a[0::4],a[2::4]=a[2::4],a[0::4]
    return bytes(a)
def dimensions(w,h):
    check(0<w<=4096 and 0<h<=4096,'Допускаются текстуры до 4096×4096')
def native(key,w,h,rgba,platform=9,version=VER):
    dimensions(w,h)
    check(len(rgba)==w*h*4)
    raw=P('<I2B2x32s32sIIHH4BI',platform,2,17,name(key,31).encode(),b'',0x500,21 if platform==9 else 1,w,h,32,1,4,1 if platform==9 else 0,len(rgba))
    return chunk(1,raw+swap(rgba),version)+chunk(3,b'',version)
def pixels(data):
    t,raw,v=next(chunks(data))
    check(t==1 and U('<I',raw)[0] in (8,9),'Нужен TXD PC D3D8/9')
    w,h=U('<HH',raw,80)
    dimensions(w,h)
    rgba=TextureNative.from_mem(raw).to_rgba()
    check(rgba and len(rgba)==4*w*h,'Неподдерживаемый растр')
    return w,h,bytes(rgba)
def dds(data):
    check(data[:4]==b'DDS ' and len(data)>=128)
    a=U('<31I',data,4)
    w,h=a[3],a[2]
    dimensions(w,h)
    if a[19]&4:
        four=data[84:88]
        check(four in [b'DXT1',b'DXT3',b'DXT5'],'Нужен DDS DXT1/3/5 или RGBA32')
        n=((w+3)//4)*((h+3)//4)*(8 if four==b'DXT1' else 16)
        check(len(data)>=128+n and w%4==h%4==0,'DXT требует размеры кратные 4')
        raw=P('<I2B2x32s32sIIHH4BI',9,2,17,b'a',b'',0x500,a[20],w,h,16,1,4,9,n)
        return pixels(chunk(1,raw+data[128:128+n]))
    check(a[21]==32 and a[22] in [255,0xff0000] and len(data)>=128+w*h*4)
    pix=bytearray(data[128:128+w*h*4])
    if not a[25]:pix[3::4]=b'\xff'*(w*h)
    return w,h,swap(pix) if a[22]!=255 else pix
def make_dds(w,h,rgba):
    return b'DDS '+P('<31I',124,0x100f,h,w,w*4,0,0,*([0]*11),32,65,0,32,0xff0000,0xff00,0xff,0xff000000,4096,0,0,0,0)+swap(rgba)
def pic(w,h,b):return dict(w=w,h=h,raw=b64encode(b).decode())
class Dictionary:
    def __init__(self,data=None):
        self.entries={}
        self.version=VER;self.device=2;self.platform=9
        self.tail=chunk(3,b'')
        if data is None:return
        t,body,self.version=next(chunks(data))
        check(t==22)
        it=chunks(body)
        t,info,v=next(it)
        check(t==1)
        count,self.device=U('<HH',info)
        self.tail=b''
        for t,b,v in it:
            if t!=21:
                self.tail+=chunk(t,b,v)
                continue
            _,raw,_=next(chunks(b))
            self.platform=U('<I',raw)[0]
            check(self.platform in (8,9),'Поддерживается PC TXD')
            k=name(raw[8:40].split(b'\0')[0].decode('ascii'),32)
            check(k not in self.entries,'Одинаковые имена текстур')
            self.entries[k]=(b,v)
        check(count==len(self.entries))
    def set(self,key,w,h,raw):
        self.entries[key]=(native(key,w,h,raw,self.platform,self.version),self.version)
    def read(self,key):return pixels(self.entries[key][0])
    def build(self):
        return chunk(22,chunk(1,P('<HH',len(self.entries),self.device),self.version)+
          b''.join(chunk(21,b,v) for b,v in self.entries.values())+self.tail,self.version)

