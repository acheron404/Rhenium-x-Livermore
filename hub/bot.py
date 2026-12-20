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

