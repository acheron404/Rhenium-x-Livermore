import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {toGeometry} from './import.mjs'
import {$,pick,call,click,toast,options} from './common.js'
import {texture} from './mobile.js'
export function mapTool(mobile,load){
 $('#mapPanel').innerHTML=`<div class="row"><button id="mapImg" class="primary">Открыть IMG</button><button id="mapCurrent">Текущий IMG</button><button id="mapIPL">Добавить IPL / IDE</button><button id="mapTXD">Подключить TXD / TexDB</button></div>
 <p>Для расстановки нужны IPL и, для бинарного IPL, таблица IDE. Без координат модели выводятся сеткой. Для IMG v1 выберите также DIR.</p>
 <div class="row"><input id="mapFilter" placeholder="Имя модели"><select id="mapSelect"></select><button id="one">Показать модель</button><button id="before">‹</button><button id="after">›</button><button id="center">В кадр</button><label><input type="checkbox" id="textured" checked> Текстуры</label></div>
 <p id="mapInfo">Откройте архив</p><div id="mapCanvas"></div>`
 let renderer,cam,orbit,scene,root,index,extra=[],page=0,ext=[],external='',current=[],running=false
 const step=24
 function draw(){renderer.render(scene,cam)}
 function fit(){
  const box=new T.Box3().setFromObject(root)
  if(box.isEmpty())return
  const center=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3()).length()||1
  cam.near=size/5000;cam.far=size*60;cam.updateProjectionMatrix()
  cam.position.copy(center).addScaledVector(new T.Vector3(.7,-1,.9),size/Math.min(1,cam.aspect))
  orbit.target.copy(center);orbit.update();draw()
 }
 function clear(){
  const disposed=new Set()
  root.traverse(m=>{if(m.geometry){m.geometry.dispose();for(const mat of [m.material].flat()){if(mat.map&&!disposed.has(mat.map)){disposed.add(mat.map);mat.map.dispose()}mat.dispose()}}})
  root.clear()
 }
 function filter(){
  const key=$('#mapFilter').value.toLowerCase()
  current=index.names.filter(n=>n.includes(key));page=0
  options($('#mapSelect'),current.slice(0,500).map(n=>[n,n]))
 }
 async function show(single){
  if(running||!index)return
  running=true;clear()
  try{
   const batch=single?[single]:current.slice(page*step,(page+1)*step)
   let skipped=0,total=0,texCount=0,failed=0
   const cache=new Map()
   for(const [j,name] of batch.entries()){
    $('#mapInfo').textContent='Загрузка · '+name
    try{
     const view=await call('map-model',{name})
     const group=new T.Group()
     const fs=view.frames.map(f=>{const node=new T.Group();node.matrixAutoUpdate=false;node.matrix.fromArray(f.m);return node})
     view.frames.forEach((f,i)=>(fs[f.parent]||group).add(fs[i]))
     let local=[]
     if($('#textured').checked)try{local=await call('map-dict',{name})}catch{failed++}
     for(const d of view.meshes){
      const mats=[]
      for(const m of d.mats){
       let map=null
       if(m.tex&&$('#textured').checked){
        const find=a=>a.find(k=>k.toLowerCase()===m.tex.toLowerCase())
        const extName=find(external==='mobile-read'?mobile():ext)
        const id=extName||find(local),key=extName?'ext:'+id:name+':'+id
        if(id)try{
         if(!cache.has(key)&&cache.size<48){
          const el=await texture(id,extName?external:'map-tex')
          let src=el
          if(Math.max(el.width,el.height)>512){
           src=document.createElement('canvas');src.width=src.height=512;src.getContext('2d').drawImage(el,0,0,512,512)
          }
          const t=new T.CanvasTexture(src);t.colorSpace=T.SRGBColorSpace;t.flipY=false;t.wrapS=t.wrapT=T.RepeatWrapping;cache.set(key,t);texCount++
         }
         map=cache.get(key)||null
        }catch{failed++}
       }
       mats.push(new T.MeshLambertMaterial({map,side:T.DoubleSide,alphaTest:.35,color:map?0xffffff:new T.Color(...m.color.slice(0,3).map(c=>c/255))}))
      }
      fs[d.frame].add(new T.Mesh(toGeometry(d),mats))
     }
     if(index.placed){
      for(const tr of view.placements.slice(0,Math.max(0,2000-total))){
       const obj=group.clone();obj.position.fromArray(tr);obj.quaternion.fromArray(tr,3).normalize().conjugate();root.add(obj);total++
      }
     }else{
      const box=new T.Box3().setFromObject(group),size=box.getSize(new T.Vector3()).length()||1
      group.scale.setScalar(8/size);group.position.copy(box.getCenter(new T.Vector3())).multiplyScalar(-8/size)
      group.position.add(new T.Vector3(j%5*9,-Math.floor(j/5)*9,0));root.add(group);total++
     }
    }catch(e){skipped++;console.warn(name,e.message)}
   }
   $('#mapInfo').textContent=(index.placed?'IPL · до 2000 экземпляров':'Каталог DFF')+' · '+(page+1)+' / '+Math.max(1,Math.ceil(current.length/step))+' · объектов '+total+' · текстур '+texCount+' · пропущено DFF '+skipped+' · без модели '+index.missing+' · ошибок текстур '+failed
   fit();draw()
  }finally{running=false}
 }
 async function refresh(){
  index=await call('map',{extra});$('#mapFilter').value='';filter();await show()
 }
 click('#mapImg',async()=>{
  const files=await pick(true);if(!files.length)return
  if(!files.some(f=>/\.img$/i.test(f)))throw Error('Выберите IMG')
  await load(files);$('#world').click();extra=files.filter(f=>/\.(ide|ipl)$/i.test(f));await refresh()
 })
 click('#mapCurrent',async()=>{extra=[];await refresh()})
 click('#mapIPL',async()=>{extra.push(...await pick(true));await refresh()})
 click('#mapTXD',async()=>{
  const files=await pick(true);if(!files.length)return
  if(/\.txd$/i.test(files[0])){ext=await call('map-ext',{file:files[0]});external='map-ext-read'}
  else{await load(files);$('#world').click();external='mobile-read'}
  await show()
 })
 click('#one',()=>show($('#mapSelect').value))
 click('#before',()=>{if(!running&&page>0){page--;return show()}})
 click('#after',()=>{if(!running&&(page+1)*step<current.length){page++;return show()}})
 click('#center',fit);click('#textured',()=>show())
 $('#mapFilter').oninput=()=>{if(index)filter()}
 return ()=>{
  if(renderer)return
  const el=$('#mapCanvas')
  scene=new T.Scene();root=new T.Group();cam=new T.PerspectiveCamera(50,1,.01,50000);cam.up.set(0,0,1);cam.position.set(12,-20,18)
  renderer=new T.WebGLRenderer({antialias:true});renderer.setClearColor(0x101927);el.append(renderer.domElement)
  orbit=new OrbitControls(cam,renderer.domElement);orbit.addEventListener('change',draw)
  const sun=new T.DirectionalLight(0xffffff,2);sun.position.set(5,-3,8)
  scene.add(root,sun,new T.HemisphereLight(0xffffff,0x8595bc,1.8))
  new ResizeObserver(()=>{const w=el.clientWidth,h=el.clientHeight;if(!w||!h)return;renderer.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix();draw()}).observe(el)
 }
}
