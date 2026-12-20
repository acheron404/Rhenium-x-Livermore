import {$,call,guard,click} from './common.js'
import {liver} from './liver.js'
import {rhenium} from './rhenium.js'
async function start(){
 const app=await call('app')
 const name=app==='livermore'?'LiverMore':'Rhenium'
 document.body.className=app
 $('#brand').src=$('#icon').src=app+'_icon.png'
 document.title=$('h1').textContent=$('strong').textContent=name
 let initialized=false,syncing=false,until=0
 async function unlock(key){
  if(syncing)return
  syncing=true
  try{
   const grant=await call('sync',{key})
   $('#key').value=''
   until=grant.offline_until
   $('#badge').textContent=(grant.offline?'Офлайн до '+new Date(until*1000).toLocaleDateString():'● '+grant.scope)
   $('#gate').hidden=true;$('#shell').hidden=false
   if(!initialized){
    await (app==='livermore'?liver:rhenium)()
    initialized=true
   }
  }finally{syncing=false}
 }
 click('#getKey',async()=>window.Studio?Studio.openBot():pywebview.api.openBot())
 $('#license').onsubmit=guard(e=>{e.preventDefault();return unlock($('#key').value.trim())})
 click('#logout',async()=>{await call('forget');$('#shell').hidden=true;$('#gate').hidden=false;$('#hint').textContent='Введите новый ключ'})
 const refresh=guard(async()=>{if($('#gate').hidden)await unlock()})
 setInterval(refresh,300000)
 setInterval(()=>{if(Date.now()/1000>=until&&$('#gate').hidden)refresh()},5000)
 document.onvisibilitychange=()=>{if(!document.hidden)refresh()}
 try{await unlock()}catch(e){$('#hint').textContent=e.message;if($('#gate').hidden)throw e}
}
if(window.Studio||window.pywebview?.api)guard(start)()
else window.addEventListener('pywebviewready',guard(start),{once:true})

