// One-time creation of master artwork from Pulse's header vector. Not called by builds.
const fs=require('fs'),{Resvg}=require('@resvg/resvg-js')
const dir='assets/branding/'
function mix(a,b,p){return '#'+[1,3,5].map(i=>Math.round(parseInt(a.slice(i,i+2),16)*(1-p)+parseInt(b.slice(i,i+2),16)*p).toString(16).padStart(2,'0')).join('')}
const red='#9E1B32',white='#FFFFFF'
const bg=mix(mix('#1F0A0E',red,.30),'#000000',.50)
const mark=fs.readFileSync(dir+'pulse.svg','utf8').replaceAll('#00030C',bg).replaceAll('#7A7A7A',mix(red,white,.22)).replaceAll('#FFFFFF',mix(mix(red,white,.52),white,.68))
const monogram='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><rect width="128" height="128" fill="#101725"/><path fill="#9BAFD9" d="M34 26h20v56h48L88 102H34z"/><path fill="#0F7A54" d="M66 26h30L66 69z"/></svg>'
for(const [k,v] of Object.entries({rhenium:mark,livermore:monogram}))fs.writeFileSync(dir+k+'_icon.png',new Resvg(v,{fitTo:{mode:'width',value:1024}}).render().asPng())
