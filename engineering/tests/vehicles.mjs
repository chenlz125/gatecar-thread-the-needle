import {readFileSync,writeFileSync} from 'node:fs'
import {Vehicle,defaultBinding,packModel,unpackModel} from '../plugin/studio/vehicle.js'
import {sweep,validateConfig} from '../plugin/studio/geometry.js'
import assert from 'node:assert/strict'
const root='work/plugin/models/NeedleMini/'
const exact=(a,b,t)=>assert(Math.abs(a-b)<=t,a+' vs '+b)
for(const mode of ['CCD_LINE','ANALOG_VIDEO']){
 const cfg=JSON.parse(readFileSync(root+mode+'.json','utf8'))
 const bytes=readFileSync(root+mode+'.glb')
 const glb=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)
 const binding=structuredClone(defaultBinding)
 const spec=JSON.parse(readFileSync(root+mode+'.bindings.json','utf8'))
 binding.mounts=Object.fromEntries(Object.entries(spec.sensors).map(([key,item])=>[key,item.occurrence]))
 const vehicle=await Vehicle.create(glb,binding)
 console.log(mode,vehicle.parts.length,vehicle.guess(),vehicle.measured)
 assert.equal(vehicle.extra.source,cfg.car.source)
 assert.equal(vehicle.parts.length,68);assert(vehicle.bound)
 assert.deepEqual(vehicle.guess(),defaultBinding.wheels)
 vehicle.fitRig(cfg.car)
 cfg.car.pads=vehicle.pads()
 console.log('collision components',cfg.car.pads.length)
 writeFileSync(root+mode+'.json',JSON.stringify(cfg,null,1)+'\n')
 const result=vehicle.inspect(cfg.car)
 console.log('extent',result.status,result.length,result.width,'widest',result.widest.width,result.widest.deg)
 assert.equal(result.rows.length,129);assert.equal(result.status,'范围内')
 for(const k of ['r','track','axle','xmin','xmax','width','height','mass','cg','cgy','cgz','ix','iy','iz'])exact(vehicle.measured[k],cfg.car[k],.00005)
 const p=await packModel(cfg,binding,glb)
 const q=await unpackModel(await p.arrayBuffer());assert.deepEqual(q.cfg,cfg)
 const path='work/plugin/models/NeedleMini/'+mode+'.nmc'
 writeFileSync(path,new Uint8Array(await p.arrayBuffer()))
 const invalid=await p.arrayBuffer();new Uint8Array(invalid)[invalid.byteLength-4]^=1
 await assert.rejects(unpackModel(invalid))
 for(const span of [.149,.15,.151]){
    const s=sweep(cfg.car,[{name:'bar',role:'fixed',hull:[[0,0],[span,.05]]}])
    assert.equal(s.status,span===.15?'临界':span>.15?'超限':'范围内')
 }
 const mid=sweep(cfg.car,[{name:'datum',role:'fixed',hull:[[.074,-.094],[.085,-.094]]},
  {name:'only-middle',role:'l',hull:[[cfg.car.axle+.01425*Math.sin(17*Math.PI/180),cfg.car.k/2+.01425*Math.cos(17*Math.PI/180)]]}])
 console.log('interior limit',mid.widest)
 assert.equal(mid.status,'超限');assert.equal(mid.widest.deg,17);assert.equal(mid.rows.at(0).status,'范围内');assert.equal(mid.atZero.status,'范围内');assert.equal(mid.rows.at(-1).status,'范围内')
 for(const name of ['Tie','Push','StudL','Horn','Fan'])assert(vehicle.parts.find(p=>p.name===name))
 vehicle.dispose()
}

