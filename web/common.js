export const $=s=>document.querySelector(s)
let listener,seq=0,jobs=new Map(),timer,active=0
const fragments=new Map()
window.chunk=(id,data,last)=>{
 const seq=fragments.get(id)||[]
 seq.push(data)
 if(!last){fragments.set(id,seq);return}
 fragments.delete(id)
 window.completed(id,JSON.parse(seq.join('')))
}
window.completed=(id,result)=>{jobs.get(id)?.(result);jobs.delete(id)}
window.filesReady=data=>listener?.(data)
export function toast(s){$('output').textContent=s;$('output').hidden=false;clearTimeout(timer);timer=setTimeout(()=>$('output').hidden=true,4100)}
export const guard=fn=>async e=>{
 try{await fn(e)}catch(error){toast(error.message||String(error))}
}
export const click=(id,fn)=>$(id).onclick=guard(fn)
export async function call(op,params={}){
 const json=JSON.stringify({op,...params})
 if(++active===1)$('#busy').hidden=false
 try{
  const r=window.Studio?await new Promise(ok=>{jobs.set(++seq,ok);Studio.call(seq,json)}):JSON.parse(await pywebview.api.call(json))
  if(!r.ok){
   if(r.auth){$('#shell').hidden=true;$('#gate').hidden=false;$('#hint').textContent=r.error}
   throw Error(r.error)
  }
  return r.data
 }finally{if(--active===0)$('#busy').hidden=true}
}
async function dialog(method,arg){
 if(!window.Studio)return pywebview.api[method](arg)
 if(listener)throw Error('Завершите выбор файла')
 try{
  const data=await new Promise(ok=>{listener=ok;Studio[method](arg)})
  if(data===false)throw Error('Не удалось прочитать или записать файл')
  return data
 }finally{listener=null}
}
export async function pick(multi=false){const a=await dialog('pick',multi);return multi?a||[]:a?.[0]}
export async function save(name){if(await dialog('save',name))toast('Сохранено · '+name)}
export const basename=f=>f.replace(/^[0-9a-f]{12}_/,'')
export const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0))
export function encode(u){let text='';for(let i=0;i<u.length;i+=24576)text+=btoa(String.fromCharCode(...u.subarray(i,i+24576)));return text}
export function canvas(pic){
 const el=document.createElement('canvas');el.width=pic.w;el.height=pic.h
 el.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(bytes(pic.raw)),pic.w,pic.h),0,0)
 return el
}
export async function png(file){
 const img=new Image();img.src='data:image/png;base64,'+await call('read',{file});await img.decode()
 if(Math.max(img.width,img.height)>4096)throw Error('Максимум 4096 px')
 const el=document.createElement('canvas');el.width=img.width;el.height=img.height
 el.getContext('2d').drawImage(img,0,0);return el
}
export function options(el,items){el.replaceChildren(...items.map(([id,name])=>new Option(name,String(id))))}

