import pytest,secrets,sys,base64,json,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'hub'))
import store,api,route
from fastapi.testclient import TestClient
from core.runtime import License
import core.runtime as rt
@pytest.fixture(autouse=True)
def db(tmp_path,monkeypatch):
    monkeypatch.setattr(store,'ROOT',tmp_path)
    monkeypatch.setattr(store,'DB',tmp_path/'licenses.db')
    (tmp_path/'signing.key').write_bytes(secrets.token_bytes(32))
    store.init();store.init()
def issue(scope='ALL',limit=1,sec=0,**kwargs):
    with store.tx() as c:return store.issue(c,scope,sec,limit,**kwargs)
def test_activation():
    kid,key=issue()
    a=TestClient(api.app)
    def activate(d='telephone',app='rhenium',k=key):
        return a.post('/license-api/v1/activate',json={'app':app,'device_id':d,'key':k})
    for app in ('livermore','rhenium','rhenium'):assert activate(app=app).status_code==200
    token=activate().json()
    def verify():return a.post('/license-api/v1/verify',json=dict(session=token['session'],app='rhenium',device_id='telephone'))
    assert verify().status_code==200 and activate('otherdevice').status_code==403
    with store.tx() as c:
        assert c.execute('select used_count from licenses').fetchone()[0]==1
        store.change(c,kid,'reset')
    assert verify().status_code==403 and activate('otherdevice').status_code==200
    with store.tx() as c:store.change(c,kid,'revoke')
    assert activate('otherdevice').status_code==403
    legacy=issue('LIVERMORE',legacy=True)[1]
    assert legacy.startswith(store.OLD) and activate(k=legacy).status_code==403
    assert activate(app='livermore',k=legacy).status_code==200
    assert key.encode() not in store.DB.read_bytes()
def test_concurrent():
    _,k=issue(limit=3)
    def run(i):
        try:store.grant('rhenium',f'phone_{i:03}','1',key=k);return 1
        except store.Denied:return 0
    with ThreadPoolExecutor(10) as p:assert sum(p.map(run,range(20)))==3
def test_cache(tmp_path,monkeypatch):
    t=[1800000000]
    monkeypatch.setattr(rt.time,'time',lambda:t[0])
    _,k=issue(sec=864000)
    lic=License('rhenium','device.001',store.public(),tmp_path)
    tok=store.grant('rhenium',lic.device,'1',key=k)
    monkeypatch.setattr(rt,'windows_post',lambda *a:(200,json.dumps(tok)))
    assert lic.sync(k)['scope']=='ALL'
    bad=dict(tok,payload=tok['payload'][:-5]+'AAAAA')
    with pytest.raises(PermissionError):lic.check(bad)
    monkeypatch.setattr(rt,'windows_post',lambda *a:(0,''))
    t[0]+=604799
    assert lic.sync()['offline']
    t[0]+=1
    with pytest.raises(PermissionError):lic.sync()
    monkeypatch.setattr(rt,'windows_post',lambda *a:(403,'{}'))
    with pytest.raises(PermissionError):lic.sync()
    assert not lic.cache.exists()
def test_expiry(monkeypatch):
    t=[1800000000]
    monkeypatch.setattr(store,'now',lambda:t[0])
    _,k=issue('RHENIUM',0,store.duration('1h'))
    t[0]+=8000
    for i in range(5):store.grant('rhenium',f'device{i:04}','1',key=k)
    t[0]+=3600
    with pytest.raises(store.Denied):store.grant('rhenium','device001','1',key=k)
def test_nginx():
    part='location / { proxy_pass http://localhost:8000; }'
    cfg='http {\n server {\n listen 443 ssl; server_name 158.180.41.136;\n'+part+'\n }\n}'
    out=route.insert(cfg)
    assert part in out and route.insert(out)==out and out.count('/license-api/')==1
    with pytest.raises(RuntimeError):route.insert(cfg.replace('443','444'))
def test_subscribers(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN','test')
    import bot
    for i in [1,2,2,3,4]:store.register(i,1)
    msgs=[];members={1,2,3}
    monkeypatch.setattr(bot,'subscribed',lambda uid:uid in members)
    monkeypatch.setattr(bot,'send',lambda uid,s,*a:msgs.append(s))
    bot.referral(1)
    assert '<code>' not in msgs[-1]
    members.add(4);bot.referral(1);bot.referral(1)
    assert sum('<code>' in s for s in msgs)==1
    with store.tx() as c:assert c.execute('select count(*) from licenses where duration=0').fetchone()[0]==1

def test_admin_bot(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN','test')
    import bot
    messages=[]
    monkeypatch.setattr(bot,'send',lambda *a:messages.append(a))
    monkeypatch.setattr(bot,'subscribed',lambda uid:False)
    for cmd in ('/new','pick ALL','15d','3'):bot.process(4,cmd)
    with store.tx() as c:assert not c.execute('select id from licenses').fetchone()
    for cmd in ('/new','pick RHENIUM','48h','5'):bot.process(8413029966,cmd)
    assert 'RHENIUM_' in messages[-1][1]
    with store.tx() as c:
        row=c.execute('select * from licenses').fetchone()
        assert row['scope']=='RHENIUM' and row['duration']==172800 and row['max_uses']==5
    bot.process(8413029966,'/revoke 1')
    confirm=messages[-1][2][0][0][1]
    bot.process(8413029966,confirm,True)
    with store.tx() as c:assert c.execute('select status from licenses').fetchone()[0]=='revoked'

def test_auto_credit(monkeypatch):
    monkeypatch.setenv('BOT_TOKEN','test')
    import bot
    messages=[]
    monkeypatch.setattr(bot,'send',lambda uid,msg,*a: messages.append((uid,msg)))
    monkeypatch.setattr(bot,'subscribed',lambda uid:True)
    bot.process(51,'/start')
    bot.process(51,'goal LIVERMORE')
    for i in (52,53,54,54):bot.process(i,'/start ref_51')
    assert sum(uid==51 and '<code>' in m for uid,m in messages)==1
@pytest.mark.parametrize('first',['RHENIUM','LIVERMORE'])
def test_two_products(monkeypatch,first):
    monkeypatch.setenv('BOT_TOKEN','test')
    import bot
    monkeypatch.setattr(bot,'send',lambda *a:None)
    monkeypatch.setattr(bot,'subscribed',lambda u:True)
    bot.process(1,'/start')
    bot.process(1,'goal '+first)
    for i in range(2,12):bot.process(i,'/start ref_1')
    bot.process(1,'goal '+('LIVERMORE' if first=='RHENIUM' else 'RHENIUM'))
    with store.tx() as c:assert c.execute('select scope from licenses').fetchall()[0][0]==first and c.execute('select count(*) from claims').fetchone()[0]==1
    bot.process(12,'/start ref_1')
    bot.process(1,'/ref')
    with store.tx() as c:
        assert c.execute('select count(*) from spent').fetchone()[0]==11
        assert c.execute('select count(distinct scope) from licenses').fetchone()[0]==2
def test_legacy_all(monkeypatch):
    store.register(1,None)
    with store.tx() as c:
        kid,_=store.issue(c,'ALL',0,1,1)
        c.execute('UPDATE users SET reward=? WHERE uid=1',(kid,))
    store.init();store.init()
    with store.tx() as c:
        assert {r[0] for r in c.execute('SELECT product FROM claims WHERE uid=1')}=={'LIVERMORE','RHENIUM'}
        assert c.execute('select status from licenses where id=?',(kid,)).fetchone()[0]=='active'
