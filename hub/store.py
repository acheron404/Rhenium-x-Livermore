"""Transactional license ledger. Times in Unix seconds, UTC."""
import base64,hashlib,json,os,re,secrets,sqlite3,time
from contextlib import contextmanager
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
ROOT=Path(os.getenv("HUB_DATA","/var/lib/license-hub"))
DB=ROOT/"licenses.db"
APPS={"livermore","rhenium"}
SCOPES={"LIVERMORE","RHENIUM","ALL"}
OLD="LVRTOOL_Xg9J76lk"
WEEK=604800
def digest(value):return hashlib.sha256(value.encode()).hexdigest()
def enc(b):return base64.urlsafe_b64encode(b).decode().rstrip('=')
def now():return int(time.time())
def secret():return Ed25519PrivateKey.from_private_bytes((ROOT/"signing.key").read_bytes())
def public():return base64.b64encode(secret().public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)).decode()
def init():
    ROOT.mkdir(exist_ok=True,mode=0o700)
    with tx() as db:
        db.executescript("""
        PRAGMA user_version=1;
        CREATE TABLE IF NOT EXISTS licenses(
            id INTEGER PRIMARY KEY AUTOINCREMENT, key_hash TEXT UNIQUE NOT NULL, key_mask TEXT NOT NULL,
            scope TEXT NOT NULL CHECK(scope IN ('LIVERMORE','RHENIUM','ALL')),duration INTEGER NOT NULL CHECK(duration>=0),
            max_uses INTEGER NOT NULL CHECK(max_uses>=0),used_count INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','revoked')),
            created INTEGER NOT NULL, activated_at INTEGER, expires_at INTEGER, owner INTEGER);
        CREATE TABLE IF NOT EXISTS key_activations(
            key_id INTEGER REFERENCES licenses(id) ON DELETE CASCADE, device_hash TEXT NOT NULL,
            activated_at INTEGER NOT NULL,last_seen INTEGER NOT NULL,PRIMARY KEY(key_id,device_hash));
        CREATE TABLE IF NOT EXISTS sessions(
            key_id INTEGER,device_hash TEXT,app TEXT, session_hash TEXT UNIQUE NOT NULL,version TEXT,last_seen INTEGER,
            PRIMARY KEY(key_id,device_hash,app),
            FOREIGN KEY(key_id,device_hash) REFERENCES key_activations(key_id,device_hash) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS users(
            uid INTEGER PRIMARY KEY,referrer INTEGER REFERENCES users(uid),joined INTEGER NOT NULL,
            reward INTEGER REFERENCES licenses(id),CHECK(uid<>referrer));
        CREATE TABLE IF NOT EXISTS claims(uid INTEGER REFERENCES users(uid),product TEXT,key_id INTEGER REFERENCES licenses(id),PRIMARY KEY(uid,product));
        CREATE TABLE IF NOT EXISTS spent(invitee INTEGER PRIMARY KEY REFERENCES users(uid),key_id INTEGER REFERENCES licenses(id));
        CREATE TABLE IF NOT EXISTS goal(uid INTEGER PRIMARY KEY REFERENCES users(uid),product TEXT);
        INSERT OR IGNORE INTO claims SELECT u.uid,'LIVERMORE',reward FROM users u JOIN licenses l ON l.id=u.reward WHERE l.scope IN ('LIVERMORE','ALL');
        INSERT OR IGNORE INTO claims SELECT u.uid,'RHENIUM',reward FROM users u JOIN licenses l ON l.id=u.reward WHERE l.scope IN ('RHENIUM','ALL');
        CREATE INDEX IF NOT EXISTS invited ON users(referrer);
        CREATE TRIGGER IF NOT EXISTS added AFTER INSERT ON key_activations
            BEGIN UPDATE licenses SET used_count=used_count+1 WHERE id=NEW.key_id; END;
        CREATE TRIGGER IF NOT EXISTS removed AFTER DELETE ON key_activations
            BEGIN UPDATE licenses SET used_count=used_count-1 WHERE id=OLD.key_id; END;
        """)
@contextmanager
def tx():
    db=sqlite3.connect(DB,timeout=10,isolation_level=None)
    db.row_factory=sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:db.close()
def duration(txt):
    if txt=='lifetime':return 0
    if not re.fullmatch('[1-9][0-9]{0,5}[hd]',txt):raise ValueError('Срок в формате 12h, 5d или lifetime')
    sec=int(txt[:-1])*(3600 if txt[-1]=='h' else 86400)
    if sec>3155760000:raise ValueError('Для срока свыше 100 лет выберите lifetime')
    return sec
def issue(db,scope,seconds,limit,owner=None,legacy=False,imported=None):
    if scope not in SCOPES or not 0<=limit<=1000000 or seconds<0:raise ValueError("Некорректные параметры")
    if (legacy or imported) and scope!='LIVERMORE':raise ValueError('Только для LiverMore')
    if imported and not re.fullmatch(OLD+r'[A-Za-z0-9_-]{1,180}',imported):raise ValueError('Неверный старый ключ')
    prefix=OLD if legacy or imported else scope+'_'
    key=imported or prefix+secrets.token_urlsafe(32)
    mask=prefix+'…'+(key[-5:] if len(key)-len(prefix)>8 else '')
    kid=db.execute('INSERT INTO licenses(key_hash,key_mask,scope,duration,max_uses,created,owner) VALUES(?,?,?,?,?,?,?)',
                   (digest(key),mask,scope,seconds,limit,now(),owner)).lastrowid
    return kid,key
def change(db,kid,action):
    if not db.execute('SELECT id FROM licenses WHERE id=?',(kid,)).fetchone():raise ValueError('Ключ не найден')
    if action=='reset':
        db.execute('DELETE FROM key_activations WHERE key_id=?',(kid,))
    elif action=='revoke':
        db.execute("UPDATE licenses SET status='revoked' WHERE id=?",(kid,))
        db.execute('DELETE FROM sessions WHERE key_id=?',(kid,))
    else:raise ValueError('Неизвестная команда')
class Denied(Exception):pass
def grant(app,device,version,key=None,session=None):
    if app not in APPS or not re.fullmatch(r'[A-Za-z0-9_.:-]{8,200}',device):raise Denied('Некорректные параметры')
    h=digest(device)
    with tx() as db:
        t=now()
        if key:
            row=db.execute("SELECT * FROM licenses WHERE key_hash=?",(digest(key.strip()),)).fetchone()
        elif session:
            row=db.execute("""SELECT l.* FROM sessions s JOIN licenses l ON l.id=s.key_id
             WHERE s.session_hash=? AND s.device_hash=? AND s.app=?""",(digest(session),h,app)).fetchone()
        else:row=None
        if not row:raise Denied('Ключ или сессия недействительны')
        if row['scope'] not in (app.upper(),'ALL'):raise Denied('Ключ для другого продукта')
        if row['status']!='active':raise Denied('Ключ отозван')
        kid=row['id']
        end=row['expires_at']
        if row['activated_at'] is None:
            end=t+row['duration'] if row['duration'] else None
            db.execute("UPDATE licenses SET activated_at=?,expires_at=? WHERE id=?",(t,end,kid))
        if end is not None and t>=end:raise Denied('Срок действия истёк')
        if not db.execute('UPDATE key_activations SET last_seen=? WHERE key_id=? AND device_hash=?',(t,kid,h)).rowcount:
            if not key:raise Denied('Нужна активация')
            if row['max_uses'] and row['used_count']>=row['max_uses']:raise Denied('Исчерпан лимит устройств')
            db.execute('INSERT INTO key_activations VALUES(?,?,?,?)',(kid,h,t,t))
        if key:
            session=secrets.token_urlsafe(36)
            db.execute('INSERT OR REPLACE INTO sessions VALUES(?,?,?,?,?,?)',(kid,h,app,digest(session),version,t))
        else:db.execute('UPDATE sessions SET version=?,last_seen=? WHERE session_hash=?',(version,t,digest(session)))
        claims=dict(key_mask=row['key_mask'],scope=row['scope'],device_hash=h,app=app,issued_at=t,
                    expires_at=end,offline_until=min(t+WEEK,end or t+WEEK),nonce=secrets.token_hex(18),sid=digest(session))
        payload=json.dumps(claims,sort_keys=True,separators=(',',':')).encode()
        return {'payload':enc(payload),'signature':enc(secret().sign(payload)),'session':session}
def register(uid,ref):
    with tx() as db:
        if ref==uid or not db.execute("SELECT 1 FROM users WHERE uid=?",(ref,)).fetchone():ref=None
        db.execute('INSERT OR IGNORE INTO users(uid,referrer,joined) VALUES(?,?,?)',(uid,ref,now()))
def reward(uid,count,target,scope):
    if count<target or target<1:return None
    with tx() as db:
        row=db.execute('SELECT reward FROM users WHERE uid=?',(uid,)).fetchone()
        if not row or row[0]:return None
        kid,raw=issue(db,scope,0,1,uid)
        db.execute('UPDATE users SET reward=? WHERE uid=?',(kid,uid))
        return kid,raw
if __name__=="__main__":
    import sys,getpass
    os.umask(0o077)
    if sys.argv[1:]==['init']:
        ROOT.mkdir(exist_ok=True,mode=0o700)
        p=ROOT/'signing.key'
        if not p.exists():
            if DB.exists() and DB.stat().st_size:sys.exit('Верните signing.key из резервной копии')
            with p.open('xb') as f:f.write(secrets.token_bytes(32))
        init()
        print(public())
    elif sys.argv[1:]==['public']:print(public())
    elif sys.argv[1:]==['import-legacy']:
        raw=getpass.getpass('Старый ключ: ')
        sec=duration(input('Срок: ').strip())
        n=int(input('Лимит: '))
        with tx() as db:print('ID',issue(db,'LIVERMORE',sec,n,imported=raw)[0])

