import fs from 'node:fs'
import {createRequire} from 'node:module'
import {strict as assert} from 'node:assert'
import {checkHeader,meshing,buildGLB} from '../plugin/studio/step-binary.js'
import {Vehicle,defaultBinding,sha256,infoGLB} from '../plugin/studio/vehicle.js'
const occt=await createRequire(import.meta.url)('../plugin/studio/vendor/step/occt-import-js.js')()
const test='work/deps/step/package/test/testfiles/'
const unit=['cube-mm.step','cube-m.step','cube-in.step'].map(n=>test+'cube-units/'+n)
let sizes=[]
const inputs=process.argv.slice(2)
for(const file of inputs.length?inputs:[...unit,test+'cax-if/as1_pe_203.stp']){
 const bytes=fs.readFileSync(file)
 checkHeader(bytes)
 const name=file.split('/').at(-1)
 const time=Date.now()
 const m=occt.ReadStepFile(bytes,meshing)
 assert(m.success,name)
 if(process.env.DUMP_STEP){
   fs.writeFileSync('work/reports/'+name+'.tree.json',JSON.stringify(m.root,null,2))
   console.log(JSON.stringify(m.root).slice(0,620))
 }
 const data=buildGLB(m,name,await sha256(bytes))
 const preset=!!infoGLB(data).extras.configuration
 const model=await Vehicle.create(data,preset?defaultBinding:{...defaultBinding,ack:false,wheels:['','','','']})
 const list=model.guess()
 if(!preset&&list.every(Boolean))model.compute({...defaultBinding,ack:false,wheels:list})
 console.log(name,Date.now()-time,'ms',data.byteLength,model.parts.length,'components',model.extra.triangles,'triangles',JSON.stringify(model.measured),list)
 if(unit.includes(file))sizes.push(model.size)
 if(/CCD_LINE|ANALOG_VIDEO/.test(name)){
   const cfg=JSON.parse(fs.readFileSync('work/plugin/models/NeedleMini/'+name.split('.')[0]+'.json','utf8'))
   assert(model.bound)
   assert.equal(model.extra.configuration,cfg.camera.kind)
   assert(new Set(model.parts.flatMap(p=>p.obj.children.map(m=>m.material.name))).size>8)
   assert.equal(model.extra.source,cfg.car.source)
   assert.equal(model.extra.stepSha256,await sha256(bytes))
   assert(Math.abs(model.extra.massSI[5]-cfg.car.mass)<1e-12)
   const native=fs.readFileSync('work/plugin/models/NeedleMini/'+cfg.camera.kind+'.glb')
   const other=await Vehicle.create(native.buffer.slice(native.byteOffset,native.byteOffset+native.byteLength),defaultBinding)
   const report=[]
   for(const v of model.parts){
     const x=other.parts.find(z=>z.name===v.name)
     assert(x,'unexpected '+v.name)
     assert.equal(x.role,v.role)
     const hi=v.box.max.distanceTo(x.box.max)*1000,lo=v.box.min.distanceTo(x.box.min)*1000
     assert(Math.max(lo,hi)<.4,v.name+' '+lo+'...'+hi)
     report.push([v.name,v.role,lo,hi])
   }
   other.dispose()
   console.log('68 roles & parts, max corner error (mm)',Math.max(...report.flatMap(v=>v.slice(2))))
   fs.writeFileSync('work/reports/'+name+'.csv','alias,role,minCorner_mm,maxCorner_mm\n'+report.map(v=>v.join(',')).join('\n'))
   const steps=buildGLB(m,name,'0'.repeat(64))
   const generic=await Vehicle.create(steps,{...defaultBinding,ack:false,wheels:['','','','']})
   assert(!generic.extra.configuration)
   const guess=generic.guess()
   assert(guess.every(Boolean))
   generic.compute({...defaultBinding,ack:false,wheels:guess})
   assert(generic.bound)
   assert(Math.abs(generic.measured.track-cfg.car.track)<.0001)
   generic.dispose()
   assert.equal(model.parts.length,68)
   const v=model.measured
   for(const key of ['width','height','r','track','axle','tread'])assert(Math.abs(v[key]-cfg.car[key])<.001,key)
   assert(Math.abs(v.xmax-v.xmin-(cfg.car.xmax-cfg.car.xmin))<.001)
   const view=model.inspect(cfg.car)
   console.log('sweep',view.length,view.width,view.status)
   assert.equal(view.status,'范围内')
   fs.writeFileSync('work/reports/'+name+'.json',JSON.stringify({size:data.byteLength,hash:await sha256(data),binding:model.binding,extra:model.extra,measured:v,parts:model.parts.map(v=>v.name),width:view.width,length:view.length},null,2))
 }
 model.dispose()
}
if(sizes.length)for(const v of sizes)assert(v.distanceTo(sizes[0])<.000001)
assert.throws(()=>checkHeader(Buffer.from('truncated')),/STEP/)
assert.throws(()=>buildGLB({success:false},'a.step',''),/STEP/)

