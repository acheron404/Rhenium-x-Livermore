const fs=require('fs'),{Resvg}=require('@resvg/resvg-js')
const make=p=>fs.mkdirSync(p,{recursive:true})
make('dist')
for (const a of ['livermore','rhenium']){
    const icon=a+'_icon.png',src='assets/branding/'+icon
    fs.copyFileSync(src,'dist/'+icon)
    const data=fs.readFileSync(src).toString('base64')
    for (const [density,size] of Object.entries({mdpi:48,hdpi:72,xhdpi:96,xxhdpi:144,xxxhdpi:192})){
        const dir='android/app/src/'+a+'/res/mipmap-'+density
        make(dir)
        const svg='<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1024" height="1024"><image width="1024" height="1024" xlink:href="data:image/png;base64,'+data+'"/></svg>'
        fs.writeFileSync(dir+'/ic_launcher.png',new Resvg(svg,{fitTo:{mode:'width',value:size}}).render().asPng())
    }
}
for(const p of ['index.html','style.css'])fs.copyFileSync('web/'+p,'dist/'+p)
require('./decoder.cjs')
require('esbuild').buildSync({loader:{'.wasm':'binary'},external:['node:module'],define:{'import.meta.url':'document.baseURI'},entryPoints:['web/main.js'],bundle:true,minify:true,outfile:'dist/app.js',target:'chrome100',legalComments:'inline'})
fs.unlinkSync('dist/binding.mjs')
const key=process.env.LICENSE_PUBLIC_KEY||''
if(key && !/^[A-Za-z0-9+/]{43}=$/.test(key))throw Error('LICENSE_PUBLIC_KEY')
fs.writeFileSync('dist/key.txt',key)
const licenseApi=(process.env.LICENSE_API_URL||'https://158.180.41.136/license-api/v1').replace(/[/]+$/,'')
if(!/^https:\/\/[a-zA-Z0-9.-]+(:[0-9]+)?\/license-api\/v1$/.test(licenseApi))throw Error('LICENSE_API_URL')
fs.writeFileSync('dist/license-api.txt',licenseApi+'/')
for(const path of ['LICENSE','NOTICE.md'])fs.copyFileSync(path,'dist/'+path)
fs.cpSync('notices','dist/notices',{recursive:true})
for(const [from,to] of [['dist','assets'],['core','python/core']]){
    const d='android/app/src/main/'+to
    fs.rmSync(d,{force:true,recursive:true})
    make(d)
    fs.cpSync(from,d,{recursive:true,filter:p=>!p.includes('__pycache__')&&!p.endsWith('desktop.html')})
}
// pywebview 6.2 defines the exposed API with new Function, only for the local Windows page.
fs.writeFileSync('dist/desktop.html',fs.readFileSync('web/index.html','utf8').replace("script-src 'self'","script-src 'self' 'unsafe-eval'"))
