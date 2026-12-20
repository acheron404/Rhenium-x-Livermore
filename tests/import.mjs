import assert from 'node:assert/strict'
import {parseAsset,merge,split,limit} from '../web/import.mjs'
import fs from 'node:fs'
const obj=fs.readFileSync(new URL('pack.obj',import.meta.url))
const [item]=await parseAsset('pack.obj',obj.buffer.slice(obj.byteOffset,obj.byteOffset+obj.byteLength))
assert.equal(item.f.length,6);assert.equal(item.uv[0].length,12)
assert.equal(split(merge(item,item)).length,2);assert.throws(()=>limit(65536))
if(process.argv.includes('--json'))console.log(JSON.stringify(item))
