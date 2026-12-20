import {texture} from './mobile.js'
import {mapTool} from './map.js'
import {$,call,click,guard,toast,pick,save,basename,encode,canvas,png} from './common.js'
export function liver(){
 $('main').innerHTML=`<nav><button id="arch">IMG Архив</button><button id="dict">TXD Текстуры</button><button id="mobile">TexDB</button><button id="world">Map Tool</button></nav>
 <section id="mapPanel" hidden class="panel"></section>
 <div id="mobilePanel" hidden class="panel"><p>Выберите вместе TXT, TOC и DAT одного варианта или TMB для миниатюр. Поддерживаются также DXT, ETC, PVR, UNC. Оригиналы открываются для чтения.</p>
 <button id="dbopen">Открыть TexDB</button> <button id="copytex">Перенести в редактор TXD</button>
 <input type="search" id="searchDB" placeholder="Поиск текстуры"><span id="dbtotal"></span><div id="dblist" class="list"></div><div id="dbpic"></div></div>
 <div class="grid"><section class="panel">
 <div class="row"><button id="open" class="primary">Открыть</button><button id="new">Создать</button><span id="total" class="sub"></span></div>
 <div class="row"><input type="search" id="filter" placeholder="Поиск по имени"></div>
 <div class="list" id="items"></div><div class="row"><button id="prev">‹</button><small id="page"></small><button id="next">›</button></div>
 </section><section class="panel"><h2 id="selection"></h2>
 <div id="ia"><p>Для IMG v1 выберите вместе .img и .dir. При пересборке сохраняйте оба файла с одинаковым базовым именем.</p>
 <div class="row"><button id="add">＋ Добавить</button><button id="peek">Просмотр</button><button id="replace">Заменить</button><button id="extract">Извлечь</button>
 <button id="inside">Открыть TXD</button><button id="remove">Удалить</button></div>
 <pre id="binary"></pre><div class="row"><select id="ver"><option value="2">IMG v2 · VER2</option><option value="1">IMG v1 · DIR</option></select><button id="build" class="primary">Пересобрать</button></div></div>
 <div id="ta"><div class="row"><button id="import">＋ PNG / DDS</button><input id="texname" maxlength="31" placeholder="Имя текстуры"></div>
 <div id="print"></div><div class="row"><label>Размер</label><input id="w" type="number" min="1" max="4096"><span>×</span><input id="h" type="number" min="1" max="4096"><button id="resize">Применить</button></div>
 <div class="row"><button id="flip">Отразить</button><button id="bright">Светлее</button><button id="dark">Темнее</button><button id="set" class="primary">Записать в TXD</button></div>
 <p>При совпадении имени текстура заменится. Экспортируется записанная версия.</p>
 <div class="row"><button id="png">PNG ↓</button><button id="dds">DDS ↓</button><button id="trash">Удалить</button><button id="save" class="primary">Сохранить TXD</button><button id="embed">Вернуть в IMG</button></div></div>
 </section></div>`
 let mode='img',img=[],dict=[],ik='',tk='',preview=null,page=0
 function draw(){
  $('#binary').textContent=''
  const a=mode==='img'
  $('#arch').classList.toggle('on',a);$('#dict').classList.toggle('on',!a)
  $('#ia').hidden=!a;$('#ta').hidden=a
  $('#selection').textContent=(a?ik:tk)||(a?'Архив GTA':'Словарь текстур')
  const key=$('#filter').value.toLowerCase(),rows=(a?img:dict.map(n=>[n])).filter(([n])=>n.toLowerCase().includes(key))
  const pages=Math.max(1,Math.ceil(rows.length/100));page=Math.min(Math.max(page,0),pages-1)
  $('#page').textContent=(page+1)+' / '+pages;$('#total').textContent=rows.length+' записей'
  $('#items').replaceChildren(...rows.slice(page*100,page*100+100).map(([n,len])=>{
   const b=document.createElement('button');b.textContent=n
   b.classList.toggle('on',(a?ik:tk)===n)
   if(a){const s=document.createElement('small');s.textContent=(len/1024).toFixed(1)+' КиБ';b.append(s)}
   b.onclick=guard(async()=>{if(a)ik=n;else show(canvas(await call('tex',{name:n})),n);draw()})
   return b
  }))
 }
 function show(el,n){
  tk=n;preview=el;$('#texname').value=n
  $('#print').replaceChildren(...(el?[el]:[]));$('#w').value=el?.width||'';$('#h').value=el?.height||''
 }
 let names=[],activeTex,chosen
 function pageMode(p){
  $('.grid').hidden=p!=='edit';$('#mobilePanel').hidden=p!=='db';$('#mapPanel').hidden=p!=='map'
  $('#world').classList.toggle('on',p==='map');$('#mobile').classList.toggle('on',p==='db')
  if(p!=='edit')for(const b of [$('#arch'),$('#dict')])b.classList.remove('on')
 }
 function dbList(){
  const found=names.filter(n=>n.toLowerCase().includes($('#searchDB').value.toLowerCase()))
  $('#dbtotal').textContent=' '+found.length+' записей'+(found.length>500?' · первые 500, уточните поиск':'')
  $('#dblist').replaceChildren(...found.slice(0,500).map(n=>{
   const b=document.createElement('button');b.textContent=n
   b.onclick=guard(async()=>{activeTex=null;$('#dbpic').replaceChildren();const el=await texture(n);activeTex=el;chosen=n;$('#dbpic').replaceChildren(el)})
   return b
  }))
 }
 $('#searchDB').oninput=dbList
 click('#mobile',()=>pageMode('db'))
 click('#dbopen',async()=>{const files=await pick(true);if(files.length){names=await call('mobile',{files});$('#dbpic').replaceChildren();activeTex=null;$('#searchDB').value='';dbList()}})
 click('#copytex',()=>{show(required(activeTex),chosen);tab('txd');toast('Нажмите «Записать в TXD»')})
 const map=mapTool(()=>names,files=>load(files))
 click('#world',()=>{pageMode('map');map()})
 function tab(m){pageMode('edit');mode=m;page=0;$('#filter').value='';draw()}
 function required(k){if(!k)throw Error('Сначала выберите запись');return k}
 function archive(res,reset=false){img=res.files;if(reset){ik='';$('#ver').value=res.version}draw()}
 async function load(files){
  if(files.some(f=>/\.(txt|dat|toc|tmb|dxt|etc|pvr|unc)$/i.test(f))&&!files.some(f=>/\.img$/i.test(f))){
   names=await call('mobile',{files});activeTex=null;$('#dbpic').replaceChildren();pageMode('db');dbList();return
  }
  if(mode==='img'||files.some(f=>/\.img$/i.test(f))){
   mode='img'
   const file=files.find(x=>/\.img$/i.test(x)),dir=files.find(x=>/\.dir$/i.test(x))
   if(files.length&&!file)throw Error('Выберите архив .img')
   archive(await call('img',{file,dir}),true)
  }else{dict=await call('txd',{file:files[0]});show(null,'')}
  tab(mode)
 }
 click('#arch',()=>tab('img'));click('#dict',()=>tab('txd'))
 click('#prev',()=>{page--;draw()});click('#next',()=>{page++;draw()})
 $('#filter').oninput=()=>{page=0;draw()}
 click('#open',async()=>{const files=await pick(true);if(files.length)await load(files)})
 click('#new',()=>load([]))
 click('#add',async()=>{for(const file of await pick(true))archive(await call('put',{name:basename(file),file,replace:false}))})
 click('#replace',async()=>{required(ik);const file=await pick();if(file)archive(await call('put',{name:ik,file,replace:true}))})
 click('#peek',async()=>{
  const [size,hex]=await call('preview',{name:required(ik)})
  const rows=(hex.match(/.{1,32}/g)||[]).map((line,i)=>{
   const data=line.match(/../g)
   return (16*i).toString(16).padStart(4,'0')+'   '+data.join(' ')+'    '+data.map(x=>String.fromCharCode(parseInt(x,16)).replace(/[^ -~]/g,'.')).join('')
  })
  $('#binary').textContent=ik+' · '+size+' байт\n'+rows.join('\n')
 })
 click('#extract',async()=>save(await call('extract',{name:required(ik)})))
 click('#remove',async()=>{const res=await call('delete',{name:required(ik)});ik='';archive(res)})
 click('#inside',async()=>{dict=await call('txd',{embedded:true,name:required(ik)});show(null,'');tab('txd')})
 click('#build',async()=>{for(const name of await call('build',{version:+$('#ver').value}))await save(name)})
 click('#import',async()=>{
  const file=await pick();if(!file)return
  const n=basename(file).replace(/\.[^.]+$/,'')
  show(/\.dds$/i.test(file)?canvas(await call('dds',{file})):await png(file),n);draw()
 })
 function edit(flip,light=100){
  const src=required(preview),el=document.createElement('canvas')
  el.width=+$('#w').value;el.height=+$('#h').value
  if(!el.width||!el.height||Math.max(el.width,el.height)>4096)throw Error('От 1 до 4096 пикселей')
  const ctx=el.getContext('2d');if(flip){ctx.translate(el.width,0);ctx.scale(-1,1)}
  ctx.filter='brightness('+light+'%)';ctx.drawImage(src,0,0,el.width,el.height);show(el,$('#texname').value)
 }
 click('#flip',()=>edit(true));click('#resize',()=>edit(false));click('#bright',()=>edit(false,115));click('#dark',()=>edit(false,85))
 click('#set',async()=>{
  const {width:w,height:h}=required(preview),name=required($('#texname').value.trim())
  dict=await call('set',{name,w,h,raw:encode(preview.getContext('2d').getImageData(0,0,w,h).data)})
  tk=name;draw();toast('Текстура записана')
 })
 click('#trash',async()=>{dict=await call('deltex',{name:required(tk)});show(null,'');draw()})
 click('#png',async()=>save(await call('save-png',{name:tk,raw:canvas(await call('tex',{name:required(tk)})).toDataURL().split(',')[1]})))
 click('#dds',async()=>save(await call('save-dds',{name:required(tk)})))
 click('#save',async()=>save(await call('save-txd')))
 click('#embed',async()=>{archive(await call('embed'));tab('img');toast('TXD заменён. Пересоберите архив')})
 draw()
}
