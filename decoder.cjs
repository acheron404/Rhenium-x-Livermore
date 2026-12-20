// Static invokers for Emscripten 1.1.0 bindings in a WebView with eval disabled.
const fs=require('fs')
let s=fs.readFileSync('node_modules/texture2ddecoder.js/dist/wasm/texture2ddecoder.js','utf8')
function patch(start,end,code){
 const a=s.indexOf(start),b=s.indexOf(end,a)
 if(a<0||b<0)throw Error('Unsupported decoder bindings')
 s=s.slice(0,a)+code+s.slice(b)
}
patch('var closureArgs=[humanName','var ensureOverloadTable',`
 return function(...args){
  const dt=[],wired=[]
  try{
   if(isClassMethodFunc)wired.push(instType.toWireType(dt,this))
   for(let i=2;i<argCount;i++)wired.push(argTypes[i].toWireType(dt,args[i-2]))
   const out=cppInvokerFunc(cppTargetFunc,...wired)
   if(returns)return retType.fromWireType(out)
  }finally{runDestructors(dt)}
 }
}`)
patch('var captures={toValue:Emval.toValue}', 'var functionName=\x60methodCaller',`
 var invokerFunction=function(handle,methodName,destructorsRef,ptr){
  const a=argFromPtr.map((fn,i)=>fn(ptr+i*8)),o=kind===3?null:Emval.toValue(handle)
  const result=kind===2?new o(...a):kind===1?o[getStringOrSymbol(methodName)](...a):kind===0?o(...a):a[a.length-1]
  if(!retType.isVoid)return emval_returnValue(toReturnWire,destructorsRef,result)
 };`)
fs.writeFileSync('dist/binding.mjs',s)
