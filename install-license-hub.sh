#!/bin/bash
set +x
set -Eeuo pipefail
umask 077
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export LC_ALL=C.UTF-8
unset PYTHONPATH PYTHONHOME HUB_DATA
fail(){ echo "$*" >&2;exit 1; }
APP=/opt/license-hub
DATA=/var/lib/license-hub
BACK=/var/backups/license-hub
NG=/etc/nginx/nginx.conf
SYSTEM=/etc/systemd/system
project(){
 mkdir -p "$1"
cat >"$1/store.py" <<'HUB_FILE'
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
HUB_FILE
cat >"$1/api.py" <<'HUB_FILE'
from typing import Literal
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel,Field
import store
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
class Client(BaseModel):
    app:Literal["livermore","rhenium"]
    device_id:str=Field(min_length=8,max_length=200)
    app_version:str=Field(default='1.0',max_length=60)
class Activation(Client):
    key:str=Field(min_length=1,max_length=220)
class Verify(Client):
    session:str=Field(min_length=32,max_length=128)
@app.exception_handler(store.Denied)
async def rejected(request,exc):
    return JSONResponse(status_code=403,content={'detail':str(exc)},headers={'Cache-Control':'no-store'})
@app.get('/license-api/v1/health')
def health():
    with store.tx() as db:db.execute('SELECT id FROM licenses LIMIT 1')
    return dict(ok=True,public_key=store.public())
@app.post('/license-api/v1/activate')
def activate(v:Activation):
    return store.grant(v.app,v.device_id,v.app_version,key=v.key)
@app.post('/license-api/v1/verify')
def verify(v:Verify):
    return store.grant(v.app,v.device_id,v.app_version,session=v.session)
HUB_FILE
cat >"$1/bot.py" <<'HUB_FILE'
import os,time,json,re,urllib.request,datetime,html,secrets
import store as s
TOKEN=os.environ['BOT_TOKEN']
ADMINS={int(k) for k in os.getenv('ADMIN_TELEGRAM_IDS','8413029966').split(',')}
TARGET=int(os.getenv('REFERRAL_TARGET','3'))
TARGETS={'LIVERMORE':TARGET,'RHENIUM':int(os.getenv('RHENIUM_TARGET','8'))}
CHANNEL='@livermore_channel'
NAME='livermoretool_bot'
state={}
def tg(method,**data):
    req=urllib.request.Request('https://api.telegram.org/bot'+TOKEN+'/'+method,json.dumps(data).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=42) as r:return json.load(r)['result']
def send(uid,text,rows=()):
    markup={'inline_keyboard':[[{'text':k,('url' if v.startswith('https:') else 'callback_data'):v} for k,v in row] for row in rows]}
    tg('sendMessage',chat_id=uid,text=text,parse_mode='HTML',reply_markup=markup,link_preview_options={'is_disabled':True})
def subscribed(uid):
    m=tg('getChatMember',chat_id=CHANNEL,user_id=uid)
    return m['status'] in ('member','administrator','creator') or (m['status']=='restricted' and m.get('is_member',False))
def choices(uid):
    send(uid,'Какой ключ открыть первым? Приглашения списываются только при выдаче. Каждый друг учитывается один раз.',[[(p.title()+' · '+str(t)+' приглашений','goal '+p)] for p,t in TARGETS.items()])
def referral(uid,automatic=False):
    with s.tx() as db:
        row=db.execute('SELECT product FROM goal WHERE uid=?',(uid,)).fetchone()
        product=row[0] if row else 'LIVERMORE'
        target=TARGETS[product]
        done=db.execute('SELECT key_id FROM claims WHERE uid=? AND product=?',(uid,product)).fetchone()
        ids=[x[0] for x in db.execute('SELECT uid FROM users WHERE referrer=? AND uid NOT IN (SELECT invitee FROM spent) ORDER BY joined,uid',(uid,))]
    back=[[('Выбрать другой ключ','options')]]
    if done:
        if not automatic:send(uid,f'{product} уже выдан • №{done[0]}',back)
        return
    if automatic and (not row or len(ids)<target):return
    if not subscribed(uid):
        if not automatic:send(uid,'Подпишитесь на канал, затем проверьте подписку.',[[('Канал','https://t.me/livermore_channel')],[('Проверить подписку','ref')]]+back)
        return
    valid=[]
    for other in ids:
        if subscribed(other):valid.append(other)
        if len(valid)==target:break
    if len(valid)<target:
        if not automatic:send(uid,f'{product} • навсегда, 1 устройство.\nЗачтено {len(valid)} из {target}. Друзья должны впервые запустить бота по ссылке и подписаться на канал.\nhttps://t.me/{NAME}?start=ref_{uid}',[[('Проверить приглашения','ref')]]+back)
        return
    with s.tx() as db:
        if db.execute('SELECT 1 FROM claims WHERE uid=? AND product=?',(uid,product)).fetchone():return
        if db.execute('SELECT 1 FROM goal WHERE uid=? AND product<>?',(uid,product)).fetchone():return
        if any(db.execute('SELECT 1 FROM spent WHERE invitee=?',(i,)).fetchone() for i in valid):return
        kid,key=s.issue(db,product,0,1,uid)
        db.execute('INSERT INTO claims VALUES(?,?,?)',(uid,product,kid))
        db.executemany('INSERT INTO spent VALUES(?,?)',[(i,kid) for i in valid])
    try:send(uid,f'{product} • №{kid} • навсегда\n<code>{key}</code>\nСохраните ключ.',back)
    except Exception:
        with s.tx() as db:
            if db.execute("UPDATE licenses SET status='revoked' WHERE id=? AND used_count=0",(kid,)).rowcount:
                db.execute('DELETE FROM claims WHERE key_id=?',(kid,))
                db.execute('DELETE FROM spent WHERE key_id=?',(kid,))
        raise
def credit(uid):
    with s.tx() as db:
        r=db.execute('SELECT referrer FROM users WHERE uid=?',(uid,)).fetchone()
    if r and r[0]:
        try:referral(r[0],True)
        except Exception:print('Повторная проверка награды доступна по /ref',flush=True)
def menu(uid):
    state.pop(uid,None)
    if uid not in ADMINS:return choices(uid)
    send(uid,'<b>License Hub</b>\n/new • выпуск\n/list • список\n/info 12 • сведения\n/reset 12 • сброс устройств\n/revoke 12 • отзыв',[[('Новый ключ','new'),('Ключи','list 0')],[('Рефералы','options')]])
def describe(r):
    end=r['expires_at']
    left='∞' if not r['max_uses'] else str(r['max_uses']-r['used_count'])
    ttl=('навсегда' if not r['duration'] else str(r['duration']//3600)+' ч. с активации') if end is None else datetime.datetime.fromtimestamp(end,datetime.timezone.utc).strftime('%d.%m.%Y %H:%M UTC')+' • осталось '+str(max(0,(end-s.now()+59)//60))+' мин.'
    return f'№{r["id"]} {r["key_mask"]} • {r["scope"]}\n{r["status"]} • {ttl}\nУстройств {r["used_count"]}, свободно {left}'
def process(uid,cmd,button=False):
    parts=cmd.split()
    if not parts:return
    op=parts[0].lstrip('/').split('@')[0]
    ref=parts[1] if len(parts)>1 else ''
    who=int(ref[4:]) if op=='start' and re.fullmatch(r'ref_[0-9]{1,16}',ref) else None
    s.register(uid,who)
    if op in ('start','ref'):credit(uid)
    if op=='options':return choices(uid)
    if (op=='goal' or op=='start') and ref.upper() in TARGETS:
        with s.tx() as db:db.execute('INSERT OR REPLACE INTO goal VALUES(?,?)',(uid,ref.upper()))
        return referral(uid)
    if op in ('start','menu','cancel'):return menu(uid)
    if op=='ref':
        with s.tx() as c:chosen=c.execute('SELECT 1 FROM goal WHERE uid=?',(uid,)).fetchone()
        return referral(uid) if chosen else choices(uid)
    if uid not in ADMINS:return menu(uid)
    if op=='new':
        state[uid]={'stage':'product'}
        return send(uid,'1 / 3 • Выберите продукт', [[(k,'pick '+k)] for k in ('LIVERMORE','RHENIUM','ALL','LEGACY')])
    if op=='list':
        offset=int(ref or '0')
        with s.tx() as db:rows=db.execute('SELECT * FROM licenses ORDER BY id DESC LIMIT 9 OFFSET ?',(offset,)).fetchall()
        buttons=[[(f'№{r["id"]} • {r["key_mask"]}',f'info {r["id"]}')] for r in rows[:8]]
        if len(rows)>8:buttons.append([('Далее',f'list {offset+8}')])
        return send(uid,'Выберите ключ' if rows else 'Ключей пока нет',buttons+[[('Меню','menu')]])
    if op in ('info','reset','revoke','confirm'):
        kid=int(ref)
        if op in ('reset','revoke'):
            nonce=secrets.token_hex(6)
            state[uid]={'stage':'confirm','id':kid,'op':op,'nonce':nonce}
            return send(uid,('Сбросить устройства' if op=='reset' else 'Отозвать ключ')+f' №{kid}? Срок не изменится.',[[('Да',f'confirm {kid} {nonce}'),('Нет','menu')]])
        with s.tx() as db:
            if op=='confirm':
                st=state.pop(uid,{})
                if not button or st.get('id')!=kid or st.get('nonce')!=parts[-1]:raise ValueError('Подтверждение устарело')
                s.change(db,kid,st['op'])
            r=db.execute('SELECT * FROM licenses WHERE id=?',(kid,)).fetchone()
            if not r:raise ValueError('Нет такого ключа')
        return send(uid,describe(r),[[('Сбросить',f'reset {kid}'),('Отозвать',f'revoke {kid}')],[('Меню','menu')]])
    st=state.get(uid,{})
    if st.get('stage')=='product' and op=='pick' and ref in s.SCOPES|{'LEGACY'}:
        st.update(product=ref,stage='ttl')
        return send(uid,'2 / 3 • Выберите срок или введите, например, 48h или 12d',[[('1 ч','1h'),('1 день','1d'),('7 дней','7d')],[('30 дней','30d'),('90 дней','90d'),('Навсегда','lifetime')]])
    if st.get('stage')=='ttl':
        st.update(seconds=s.duration(cmd),stage='limit')
        return send(uid,'3 / 3 • Введите число устройств (0 — без ограничения)',[[(str(n),str(n)) for n in (1,3,5,10,0)]])
    if st.get('stage')=='limit':
        if not re.fullmatch('[0-9]{1,7}',cmd):raise ValueError('Введите целое число')
        legacy=st['product']=='LEGACY'
        with s.tx() as db:
            kid,key=s.issue(db,'LIVERMORE' if legacy else st['product'],st['seconds'],int(cmd),legacy=legacy)
        state.pop(uid,None)
        try:send(uid,f'Ключ №{kid}\n<code>{key}</code>\nСохраните сейчас. На сервере остаётся только хэш и маска.',[[('Сведения',f'info {kid}'),('Новый','new')]])
        except Exception:
            with s.tx() as db:s.change(db,kid,'revoke')
            raise
        return
    menu(uid)
def main():
    if tg('getMe')['username'].lower()!=NAME or tg('getWebhookInfo')['url']:raise RuntimeError('Нужен отдельный бот с long polling')
    if min(TARGETS.values())<1:raise RuntimeError('REFERRAL_TARGET / RHENIUM_TARGET')
    offset=0
    while True:
        try:
            for event in tg('getUpdates',offset=offset,timeout=28,allowed_updates=['message','callback_query','chat_member']):
                offset=event['update_id']+1
                change=event.get('chat_member')
                if change:
                    if ('@'+change['chat'].get('username','')).lower()==CHANNEL:
                        member=change['new_chat_member']['user']
                        if not member.get('is_bot'):credit(member['id'])
                    continue
                cb=event.get('callback_query')
                msg=(cb or event).get('message',{})
                user=(cb or msg).get('from',{})
                uid=user.get('id')
                if not uid or user.get('is_bot') or msg.get('chat',{}).get('type')!='private' or msg['chat']['id']!=uid:continue
                try:
                    if cb:
                        try:tg('answerCallbackQuery',callback_query_id=cb['id'])
                        except Exception:pass
                    process(uid,(cb['data'] if cb else msg.get('text','')).strip(),bool(cb))
                except (ValueError,OverflowError):
                    send(uid,'Проверьте значение или начните заново /start')
                except Exception:
                    send(uid,'Не удалось проверить данные. Повторите позже /start')
        except Exception:time.sleep(4)
if __name__=='__main__':
    try:main()
    except Exception as e:raise SystemExit('Ошибка запуска бота • '+type(e).__name__)
HUB_FILE
cat >"$1/backup" <<'HUB_FILE'
#!/bin/bash
set -euo pipefail
umask 077
root=/var/backups/license-hub
dst=$(mktemp -d "$root/snapshot-$(date +%Y%m%d-%H%M%S)-XXXX")
python3.11 -I - "$dst" <<'PY'
import sqlite3,sys
a=sqlite3.connect('file:/var/lib/license-hub/licenses.db?mode=ro',uri=True)
b=sqlite3.connect(sys.argv[1]+'/licenses.db')
a.backup(b)
if b.execute('pragma quick_check').fetchone()[0]!='ok':sys.exit(1)
b.close()
a.close()
PY
cp /var/lib/license-hub/signing.key /opt/license-hub/.env "$dst/"
find "$root" -mindepth 1 -maxdepth 1 -type d -name 'snapshot-*' -mtime +30 -exec rm -rf -- {} +
HUB_FILE
cat >"$1/route.py" <<'HUB_FILE'
"""Patch only the selected TLS virtual server. Refuse ambiguous configurations."""
import re,sys
from pathlib import Path
def insert(src):
    clean=re.sub(r"""#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\$\{[^}]+\}""",lambda m:' '*len(m[0]),src)
    def blocks(name):
        for item in re.finditer(r'(?m)^\s*'+name+r'\s*\{',clean):
            pos=item.end()
            level=1
            for mark in re.finditer('[{}]',clean[pos:]):
                level+=1 if mark[0]=='{' else -1
                if level==0:
                    yield pos,pos+mark.start()
                    break
    http=list(blocks('http'))
    tls=[]
    for a,b in blocks('server'):
        if re.search(r'\blisten\s+[^;]*\b443\b[^;]*\bssl\b',clean[a:b]):tls.append((a,b))
    selected=[p for p in tls if '158.180.41.136' in src[p[0]:p[1]] or '/opt/pulse/static' in src[p[0]:p[1]]]
    if len(http)!=1 or len(selected)!=1:raise RuntimeError('Нужен один TLS server форума с server_name 158.180.41.136 или root /opt/pulse/static в nginx.conf')
    start,end=selected[0]
    if '# license-hub:start' in src[start:end]:
        if 'proxy_pass http://127.0.0.1:8090;' not in src[start:end]:raise RuntimeError('Изменён блок License Hub')
        return src
    if re.search(r'\blocation\s+[^;{]*license-api',clean) or 'lic_hub_v1' in clean:raise RuntimeError('Префикс уже занят')
    loc="""
        # license-hub:start
        location ^~ /license-api/ {
            limit_req zone=lic_hub_v1 burst=12 nodelay;
            limit_req_status 429;
            client_max_body_size 8k;
            access_log off;
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-For $remote_addr;
            proxy_set_header X-Forwarded-Proto https;
            proxy_pass http://127.0.0.1:8090;
        }
        # license-hub:end
"""
    a,b=http[0]
    if not a<start<end<b:raise RuntimeError('Не найден http/server')
    return src[:a]+'\n    limit_req_zone $binary_remote_addr zone=lic_hub_v1:1m rate=2r/s;\n'+src[a:start]+loc+src[start:]
if __name__=='__main__':Path(sys.argv[2]).write_text(insert(Path(sys.argv[1]).read_text()))
HUB_FILE

}
if [[ ${1:-} == --extract ]];then [[ $# == 2 && ! -e $2 ]];project "$2";exit;fi
[[ $EUID == 0 ]] || fail 'sudo bash install-license-hub.sh'
. /etc/os-release
[[ $ID == ol && ${VERSION_ID%%.*} == 9 ]] || fail 'Требуется Oracle Linux 9'
exec 9>/run/license-hub.lock
flock -n 9 || fail 'Установщик уже работает'
for p in "$APP" "$DATA" "$BACK" "$NG" "$APP/.env"; do [[ ! -L $p ]] || fail "Проверьте $p"; done
[[ ! -e $APP || -f $APP/.hub-managed || -f $APP/.env ]] || fail 'Нештатный /opt/license-hub'
if [[ ${1:-} == --bot-only ]];then
 [[ -s $DATA/licenses.db && -s $DATA/signing.key && -s $APP/.env && -x $APP/venv/bin/python && -f $APP/bot.py && -f $APP/store.py ]] || fail 'Нужна установленная версия License Hub'
 TMP=$(mktemp -d)
 trap 'rm -rf "$TMP"' EXIT
 project "$TMP/app"
 python3.11 -m py_compile "$TMP/app/"{store,bot}.py
 mkdir -p "$BACK"
 old=$(mktemp -d "$BACK/bot-XXXXXXXX")
 cp -a "$APP"/{store.py,bot.py,.env} "$old/"
 bash "$TMP/app/backup"
 restore_bot(){
  trap - ERR INT TERM HUP
  cp -a "$old"/{bot.py,store.py,.env} "$APP/"
  systemctl restart license-bot
  exit 1
 }
 trap restore_bot ERR INT TERM HUP
 systemctl stop license-bot
 install -m 0644 "$TMP/app/store.py" "$APP/store.py"
 install -m 0644 "$TMP/app/bot.py" "$APP/bot.py"
 if ! grep -q '^RHENIUM_TARGET=' "$APP/.env";then printf '\nRHENIUM_TARGET=8\n' >> "$APP/.env";fi
 runuser -u license-hub -- "$APP/venv/bin/python" -B "$APP/store.py" init >/dev/null
 systemctl start license-bot
 sleep 4
 systemctl is-active --quiet license-bot
 trap - ERR INT TERM HUP
 echo "Бот обновлён. Копия кода $old"
 exit 0
fi
systemctl is-active --quiet nginx
nginx -t
TMP=$(mktemp -d)
trap 'rm -rf -- "$TMP"' EXIT
project "$TMP/app"
dnf install -y python3.11 python3.11-pip cronie ca-certificates
command -v curl >/dev/null || dnf install -y curl-minimal
systemctl enable --now crond
python3.11 "$TMP/app/route.py" "$NG" "$TMP/nginx"
if [[ -s $APP/.env ]];then cp "$APP/.env" "$TMP/env";else touch "$TMP/env";fi
grep -q '^BOT_TOKEN=.' "$TMP/env" || {
 read -rs -p 'BOT_TOKEN @livermoretool_bot: ' token </dev/tty
 echo
 [[ $token =~ ^[0-9]+:[a-zA-Z0-9_-]{25,}$ ]] || fail 'Неверный формат'
 sed -i '/^BOT_TOKEN=/d' "$TMP/env"
 printf '\nBOT_TOKEN=%s\n' "$token" >>"$TMP/env"
 unset token
}
for v in ADMIN_TELEGRAM_IDS=8413029966 REFERRAL_TARGET=3 RHENIUM_TARGET=8;do
 grep -q "^${v%%=*}=" "$TMP/env" || printf '\n%s\n' "$v" >>"$TMP/env"
done
python3.11 -I - "$TMP/env" <<'CHECK'
import sys,urllib.request,json
v=dict(x.strip().split('=',1) for x in open(sys.argv[1]) if '=' in x and not x.startswith('#'))
def tg(method):
    try:
        with urllib.request.urlopen("https://api.telegram.org/bot"+v['BOT_TOKEN'].strip("\"'")+"/"+method,timeout=15) as f:return json.load(f)['result']
    except Exception:sys.exit('Нет ответа Telegram. Проверьте токен и сеть.')
bot=tg('getMe')
if bot['username'].lower()!='livermoretool_bot' or tg('getWebhookInfo')['url']:sys.exit('Нужен @livermoretool_bot без webhook')
if tg('getChatMember?chat_id=%40livermore_channel&user_id='+str(bot['id']))['status'] not in ('administrator','creator'):sys.exit('Назначьте бота администратором @livermore_channel')
CHECK
id license-hub >/dev/null 2>&1 || useradd -r -U -d "$DATA" -s /sbin/nologin license-hub
install -d -m 0755 "$APP"
install -d -m 0700 -o license-hub -g license-hub "$DATA"
install -d -m 0700 "$BACK"
touch "$APP/.hub-managed"
if [[ ! -x $APP/venv/bin/python ]];then (umask 022; python3.11 -m venv "$APP/venv");fi
(umask 022; "$APP/venv/bin/python" -m pip install --disable-pip-version-check 'uvicorn>=0.30,<1' 'fastapi>=0.115,<1' 'cryptography>=44,<50')
install -m 0700 "$TMP/app/backup" "$APP/backup"
if [[ -s $DATA/licenses.db ]];then "$APP/backup"; fi
cp -a "$NG" "$BACK/nginx-$(date +%Y%m%d-%H%M%S).conf"
cp -a "$NG" "$TMP/original"
for f in api.py store.py bot.py;do install -m 0644 "$TMP/app/$f" "$APP/$f";done
install -m 0600 "$TMP/env" "$APP/.env"
pub=$(runuser -u license-hub -- "$APP/venv/bin/python" -B "$APP/store.py" init)
printf '%s\n' "$pub" >"$APP/public-key.txt"
for unit in api bot;do
 run="$APP/venv/bin/python -B $APP/bot.py"
 if [[ $unit == api ]];then run="$APP/venv/bin/python -B -m uvicorn api:app --host 127.0.0.1 --port 8090 --no-access-log --no-proxy-headers";fi
 cat >"$SYSTEM/license-$unit.service" <<UNIT
[Unit]
Description=License Hub $unit
After=network-online.target
Wants=network-online.target
[Service]
User=license-hub
Group=license-hub
WorkingDirectory=$APP
EnvironmentFile=$APP/.env
ExecStart=$run
Restart=always
RestartSec=5
PrivateTmp=true
NoNewPrivileges=true
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=$DATA
UMask=0077
UNIT
 if [[ $unit == api ]];then echo 'UnsetEnvironment=BOT_TOKEN HUB_DATA' >>"$SYSTEM/license-$unit.service"
 else echo "UnsetEnvironment=HUB_DATA" >>"$SYSTEM/license-$unit.service"; echo "InaccessiblePaths=$DATA/signing.key" >>"$SYSTEM/license-$unit.service";fi
 printf '[Install]\nWantedBy=multi-user.target\n' >>"$SYSTEM/license-$unit.service"
 chmod 0644 "$SYSTEM/license-$unit.service"
done
systemctl daemon-reload
systemctl enable license-api license-bot
systemctl restart license-api license-bot
health(){
 curl --noproxy '*' -fsS --max-time 5 "$@" | grep -Fq "$pub"
}
ready=0
for i in {1..20};do if health http://127.0.0.1:8090/license-api/v1/health 2>/dev/null;then ready=1;break;fi;sleep 1;done
((ready)) || fail 'Не запустился API. Проверьте journalctl -u license-api'
systemctl is-active --quiet license-bot
rollback(){
 trap - EXIT INT TERM HUP
 cat "$TMP/original" >"$NG"
 nginx -t && systemctl reload nginx
 rm -rf -- "$TMP"
 exit 1
}
cmp "$TMP/original" "$NG" || fail 'nginx.conf изменился при установке'
trap rollback EXIT INT TERM HUP
cat "$TMP/nginx" >"$NG"
nginx -t
systemctl reload nginx
sleep 1
health --connect-to 158.180.41.136:443:127.0.0.1:443 https://158.180.41.136/license-api/v1/health
trap - INT TERM HUP
trap 'rm -rf -- "$TMP"' EXIT
printf '19 3 * * * root /opt/license-hub/backup\n' >/etc/cron.d/license-hub
chmod 0644 /etc/cron.d/license-hub
"$APP/backup"
printf '\nLICENSE_PUBLIC_KEY=%s\nСохраните в GitHub Actions Variables. Закрытый ключ остаётся на VPS.\n' "$pub"

