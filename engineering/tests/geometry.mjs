import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {Vehicle,defaultBinding,packModel,unpackModel} from '../plugin/studio/vehicle.js'
import {validateConfig} from '../plugin/studio/geometry.js'
import {adjust,properties} from '../plugin/studio/rig.js'
import assert from 'node:assert/strict'
const root='work/plugin/models/NeedleMini/',cad='work/cadC/views_NeedleMini/',out='work/reports/geometry/'
mkdirSync(out,{recursive:true})
const csv=(file)=>readFileSync(file,'utf8').trim().split(/\r?\n/).slice(1).map(line=>line.split(','))
const exact=(a,b,t)=>assert(Math.abs(a-b)<=t,a+' vs '+b)
let poses=[]
for(const mode of ['CCD_LINE','ANALOG_VIDEO']){
 const cfg=JSON.parse(readFileSync(root+mode+'.json','utf8'))
 const spec=JSON.parse(readFileSync(root+mode+'.bindings.json','utf8'))
 const binding=structuredClone(defaultBinding)
 binding.mounts=Object.fromEntries(Object.entries(spec.sensors).map(([key,item])=>[key,item.occurrence]))
 const bytes=readFileSync(root+mode+'.glb')
 const glb=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength)
 const vehicle=await Vehicle.create(glb,binding)
 const state=vehicle.inspect(cfg.car)
 const data=csv(cad+mode+'_scan.csv').slice(4,133).map(v=>v.map(Number))
 const env=csv('work/cadC/'+mode+'_envelope.csv').map(v=>v.map(Number))
 assert.equal(data.length,129)
 let maxMirror=0,maxJS=0,maxAck=0,maxBody=0
 const log=[['inner_deg','sw_L','sw_R','studio_L','studio_R','ideal_outer','err_JS_deg','err_Ack_deg','err_mirror_deg','sw_length_mm','sw_width_mm','js_length_mm','js_width_mm','err_bounds_mm']]
 const summary=state.rows.map((v,i)=>{
   const j=128-i,row=data[j],back=data[i]
   assert.equal(row[1],v.deg);assert.equal(row[1],env[j][0])
   const [l,r]=row.slice(5,7)
   if(Math.abs(v.deg)>5)assert(v.deg>0?l>r:Math.abs(r)>Math.abs(l))
   const a=Math.abs(v.deg)*Math.PI/180
   const ideal=Math.atan(88*Math.tan(a)/(88+84*Math.tan(a)))*180/Math.PI
   const mirror=Math.max(Math.abs(l+back[6]),Math.abs(r+back[5])),dev=Math.max(Math.abs(l-v.l),Math.abs(r-v.r))
   const ack=Math.abs(ideal-Math.min(Math.abs(l),Math.abs(r)))
   const body=Math.max(Math.abs(env[j][9]-v.length*1000),Math.abs(env[j][10]-v.width*1000))
   maxMirror=Math.max(maxMirror,mirror);maxJS=Math.max(maxJS,dev);maxAck=Math.max(maxAck,ack);maxBody=Math.max(maxBody,body)
   log.push([v.deg,l,r,v.l,v.r,ideal,dev,ack,mirror,env[j][9],env[j][10],v.length*1000,v.width*1000,body])
 })
 writeFileSync(out+mode+'-steering.csv',log.map(row=>row.join(',')).join('\n')+'\n')
 assert(maxMirror<.5&&maxJS<.3&&maxAck<1&&maxBody<.05)
 const rows=csv(cad+'Adjustment.csv').filter(x=>x[0]===mode)
 const copy=structuredClone(cfg)
 const records=[['pitch_deg','gap_mm','x_mm','y_mm','z_mm','max_error_mm','axis_error_deg','max_cg_error_mm','inertia_rel','height_mm','intake_mm','pads']]
 let maxOpt=0,maxInertia=0,maxCenter=0,maxHeight=0,minHeight=Infinity,maxGap=0
 const find=k=>vehicle.parts.find(p=>p.name===k)
 const pads0=vehicle.pads()
 for(const line of rows){
   const [a,sx,sz,cradle,cam,h,l,r,n,m,x,y,z,ix,iy,iz]=line.slice(1).map(Number)
   const v=adjust(copy,a,h,binding.mounts)
   vehicle.fitRig(v.car);v.car.pads=vehicle.pads()
   validateConfig(v)
   const eye=v.devices.find(d=>d.id==='eye')
   const delta=Math.hypot(eye.x*1000-sx,eye.y*1000,eye.z*1000-sz)
   maxOpt=Math.max(maxOpt,delta)
   exact(eye.pitch,cam,.0001);exact(v.car.mass,m,1e-9)
   const center=1000*Math.hypot(v.car.cg-x,v.car.cgy-y,v.car.cgz-z)
   const inertia=Math.max(Math.abs(v.car.ix/ix-1),Math.abs(v.car.iy/iy-1),Math.abs(v.car.iz/iz-1))
   maxCenter=Math.max(maxCenter,center);maxInertia=Math.max(maxInertia,inertia)
   const inlet=find('Intake'),under=(inlet.center.y-inlet.size.y/2)*1000
   maxGap=Math.max(maxGap,Math.abs(under-h))
   maxHeight=Math.max(maxHeight,vehicle.mountedHeight*1000);minHeight=Math.min(minHeight,vehicle.mountedHeight*1000)
   records.push([a,h,eye.x*1000,eye.y*1000,eye.z*1000,delta,Math.abs(eye.pitch-cam),center,inertia,vehicle.mountedHeight*1000,under,v.car.pads.length])
   if(Math.abs(a)===5||a===0||a===2.5){
     const portable=await packModel(v,binding,glb)
     const saved=await unpackModel(await portable.arrayBuffer())
     assert.deepEqual(saved.cfg,v)
     poses.push(saved.cfg)
   }
 }
 assert.equal(rows.length,63)
 console.log('Mounting maxima',mode,maxGap,maxOpt,maxCenter,maxInertia)
 assert(maxGap<.0001&&maxOpt<.001&&maxCenter<.00001&&maxInertia<1e-7)
 adjust(copy,0,9,binding.mounts);vehicle.fitRig(copy.car)
 assert.deepEqual(vehicle.pads(),pads0)
 assert.throws(()=>adjust(copy,5.5,9,binding.mounts))
 assert.throws(()=>adjust(copy,0,8,binding.mounts))
 const extra=structuredClone(copy)
 const eye=extra.devices[0]
 Object.assign(eye,{yaw:-17,pitch:20,roll:-5,z:eye.z+.002})
 adjust(extra,4,8.8,binding.mounts);adjust(extra,0,9,binding.mounts)
 exact(eye.yaw,-17,1e-7);exact(eye.pitch,20,1e-7);exact(eye.roll,-5,1e-7)
 exact(eye.z,copy.devices[0].z+.002,1e-8)
 writeFileSync(out+mode+'-rig.csv',records.map(row=>row.join(',')).join('\n')+'\n')
 const result={maxMirror,maxJS,maxAck,maxBody,maxOpt,maxCenter,maxInertia,maxGap,maxHeight,minHeight}
 writeFileSync(out+mode+'.json',JSON.stringify(result,null,2))
 console.log(mode,JSON.stringify(result));vehicle.dispose()
}
writeFileSync(out+'poses.json',JSON.stringify(poses))

