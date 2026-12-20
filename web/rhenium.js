import * as T from 'three'
import {OrbitControls} from 'three/addons/controls/OrbitControls.js'
import {TransformControls} from 'three/addons/controls/TransformControls.js'
import {parseAsset,readMesh,toGeometry,merge,split,limit} from './import.mjs'
import {$,call,click,guard,pick,save,toast,bytes,basename,canvas,png,options} from './common.js'

export async function rhenium(){
 $('main').innerHTML=`<nav>
 <button id="open" class="primary">Открыть DFF</button><button id="import">＋ Модель</button>
 <select id="version"><option value="SA">SA 3.6.0.3</option><option value="VC3">VC 3.4.0.3</option><option value="VC5">VC 3.4.0.5</option></select>
 <button id="export">Экспорт DFF</button><button id="new">Очистить</button></nav>
 <div class="stage"><div><div class="tools">
 <select id="shade"><option>Solid</option><option>Wireframe</option><option>Material Preview</option><option>Vertex Colors</option><option>Night Colors</option></select>
 <button data-mode="translate" class="on">Move</button><button data-mode="rotate">Rotate</button><button data-mode="scale">Scale</button>
 <button id="fit">В кадр</button><button id="bones" class="on">Кости</button></div>
 <div id="scaling" hidden><button id="smaller">−</button> <input type="range" id="factor" min="-4" max="4" step="0.01" value="0" aria-label="Масштаб"> <button id="bigger">+</button> <button id="unity">1×</button></div>
 <div id="view"><span id="stat"></span></div></div>
 <aside class="panel"><h2>Сцена</h2><select id="objects"></select>
 <div class="row"><button id="mesh">Редактировать меш</button><button id="apply">Применить</button></div>
 <small id="target"></small><div class="row" id="xyz"><input type="number" step="0.01" aria-label="X"><input type="number" step="0.01" aria-label="Y"><input type="number" step="0.01" aria-label="Z"></div>
 <h3>Привязка</h3><select id="bone"></select><div class="row"><select id="binding"><option value="skin">Skin-вес · 1.0</option><option value="frame">Frame-узел</option></select></div>
 <div class="row"><button id="attach" class="primary">Прикрепить к кости</button><button id="detach">Снять</button></div>
 <small id="link"></small>
 <h3>Иерархия Frame / HAnim</h3><div id="tree" class="list"></div>
 <div class="row"><input id="fname" placeholder="Имя узла" maxlength="31"><button id="rename">Назвать</button></div>
 <select id="parent"></select><div class="row"><button id="reparent">Изменить родителя</button></div>
 <h3>Геометрия</h3><select id="second"></select>
 <div class="row"><button id="join">Объединить</button><button id="split">Разделить</button><button id="flip">Флип нормалей</button><button id="norm">Нормали</button><button id="remove">Удалить</button></div>
 <h3>Материалы</h3><select id="material"></select><div class="row"><input type="color" id="color"><label>Alpha</label><input type="range" id="alpha" min="0" max="255"></div>
 <div class="row"><label>Specular</label><input type="range" id="spec" min="0" max="1" step=".01"></div>
 <div class="row"><label>Reflection</label><input type="range" id="refl" min="0" max="1" step=".01"></div>
 <div class="row"><input id="diffuse" placeholder="Имя текстуры" maxlength="31"><button id="png">PNG</button><button id="txd">TXD</button></div>
 <div class="row"><select id="textures"></select><button id="map">Назначить текстуру</button></div>
 <p>Один палец вращает камеру, два меняют масштаб и смещают её. Оси X, Y, Z перемещают выделенный объект. Для импорта glTF выберите также BIN и изображения.</p></aside></div>`
 const stage=$('#view')
 const renderer=new T.WebGLRenderer({antialias:true,alpha:false})
 renderer.setPixelRatio(Math.min(devicePixelRatio,2));stage.prepend(renderer.domElement)
 const scene=new T.Scene(),cam=new T.PerspectiveCamera(45,1,.001,5000)
 scene.background=new T.Color(0x19181d)
 cam.up.set(0,0,1);cam.position.set(3,-4,2.5)
 const orbit=new OrbitControls(cam,renderer.domElement)
 const gizmo=new TransformControls(cam,renderer.domElement)
 gizmo.addEventListener('mouseUp',()=>{
  if(target&&gizmo.mode==='scale'){
   for(const axis of 'xyz')if(!Number.isFinite(target.scale[axis])||Math.abs(target.scale[axis])<.0001)target.scale[axis]=1
   fields();redraw()
  }
 })
 gizmo.setSize(.8);scene.add(gizmo.getHelper())
 gizmo.addEventListener('dragging-changed',e=>orbit.enabled=!e.value)
 const grid=new T.GridHelper(40,80,0x743345,0x302e36)
 grid.rotation.x=Math.PI/2;scene.add(grid)
 const sun=new T.DirectionalLight(0xfffaf6,2.1);sun.position.set(3,-4,5)
 scene.add(sun,new T.HemisphereLight(0xfff0f6,0x96798b,1.65))
 const lines=new T.LineSegments(new T.BufferGeometry(),new T.LineBasicMaterial({color:0xff5674,depthTest:false,transparent:true}))
 lines.renderOrder=20;scene.add(lines)
 const ray=new T.Raycaster()
 let doc,frames=[],objects=[],selected,target,mi=0,requested=false
 const maps=new Map()
 function redraw(){
  if(requested)return
  requested=true
  requestAnimationFrame(()=>{
   requested=false
   const points=[]
   for(const f of frames)if(f.parent&&f.parent!==scene&&f.userData.bone!=null)
    points.push(f.getWorldPosition(new T.Vector3()),f.parent.getWorldPosition(new T.Vector3()))
   if(points.length){
    if(lines.geometry.getAttribute('position')?.count!==points.length){lines.geometry.dispose();lines.geometry=new T.BufferGeometry()}
    lines.geometry.setFromPoints(points);lines.geometry.computeBoundingSphere()
   }
   lines.visible=Boolean(points.length)&&$('#bones').classList.contains('on')
   renderer.render(scene,cam)
  })
 }
 function resize(){
  const w=stage.clientWidth,h=stage.clientHeight
  if(!w||!h)return
  renderer.setSize(w,h,false);cam.aspect=w/h;cam.updateProjectionMatrix();redraw()
 }
 new ResizeObserver(resize).observe(stage);resize()
 orbit.addEventListener('change',redraw);gizmo.addEventListener('change',redraw)
 gizmo.addEventListener('objectChange',()=>{fields();redraw()})
 function frameAll(){
  const box=new T.Box3()
  objects.forEach(m=>box.expandByObject(m))
  const center=box.getCenter(new T.Vector3()),r=box.getSize(new T.Vector3()).length()||3
  orbit.target.copy(center)
  cam.position.copy(center).add(new T.Vector3(.55,-1,.4).multiplyScalar(r*1.25/Math.min(1,cam.aspect)))
  cam.far=Math.max(5000,r*100);cam.near=Math.max(.0001,r/5000);cam.updateProjectionMatrix()
  orbit.update();redraw()
 }
 function shade(obj){
  const d=obj.userData,mode=$('#shade').value
  const cols=mode==='Night Colors'?d.night:d.day
  const show=mode.endsWith('Colors')&&!!cols?.length
  if(show)obj.geometry.setAttribute('color',new T.Uint8BufferAttribute(cols,4,true))
  else obj.geometry.deleteAttribute('color')
  if(obj.material)for(const m of [obj.material].flat())m.dispose()
  obj.material=d.mats.map(m=>{
   const preview=mode==='Material Preview'
   const c=preview?m.color:[194,191,202,255]
   const attrs={side:T.DoubleSide,color:show?0xffffff:new T.Color().setRGB(c[0]/255,c[1]/255,c[2]/255,T.SRGBColorSpace),
    opacity:c[3]/255,transparent:preview||show,wireframe:mode==='Wireframe',vertexColors:show,
    map:preview?maps.get(m.tex)||null:null}
   return show?new T.MeshBasicMaterial(attrs):new T.MeshStandardMaterial({...attrs,
    roughness:preview?Math.max(.04,1-m.spec):.72,metalness:preview?m.refl:0,
    emissive:obj===selected?0x320810:0})
  })
  redraw()
 }
 function showMaterial(){
  const m=selected?.userData.mats[mi];if(!m)return
  $('#color').value='#'+m.color.slice(0,3).map(x=>x.toString(16).padStart(2,'0')).join('')
  $('#alpha').value=m.color[3];$('#spec').value=m.spec;$('#refl').value=m.refl
  $('#diffuse').value=m.tex
 }
 function preview(){ $('#shade').value='Material Preview';objects.forEach(shade) }
 for(const id of ['color','alpha','spec','refl','diffuse'])$('#'+id).oninput=()=>{
  const m=selected?.userData.mats[mi];if(!m)return
  m.color=$('#color').value.slice(1).match(/../g).map(x=>parseInt(x,16)).concat(+$('#alpha').value)
  m.spec=+$('#spec').value;m.refl=+$('#refl').value;m.tex=$('#diffuse').value;preview()
 }
 $('#material').onchange=e=>{mi=+e.target.value;showMaterial()}
 function texture(el,name){
  const m=selected?.userData.mats[mi];if(!m)throw Error('Выберите меш')
  name=name.slice(0,31)
  const t=new T.CanvasTexture(el);t.colorSpace=T.SRGBColorSpace;t.flipY=false;t.wrapS=t.wrapT=T.RepeatWrapping
  maps.get(name)?.dispose();maps.set(name,t);m.tex=name;showMaterial();preview()
  toast('В DFF записывается имя. Изображение храните в TXD.')
 }
 click('#png',async()=>{const file=await pick();if(file)texture(await png(file),basename(file).replace(/\.png$/i,''))})
 click('#txd',async()=>{const file=await pick();if(file)options($('#textures'),(await call('txd',{file})).map(s=>[s,s]))})
 click('#map',async()=>{const name=$('#textures').value;texture(canvas(await call('tex',{name})),name)})
 function add(d){
  limit(d.v.length/3)
  const g=toGeometry(d),rig=d.rig
  const m=rig?new T.SkinnedMesh(g):new T.Mesh(g)
  if(rig){
   const skeleton=new T.Skeleton(rig.frames.map(i=>frames[i]),rig.bind.map(v=>new T.Matrix4().fromArray(v)))
   g.setAttribute('skinIndex',new T.Uint16BufferAttribute(rig.indices,4))
   g.setAttribute('skinWeight',new T.Float32BufferAttribute(rig.weights,4))
   m.bind(skeleton,new T.Matrix4())
   // Cancel only the parent frame. AttachedBindMode cancels local scale too.
   m.bindMode=T.DetachedBindMode
   const update=m.updateMatrixWorld
   m.updateMatrixWorld=function(force){
    if(this.parent)this.bindMatrix.copy(this.parent.matrixWorld)
    update.call(this,force)
   }
   m.frustumCulled=false
   delete d.rig
  }
  m.userData=d;m.name=d.name
  const parent=d.atomic!=null?frames[d.frame]:scene
  if(!parent)throw Error('Не найден Frame')
  parent.add(m);objects.push(m);shade(m);return m
 }
 function remove(m){
  m.removeFromParent();m.skeleton?.dispose();m.geometry.dispose();m.material.forEach(a=>a.dispose());objects=objects.filter(x=>x!==m)
 }
 function tree(){
  const labels=frames.map((f,i)=>[i,f.name+(f.userData.bone!=null?' · ID '+f.userData.bone:'')])
  const saved=$('#bone').value
  options($('#bone'),labels.filter(([i])=>frames[i].userData.bone!=null))
  if(saved!==''&&frames[+saved]?.userData.bone!=null)$('#bone').value=saved
  options($('#parent'),[[-1,'Корневой узел'],...labels])
  const children=[]
  function visit(parent,depth){
   for(const f of parent.children)if(frames.includes(f)){
    const i=frames.indexOf(f),b=document.createElement('button')
    b.textContent=labels[i][1];b.style.paddingLeft=(9+depth*11)+'px'
    b.onclick=()=>focus(f);b.classList.toggle('on',target===f);children.push(b);visit(f,depth+1)
   }
  }
  visit(scene,0);$('#tree').replaceChildren(...children)
 }
 const inputs=Array.from(document.querySelectorAll('#xyz input'))
 function attr(){return {translate:'position',rotate:'rotation',scale:'scale'}[gizmo.mode]}
 function fields(){
  $('#scaling').hidden=!target||gizmo.mode!=='scale'
  if(!target)return
  if(gizmo.mode==='scale')$('#factor').value=Math.log2(Math.abs(target.scale.x)||1)
  $('#target').textContent=target.name+' · '+({position:'Координаты',rotation:'Поворот',scale:'Масштаб'}[attr()])+(gizmo.mode==='rotate'?' (°)':'')
  inputs.forEach((el,i)=>el.value=(target[attr()]['xyz'[i]]*(gizmo.mode==='rotate'?180/Math.PI:1)).toFixed(4))
 }
 inputs.forEach((el,i)=>el.onchange=()=>{
  if(!target)return
  if(!el.value||!Number.isFinite(+el.value)||(attr()==='scale'&&Math.abs(+el.value)<.0001)){fields();return}
  target[attr()]['xyz'[i]]=Number(el.value)*(gizmo.mode==='rotate'?Math.PI/180:1);fields();redraw()
 })
 function scaleBy(k){
  if(!target)return
  target.scale.multiplyScalar(k);target.updateMatrixWorld(true);fields();redraw()
 }
 $('#factor').oninput=e=>scaleBy(2**Number(e.target.value)/(Math.abs(target.scale.x)||1))
 click('#smaller',()=>scaleBy(.8));click('#bigger',()=>scaleBy(1.25))
 click('#unity',()=>{if(target){target.scale.setScalar(1);fields();redraw()}})
 function focus(t){
  target=t;gizmo.detach()
  if(t)gizmo.attach(t)
  else $('#target').textContent=''
  tree();fields()
  if(frames.includes(t)){
   $('#fname').value=t.name;$('#parent').value=frames.indexOf(t.parent)
   if(t.userData.bone!=null)$('#bone').value=frames.indexOf(t)
  }
  redraw()
 }
 function select(m){
  selected=m;mi=0
  const list=objects.map((o,i)=>[i,(i+1)+' · '+o.name+(o.userData.skin?'  / Skin':'')])
  options($('#objects'),list);options($('#second'),list.filter(([i])=>objects[i]!==m))
  $('#objects').value=objects.indexOf(m)
  options($('#material'),(m?.userData.mats||[]).map((d,i)=>[i,'Материал '+(i+1)+' · '+(d.tex||'цвет')]))
  const d=m?.userData
  $('#stat').textContent=d?[d.v.length/3+' вершин',d.ids.length+' △',d.mats.length+' мат.',d.uv.length+' UV'].join('  ·  '):'Откройте DFF или добавьте модель'
  $('#link').textContent=d?.attach?frames[d.attach.frame].name+' / '+d.attach.mode:''
  focus(m);objects.forEach(shade);showMaterial()
 }
 async function open(file){
  const next=await call('scene',{file})
  objects.slice().forEach(remove);frames.forEach(f=>f.removeFromParent())
  doc=next;maps.forEach(t=>t.dispose());maps.clear()
  frames=doc.frames.map(d=>{
   const f=new T.Bone();f.name=d.name;f.userData=d
   new T.Matrix4().fromArray(d.m).decompose(f.position,f.quaternion,f.scale)
   return f
  })
  frames.forEach((f,i)=>(frames[doc.frames[i].parent]||scene).add(f))
  doc.meshes.forEach(add);select(objects[0]);frameAll()
  if(doc.clumps>1)toast('Редактируется первый Clump')
 }
 function external(m){
  if(!m||m.userData.atomic!=null)throw Error('Операция доступна для добавленных моделей')
  return m
 }
 function editable(m){
  if(!m||m.userData.skin)throw Error('Для этой операции нужен меш без Skin PLG')
  if(m.userData.attach)throw Error('Сначала снимите привязку')
  return m
 }
 function bake(m){
  m.updateWorldMatrix(true,false)
  const g=m.geometry.clone().applyMatrix4(m.matrixWorld)
  const d={...m.userData,f:m.userData.f.slice(),v:Array.from(g.attributes.position.array),normals:Array.from(g.attributes.normal.array)}
  delete d.attach
  if(m.matrixWorld.determinant()<0)for(let i=0;i<d.f.length;i+=3)[d.f[i],d.f[i+1]]=[d.f[i+1],d.f[i]]
  return d
 }
 click('#open',async()=>{const f=await pick();if(f)await open(f)})
 click('#new',()=>open())
 click('#fit',frameAll);click('#mesh',()=>focus(selected))
 click('#bones',()=>{$('#bones').classList.toggle('on');redraw()})
 click('#import',async()=>{
  const files=await pick(true);if(!files.length)return
  const side=Object.create(null),items=[]
  for(const file of files)if(!/\.(obj|gltf|glb|dae|fbx)$/i.test(file))side[basename(file)]=await call('read',{file})
  for(const file of files)if(/\.(obj|gltf|glb|dae|fbx)$/i.test(file))
    items.push(...await parseAsset(basename(file),bytes(await call('read',{file})).buffer,side))
  if(!items.length)throw Error('Выберите OBJ, FBX, DAE, GLB или glTF')
  items.forEach(add);select(objects.at(-1));frameAll()
 })
 click('#export',async()=>{
  scene.updateMatrixWorld(true)
  const data={
   frames:frames.map(f=>({name:f.name,m:f.matrix.toArray(),parent:frames.indexOf(f.parent)})),
   meshes:objects.map(m=>({...m.userData,world:m.matrixWorld.toArray(),normals:Array.from(m.geometry.attributes.normal.array)}))
  }
  await save(await call('export',{scene:data,version:$('#version').value}))
 })
 click('#attach',()=>{
  const m=external(selected),index=$('#bone').value
  if(index==='')throw Error('Откройте DFF со скелетом HAnim')
  if($('#binding').value==='skin'&&!objects.some(o=>o.userData.skin))throw Error('Нет Skin PLG. Выберите Frame-узел')
  frames[+index].attach(m);m.userData.attach={frame:+index,mode:$('#binding').value};select(m);toast('Привязка · '+frames[+index].name)
 })
 click('#detach',()=>{const m=external(selected);scene.attach(m);delete m.userData.attach;select(m)})
 click('#rename',()=>{
  if(!frames.includes(target)||!$('#fname').value.trim())throw Error('Выберите узел в дереве и введите имя')
  target.name=$('#fname').value.trim();focus(target)
 })
 click('#reparent',()=>{
  if(!frames.includes(target))throw Error('Выберите Frame в дереве')
  const p=frames[+$('#parent').value]||scene
  for(let f=p;f;f=f.parent)if(f===target)throw Error('Цикл в дереве')
  if(p!==scene&&frames.indexOf(p)>=frames.indexOf(target))throw Error('Родитель должен идти раньше дочернего Frame')
  p.attach(target);focus(target)
 })
 click('#apply',()=>{
  if(!selected||target!==selected)throw Error('Нажмите «Редактировать меш»')
  const g=selected.geometry
  selected.updateMatrix();g.applyMatrix4(selected.matrix)
  selected.userData.v=Array.from(g.attributes.position.array)
  selected.position.set(0,0,0);selected.quaternion.identity();selected.scale.setScalar(1);focus(selected)
 })
 click('#flip',()=>{
  if(!selected)return
  const f=selected.userData.f
  for(let i=0;i<f.length;i+=3)[f[i],f[i+1]]=[f[i+1],f[i]]
  selected.geometry.setIndex(f);selected.geometry.computeVertexNormals();redraw()
 })
 click('#norm',()=>{selected?.geometry.computeVertexNormals();redraw()})
 click('#join',()=>{
  const a=editable(selected),b=editable(objects[+$('#second').value])
  if(a===b)throw Error('Выберите второй объект')
  const d=merge(bake(a),bake(b));remove(a);remove(b);select(add(d))
 })
 click('#split',()=>{const list=split(bake(editable(selected)));remove(selected);list.forEach(add);select(objects.at(-1))})
 click('#remove',()=>{remove(external(selected));select(objects[0])})
 document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{
  if(b.dataset.mode==='scale'&&selected&&target!==selected)focus(selected)
  gizmo.setMode(b.dataset.mode);document.querySelectorAll('[data-mode]').forEach(x=>x.classList.toggle('on',x===b));fields();redraw()
 })
 $('#objects').onchange=()=>select(objects[+$('#objects').value])
 $('#shade').onchange=()=>objects.forEach(shade)
 let start
 renderer.domElement.addEventListener('pointerdown',e=>{start=[e.clientX,e.clientY]})
 renderer.domElement.addEventListener('pointerup',e=>{
  if(!start||Math.hypot(e.clientX-start[0],e.clientY-start[1])>4)return
  const rect=renderer.domElement.getBoundingClientRect()
  ray.setFromCamera(new T.Vector2((e.clientX-rect.left)/rect.width*2-1,1-(e.clientY-rect.top)/rect.height*2),cam)
  const hit=ray.intersectObjects(objects,false)[0];if(hit)select(hit.object)
 })
 await open()
}
