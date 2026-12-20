// One-time creation of master artwork from Pulse's header vector. Not called by builds.
const fs=require('fs'),{Resvg}=require('@resvg/resvg-js')
const dir='assets/branding/'
function mix(a,b,p){return '#'+[1,3,5].map(i=>Math.round(parseInt(a.slice(i,i+2),16)*(1-p)+parseInt(b.slice(i,i+2),16)*p).toString(16).padStart(2,'0')).join('')}
const red='#9E1B32',white='#FFFFFF'
const bg=mix(mix('#1F0A0E',red,.30),'#000000',.50)
const mark=fs.readFileSync(dir+'pulse.svg','utf8').replaceAll('#00030C',bg).replaceAll('#7A7A7A',mix(red,white,.22)).replaceAll('#FFFFFF',mix(mix(red,white,.52),white,.68))
for(const [k,v] of Object.entries({rhenium:mark}))fs.writeFileSync(dir+k+'_icon.png',new Resvg(v,{fitTo:{mode:'width',value:1024}}).render().asPng())
