import factory from '../dist/binding.mjs'
import wasmBinary from '../node_modules/texture2ddecoder.js/dist/wasm/texture2ddecoder.wasm'
import {canvas,bytes,call} from './common.js'
let instance
export async function texture(name,op='mobile-read'){
 const pic=await call(op,{name})
 if(!pic.codec)return canvas(pic)
 const {w,h,codec}=pic
 const decoder=await(instance??=factory({wasmBinary,locateFile:f=>f}))
 const data=bytes(pic.raw)
 const rgba=codec.startsWith('Pvrtc')?decoder.decodePvrtc(data,w,h,codec==='Pvrtc2'):decoder['decode'+codec](data,w,h)
 if(rgba.length!==w*h*4)throw Error('Ошибка декодирования '+codec)
 for(let i=0;i<rgba.length;i+=4){const b=rgba[i];rgba[i]=rgba[i+2];rgba[i+2]=b}
 const c=document.createElement('canvas');c.width=w;c.height=h
 c.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(rgba),w,h),0,0)
 return c
}
