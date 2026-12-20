import base64,hashlib,json,os,time,io,threading
from pathlib import Path
from .archive import Archive,Dictionary,check,pic,dds,make_dds
from .model import Model
BASE='https://158.180.41.136/license-api/v1/'
def sha(s):return hashlib.sha256(s.encode()).hexdigest()
def decode(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def dump(x):return json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))
def windows_post(path,body):
    import urllib.request,urllib.error
    class Strict(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    try:
        req=urllib.request.Request(BASE+path,body.encode(),{'Content-Type':'application/json'})
        with urllib.request.build_opener(Strict).open(req,timeout=7) as r:return r.status,r.read(32768).decode()
    except urllib.error.HTTPError as e:return e.code,e.read(32768).decode()
    except OSError:return 0,''
class License:
    def __init__(self,app,device,pub,home,host=None):
        self.app=app;self.device=device;self.pub=pub;self.host=host
        self.cache=Path(home)/'grant.json'
        self.clock=0
    def check(self,tok):
        try:
            message=decode(tok['payload'])
            if self.host is not None:
                if not self.host.verifySig(self.pub,tok['payload'],tok['signature']):raise ValueError()
            else:
                from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
                Ed25519PublicKey.from_public_bytes(base64.b64decode(self.pub)).verify(decode(tok['signature']),message)
            d=json.loads(message)
            if not (d['scope'] in ('ALL',self.app.upper()) and d['app']==self.app and d['sid']==sha(tok['session']) and
                d['device_hash']==sha(self.device) and len(d['nonce'])>=16):raise ValueError()
        except Exception:raise PermissionError('Не удалось проверить подпись или устройство')
        now=int(time.time())
        if now+120<max(self.clock,d['issued_at'],tok.get('last',0)):raise PermissionError('Проверьте часы устройства')
        if now>=min(d['offline_until'],d['issued_at']+604800,d['expires_at'] or float('inf')):
            raise PermissionError('Срок офлайн-доступа истёк. Нужен интернет')
        self.clock=max(self.clock,now)
        return d
    def write(self,t):
        temp=self.cache.with_suffix('.tmp')
        temp.write_text(dump(dict(t,last=self.clock)),encoding='utf8')
        os.replace(temp,self.cache)
    def read(self):
        try:return json.loads(self.cache.read_text(encoding='utf8'))
        except (OSError,ValueError):raise PermissionError('Введите лицензионный ключ')
    def require(self):
        t=self.read();d=self.check(t)
        if self.clock>t.get('last',0)+60:self.write(t)
        return d
    def sync(self,key=None):
        body=dict(app=self.app,device_id=self.device,app_version='1.0')
        if key:body['key']=key.strip()
        else:body['session']=self.read()['session']
        path='activate' if key else 'verify'
        if self.host is None:code,raw=windows_post(path,dump(body))
        else:
            answer=str(self.host.post(path,dump(body)))
            code,raw=answer.split('\n',1);code=int(code)
        if code==0 or code>=500:
            if key:raise PermissionError('Нет соединения с сервером лицензий')
            return dict(self.require(),offline=True)
        if code!=200:
            if not key and code in (401,403):self.cache.unlink(missing_ok=True)
            try:detail=json.loads(raw)['detail']
            except Exception:detail='Ошибка сервера '+str(code)
            raise PermissionError(str(detail))
        t=json.loads(raw);d=self.check(t);self.write(t)
        return d
def clean(s):
    check(isinstance(s,str) and 0<len(s)<=180 and s not in ('.','..') and all(x not in s for x in '/\\:\0') and not s.endswith((' ','.')),'Недопустимое имя')
    return s
class Editor:
    def __init__(self,app,device,pub,home,work,host=None):
        self.lic=License(app,device,pub,home,host)
        self.src=Path(work)/'in';self.out=Path(work)/'out'
        for p in (self.src,self.out):p.mkdir(exist_ok=True,parents=True)
        self.img=Archive();self.txd=Dictionary();self.model=Model();self.embedded=None
    def save(self,name,b):
        (self.out/clean(name)).write_bytes(b)
        return name
    def handle(self,q):
        op=q['op'];app=self.lic.app
        if op=='app':return app
        if op=='sync':return self.lic.sync(q.get('key'))
        if op=='forget':self.lic.cache.unlink(missing_ok=True);return
        self.lic.require()
        filename=q.get('file')
        p=self.src/clean(filename) if filename else None
        key=q.get('name')
        if op=='read':
            check(p.stat().st_size<=96*1024**2,'Файл больше 96 МиБ')
            return base64.b64encode(p.read_bytes()).decode()
        if op=='txd':
            if q.get('embedded'):
                buf=io.BytesIO();self.img.extract(key,buf);data=buf.getvalue()
            else:data=p.read_bytes() if p else None
            self.txd=Dictionary(data);self.embedded=key if q.get('embedded') else None
            return list(self.txd.entries)
        if op=='tex':return pic(*self.txd.read(key))
        if app=='rhenium':
            if op=='scene':
                m=Model(p.read_bytes() if p else None)
                view=m.view();self.model=m;return view
            if op=='export':return self.save('Rhenium.dff',self.model.write(q['scene'],q['version']))
        if app=='livermore':
            if op=='mobile':
                from .mobile import Mobile
                self.mobile=Mobile([self.src/clean(x) for x in q['files']])
                return list(self.mobile.items)
            if op=='mobile-read':return self.mobile.read(key)
            if op=='map':
                from .maptool import Map
                self.map=Map(self.img,[self.src/clean(x) for x in q['extra']])
                return dict(names=list(self.map.groups),placed=self.map.placed,missing=self.map.missing)
            if op=='map-ext':self.ext=Dictionary(p.read_bytes());return list(self.ext.entries)
            if op=='map-ext-read':return pic(*self.ext.read(key))
            if op=='map-model':return self.map.model(key)
            if op=='map-dict':
                self.mapdict=self.map.dictionary(key)
                return list(self.mapdict.entries) if self.mapdict else []
            if op=='map-tex':return pic(*self.mapdict.read(key))
            if op=='img':
                self.img=Archive(p,self.src/clean(q['dir']) if q.get('dir') else None)
                self.embedded=None
            elif op=='put':self.img.put(key,p,q['replace'])
            elif op=='delete':del self.img.files[key.lower()]
            elif op=='preview':
                k,src,start,n=self.img.files[key.lower()]
                with (io.BytesIO(src) if isinstance(src,bytes) else src.open('rb')) as f:
                    f.seek(start);sample=f.read(min(n,256))
                return [n,sample.hex()]
            elif op=='extract':
                with (self.out/clean(key)).open('wb') as f:self.img.extract(key,f)
                return key
            elif op=='build':return self.img.build(self.out/'rebuilt.img',q['version'])
            elif op=='dds':return pic(*dds(p.read_bytes()))
            elif op=='set':
                self.txd.set(key,q['w'],q['h'],base64.b64decode(q['raw']))
                return list(self.txd.entries)
            elif op=='deltex':
                del self.txd.entries[key];return list(self.txd.entries)
            elif op=='save-dds':return self.save(key+'.dds',make_dds(*self.txd.read(key)))
            elif op=='save-png':return self.save(key+'.png',base64.b64decode(q['raw']))
            elif op=='save-txd':return self.save('textures.txd',self.txd.build())
            elif op=='embed':
                check(self.embedded,'Выберите TXD внутри IMG')
                self.img.put(self.embedded,self.txd.build(),True)
            else:raise ValueError('Команда недоступна')
            return self.img.items()
        raise ValueError('Неверная команда')
lock=threading.RLock()
def init(*args):
    global editor
    with lock:editor=Editor(*args)
def request(data):
    with lock:
        try:return dump(dict(ok=True,data=editor.handle(json.loads(data))))
        except Exception as e:return dump(dict(error=str(e)[:280] or 'Неподдерживаемый формат',auth=isinstance(e,PermissionError)))

