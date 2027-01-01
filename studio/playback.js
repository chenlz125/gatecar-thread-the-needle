import {validateConfig,palWidths} from './geometry.js'
const dec=new TextDecoder('utf-8',{fatal:true})
const key=['','mag','camera','photo','tof','imu','sonar','encoder']
const car='x y yaw vx vy w pitch roll pitchRate rollRate z vz ax ay az speed servo fan suction mesh gap floorGap skid dist'.split(' ')
const wheel='v spin theta angle slip load grip fx fy'.split(' ')
const post='x y vx vy spin phase peak move'.split(' ')
const enc=['','ADC12,uT','','ADC12,logic,ambient','mm','deg/s,g','mm,us','pulse,delta,sign,rad/s']
function expect(ok){if(!ok)throw Error('回放文件格式不符、记录缺损或数据过大')}
const base=b=>{
 if(!b?.length)return ''
 if(b.toBase64)return b.toBase64()
 let s=''
 for(let i=0;i<b.length;i+=16000)s+=String.fromCharCode(...b.subarray(i,i+16000))
 return btoa(s)
}
export async function attachVehicle(replay,model){
 const h=await replay.slice(0,12).arrayBuffer()
 new DataView(h).setUint32(8,model.size,true)
 return new File([h,replay.slice(12),model],replay.name,{type:replay.type})
}
async function expand(file,limit){
 const body=file.stream().pipeThrough(new DecompressionStream('gzip')).getReader()
 let n=0,list=[]
 for(;;){
  const {done,value}=await body.read()
  if(done)break
  n+=value.byteLength
  if(n>limit){await body.cancel();throw Error('回放分段过大')}
  list.push(value)
 }
 const out=new Uint8Array(n)
 let offset=0
 for(const v of list){out.set(v,offset);offset+=v.length}
 return out.buffer
}
function sensors(data,beg,end){
 const d=new DataView(data),bytes=new Uint8Array(data),map=new Map(),result=[]
 let offset=0
 function u(){const v=d.getUint32(offset,true);offset+=4;return v}
 // Older binaries kept IEEE negative zero, while their JSON timeline wrote 0.
 function dbl(){const v=d.getFloat64(offset,true);offset+=8;return v===0?0:v}
 const bin=n=>{offset+=n;expect(offset<=bytes.length);return bytes.subarray(offset-n,offset)}
 const text=n=>dec.decode(bin(n))
 for(let tick=beg;tick<=end;tick++){
  expect(u()===0x31464d4e&&u()===tick)
  const n=u();expect(n<=32)
  for(let j=0;j<n;j++){
    const k=u(),name=u(),seq=u(),flags=u(),age=u(),width=u(),height=u(),ns=u(),time=dbl(),delivered=dbl()
    const nd=u(),nq=u(),na=u(),ni=u(),nt=u(),nc=u(),nw=u()
    expect(k>0&&k<8&&name<=192&&ns<=64&&Math.max(nd,nq,na)<=128&&ni+nt+nc+nw<1e6)
    const id=text(name),status=text(ns)
    const numbers=Array.from({length:nd},dbl),quality=Array.from({length:nq},()=>u()|0),aux=Array.from({length:na},dbl)
    const encoding=k===1&&na===72?'ADC12,uT,DFT':k===2?(height===1?(width===128?'TSL_Y8':'CCD_Y8'):'PAL_Y8'):k===5&&nd===3?(aux[0]===2?'g':'deg/s'):k===5&&nd===9?'deg/s,g,uT':enc[k]
    map.set(id,{tick,id,kind:key[k],seq,width,height,age,time,delivered,encoding,data:numbers,quality,aux,
      valid:!!(flags&1),fresh:!!(flags&2),status,image:bin(ni),tiny:bin(nt),rgb:bin(nc),wave:bin(nw)})
  }
  result.push([...map.values()])
 }
 expect(offset===data.byteLength)
 return result
}
function material(z,t){
 const o={...z,fresh:z.fresh&&z.tick===t,age:Math.max(0,Math.round((t*.005-z.time)*1000))}
 if(z.kind==='camera')for(const k of ['image','tiny','rgb','wave'])o[k]=base(z[k])
 return o
}
function unpack(b){
 const data=new DataView(b.poses),dict=b.frames
 const nPost=dict[0].posts.length
 const extended=nPost>0&&data.byteLength===4*(69+20*nPost)*(b.end-b.beg+1)
 const step=4*(69+(extended?20:9)*nPost)
 expect(data.byteLength===step*(b.end-b.beg+1))
 const frames=[]
 let i=0
 for(let t=b.beg;t<=b.end;t++){
   while(i+1<dict.length&&dict[i+1].tick<=t)i++
   frames.push(dict[i])
 }
 return function at(t){
  let offset=(t-b.beg)*step
  const int=()=>{const v=data.getInt32(offset,true);offset+=4;return v}
  const values=(keys,obj={})=>{for(const k of keys){obj[k]=data.getFloat32(offset,true);offset+=4}return obj}
  expect(int()===t)
  const f=frames[t-b.beg],v=values(car),drive=values(['speed','steer','fan'])
  v.contact=int()
  v.wheels=Array.from({length:4},()=>({...values(wheel),grid:!!int()}))
  const posts=f.posts.map(p=>{
    const item={...values(post,{...p}),charged:!!int()}
    if(extended){
      values(['z','vz','qx','qy','qz','qw','tilt','peakTilt','wx','wy'],item)
      item.fallen=!!int()
      const {qx:x,qy:y,qz:z,qw:w}=item
      item.ax=2*(x*y-z*w);item.ay=-2*(y*z+x*w);item.az=1-2*(x*x+z*z)
    }
    return item
  })
  return {...f,tick:t,t:t*.005,drive,car:v,posts,events:f.tick===t?f.events:[],sensors:b.observations[t-b.beg].map(z=>material(z,t))}
 }
}
export class Replay {
 static async open(file){
  const h=new DataView(await file.slice(0,12).arrayBuffer())
  expect(h.byteLength===12&&h.getUint32(0,true)===0x33524d4e)
  const len=h.getUint32(4,true),nmc=h.getUint32(8,true)
  expect(len<64000000&&nmc<181000000&&file.size>=12+len+nmc)
  const meta=JSON.parse(await file.slice(12,len+12).text())
  // Early NMR3 files omit recording.version. Detect their geometry before
  // validation supplies compatibility defaults for the newer policy fields.
  const old=!Object.hasOwn(meta.config?.policy||{},'routeMode')||/^(?:2\.|3\.[012]\.)/.test(meta.config?.recording?.version||'')
  validateConfig(meta.config)
  const r=new Replay()
  r.legacyGates=old
  r.config=meta.config;r.file=file;r.cache=new Map()
  expect(Array.isArray(meta.blocks)&&meta.blocks.length>0&&Array.isArray(meta.events))
  let size=12+len,end=-1
  r.blocks=meta.blocks.map(row=>{
    const [beg,stop,...lens]=row
    expect(lens.length===3&&row.every(k=>Number.isSafeInteger(k)&&k>=0)&&beg>=Math.max(end,0)&&beg<=end+1&&stop>=beg&&stop-beg<=1000)
    const parts=lens.map(n=>{size+=n;return file.slice(size-n,size)})
    end=stop;return {beg,end,parts}
  })
  expect(size+nmc===file.size&&end<=720000)
  r.duration=end;r.events=meta.events
  r.byTick=new Map()
  r.palChanges=[]
  let previous=-1
  for(const [i,e] of r.events.entries()){
    expect(Number.isSafeInteger(e.tick)&&e.tick>=0&&e.tick>=previous&&e.tick<=end&&typeof e.type==='string'&&typeof e.id==='string')
    if(!r.byTick.has(e.tick))r.byTick.set(e.tick,{index:i,list:[]})
    r.byTick.get(e.tick).list.push(e)
    if(e.type==='pal'&&palWidths.includes(Number(e.detail)))r.palChanges.push(e)
    previous=e.tick
  }
  r.model=nmc?file.slice(size):null
  return r
 }
 palWidthAt(tick){
   // Seek both directions. The last change at a given tick wins, including tick 0.
   let lo=0,hi=this.palChanges.length
   while(lo<hi){
     const mid=(lo+hi)>>>1
     if(this.palChanges[mid].tick<=tick)lo=mid+1
     else hi=mid
   }
   return lo?Number(this.palChanges[lo-1].detail):(this.config.camera.palWidth??320)
 }
 index(t){
   let low=0,high=this.blocks.length
   while(low+1<high){const mid=(low+high)>>1;if(this.blocks[mid].beg>t)high=mid;else low=mid}
   return low
 }
 async read(ix){
   if(this.cache.has(ix))return this.cache.get(ix)
   const b=this.blocks[ix]
   const pending=(async()=>{
     const [f,p,z]=await Promise.all(b.parts.map((v,i)=>expand(v,[32000000,8000000,108000000][i])))
     const frames=dec.decode(f).trim().split(/\r?\n/).map(v=>JSON.parse(v))
     expect(frames[0].tick===b.beg&&frames[0].posts.length<=96)
     return unpack({...b,frames,poses:p,observations:sensors(z,b.beg,b.end)})
   })()
   this.cache.set(ix,pending)
   while(this.cache.size>3)this.cache.delete(this.cache.keys().next().value)
   return pending
 }
 async at(t,playing=false){
   const i=this.index(t),load=await this.read(i)
   if(playing&&this.blocks[i].end-t<170&&i+1<this.blocks.length)this.read(i+1).catch(()=>{})
   const f=load(t)
   // Journal events are authoritative even if a transmitter changed while paused,
   // after the pose for this tick was stored. Never mutate cached keyframes.
   const group=this.byTick.get(t)
   if(!group)return {...f,events:[]}
   const race={...f.race}
   for(const e of group.list){
     if(['start','switch','early','hold','restore','pending','blackout'].includes(e.type)){
       race.target=e.id;race.blackout=e.type==='blackout'||e.type==='pending'
       race.active=(race.blackout||race.ended)?'':e.id
     }
   }
   return {...f,race,events:group.list.slice(),index:group.index+group.list.length}
 }
}

