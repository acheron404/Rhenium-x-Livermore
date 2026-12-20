import * as T from 'three'
import {OBJLoader} from 'three/addons/loaders/OBJLoader.js'
import {FBXLoader} from 'three/addons/loaders/FBXLoader.js'
import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js'
import {ColladaLoader} from 'three/addons/loaders/ColladaLoader.js'
export const limit=n=>{if(n>65535)throw Error(n+' вершин. Разделите меш до 65 535 вершин на объект')}
export const mat=()=>({color:[230,230,230,255],tex:'',spec:.25,refl:0})
export function toGeometry(d){
 const g=new T.BufferGeometry()
 g.setAttribute('position',new T.Float32BufferAttribute(d.v,3))
 g.setIndex(d.f)
 if(d.normals?.length)g.setAttribute('normal',new T.Float32BufferAttribute(d.normals,3))
 else g.computeVertexNormals()
 d.uv.forEach((u,i)=>g.setAttribute('uv'+(i||''),new T.Float32BufferAttribute(u,2)))
 let start=0
 for(let j=1;j<=d.ids.length;j++)if(d.ids[start]!==d.ids[j]){
  g.addGroup(start*3,(j-start)*3,d.ids[start]);start=j
 }
 return g
}
export function readMesh(obj){
 const g=obj.geometry.clone().applyMatrix4(obj.matrixWorld),n=g.attributes.position.count
 limit(n)
 const array=(a,size)=>Array.from({length:n*size},(_,j)=>a.getComponent(Math.floor(j/size),j%size))
 const f=g.index?Array.from(g.index.array):Array.from({length:n},(_,i)=>i)
 if(!f.length||f.length%3)throw Error('Нет треугольников')
 if(obj.matrixWorld.determinant()<0)for(let i=0;i<f.length;i+=3)[f[i],f[i+1]]=[f[i+1],f[i]]
 g.setIndex(f);g.computeVertexNormals()
 const ids=new Array(f.length/3).fill(0)
 for(const group of g.groups)ids.fill(group.materialIndex||0,group.start/3,(group.start+group.count)/3)
 const mats=[obj.material].flat().map(m=>{
  if(!m?.color)return mat()
  const col=m.color.clone().convertLinearToSRGB().toArray()
  return {...mat(),color:[...col,m.opacity].map(x=>Math.max(0,Math.min(255,Math.round(x*255)))),tex:(m.map?.name||'').split('.')[0].slice(0,31)}
 })
 while(mats.length<=ids.reduce((a,b)=>Math.max(a,b),0))mats.push(mat())
 const uv=[]
 for(let i=0;i<8;i++){
  const u=g.getAttribute('uv'+(i||''));if(!u)break
  uv.push(array(u,2).map((v,j)=>j%2?1-v:v))
 }
 const day=[]
 if(g.attributes.color)for(let i=0;i<n;i++){
  const a=g.attributes.color
  day.push(...[a.getX(i),a.getY(i),a.getZ(i),a.itemSize===4?a.getW(i):1].map(c=>Math.max(0,Math.min(255,Math.round(255*c)))))
 }
 return {name:obj.name||'Accessory',v:array(g.attributes.position,3),normals:array(g.attributes.normal,3),f,ids,mats,uv,day,night:[]}
}
export async function parseAsset(name,data,sidecars={}){
 const manager=new T.LoadingManager()
 manager.setURLModifier(url=>{
  if(/^(blob:|data:)/i.test(url))return url
  const n=decodeURIComponent(url.split(/[\\/]/).pop())
  if(Object.hasOwn(sidecars,n))return 'data:application/octet-stream;base64,'+sidecars[n]
  if(/\.(png|jpe?g|tga|bmp|webp|dds)$/i.test(n))return 'data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs='
  throw Error('Добавьте сопутствующий файл '+n)
 })
 const text=()=>new TextDecoder().decode(data)
 let root
 switch(name.split('.').pop().toLowerCase()){
  case 'obj':root=new OBJLoader(manager).parse(text());break
  case 'fbx':root=new FBXLoader(manager).parse(data,'');break
  case 'dae':root=new ColladaLoader(manager).parse(text(),'').scene;break
  case 'gltf':case 'glb':root=(await new GLTFLoader(manager).parseAsync(data,'')).scene;break
  default:throw Error('Выберите OBJ, FBX, GLB, glTF или DAE')
 }
 root.updateMatrixWorld(true)
 const objects=[]
 root.traverse(obj=>{if(obj.isMesh)objects.push(readMesh(obj))})
 if(!objects.length)throw Error('Мешей не найдено')
 return objects
}
export function split(d){
 const result=[],mid=new Set(d.ids)
 if(mid.size===1&&d.ids.length===1)throw Error('В объекте один треугольник')
 const half=Math.ceil(d.ids.length/2)
 for(const k of (mid.size===1?[0,1]:mid)){
  const v=[],f=[],uv=d.uv.map(()=>[]),day=[],night=[],seen=new Map()
  d.ids.forEach((id,t)=>{
   if((mid.size===1?Number(t>=half):id)!==k)return
   for(const i of d.f.slice(3*t,3*t+3)){
    if(!seen.has(i)){
     seen.set(i,seen.size);v.push(...d.v.slice(i*3,i*3+3))
     uv.forEach((layer,j)=>layer.push(...d.uv[j].slice(i*2,i*2+2)))
     for(const [src,dst] of [[d.day,day],[d.night,night]])if(src?.length)dst.push(...src.slice(i*4,i*4+4))
    }
    f.push(seen.get(i))
   }
  })
  result.push({name:d.name+'.'+k,v,f,uv,day,night,mats:[d.mats[mid.size===1?d.ids[0]:k]],ids:Array(f.length/3).fill(0)})
 }
 return result
}
export function merge(a,b){
 const na=a.v.length/3,nb=b.v.length/3
 limit(na+nb)
 const attr=(arr,n,k,val)=>arr?.length?arr:Array(n*k).fill(val)
 const colors=k=>a[k]?.length||b[k]?.length?attr(a[k],na,4,255).concat(attr(b[k],nb,4,255)):[]
 return {name:a.name,v:a.v.concat(b.v),f:a.f.concat(b.f.map(i=>i+na)),ids:a.ids.concat(b.ids.map(i=>i+a.mats.length)),
 mats:a.mats.concat(b.mats),day:colors('day'),night:colors('night'),
 uv:Array.from({length:Math.max(a.uv.length,b.uv.length)},(_,i)=>attr(a.uv[i],na,2,0).concat(attr(b.uv[i],nb,2,0)))}
}
