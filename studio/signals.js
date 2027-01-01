// A monotonic board time line in milliseconds. Missing values never become zero.
import {gcFrame,number,u32} from './gc1.js'
import {parse} from './calibration.js'

const finite=Number.isFinite
// Include the simulator channels and every optional watch/debug channel in a round trip.
const columnLimit=96
const keep=(o,k,v)=>{if(finite(v))o[k]=v}
const alias={
  t_ms:'ms',time:'ms',time_ms:'ms',时间:'ms',时间戳:'ms',序号:'seq',
  left_m_s:'vl',right_m_s:'vr',yaw_deg_s:'gz',battery_v:'battery',left_pwm:'pwmL',right_pwm:'pwmR',
  coilL:'left',coilR:'right',adc_l:'left',adc_r:'right',left_adc:'left',right_adc:'right',左电磁:'left',右电磁:'right',
  转向:'steer',steer_deg:'steer',servo_deg:'servo',speed_m_s:'speed',车速:'speed',角速度:'gz',电压:'battery',
  gyro_x:'gx',gyro_y:'gy',gyro_z:'gz',acc_x:'ax',acc_y:'ay',acc_z:'az',vbat:'battery',pwm_l:'pwmL',pwm_r:'pwmR',
  encoder_l:'encL',encoder_r:'encR',tof_mm:'tof',fan_pct:'fan',force_n:'force'
}
const canonical=x=>Object.hasOwn(alias,x)?alias[x]:x
export const decode=s=>Uint8Array.fromBase64?Uint8Array.fromBase64(s):Uint8Array.from(atob(s),v=>v.charCodeAt(0))
function headers(values){
  const keys=values.map(x=>canonical(x.trim()))
  if(keys.length>columnLimit||keys.some(x=>x!=='-'&&(!/^[\p{L}_][\p{L}\d_]{0,63}$/u.test(x)||['__proto__','constructor','prototype','t','pic','toJSON'].includes(x))))throw Error('列名请用字母、汉字、数字、下划线或 -')
  const used=keys.filter(k=>k!=='-')
  if(!used.length||new Set(used).size!==used.length)throw Error('映射列名为空或有重复')
  return keys
}
export function nearest(rows,t){
  if(!rows.length)return -1
  let a=0,b=rows.length-1
  while(a<b){const c=(a+b)>>1;if(rows[c].t<t)a=c+1;else b=c}
  return a&&Math.abs(rows[a-1].t-t)<=Math.abs(rows[a].t-t)?a-1:a
}
export class Trace{
  constructor(label,capacity=50000,bytes=24*1024*1024){
    this.label=label;this.capacity=capacity;this.budget=bytes
    this.rows=[];this.images=[];this.bytes=this.dropped=this.trimmed=this.discarded=0
    this.keys=new Set();this.version=0
  }
  add(row){
    if(this.rows.length>=this.capacity){
      const n=Math.max(1,this.capacity>>4)
      this.rows.splice(0,n);this.trimmed+=n
    }
    for(const k of Object.keys(row))if(finite(row[k]))this.keys.add(k)
    this.rows.push(row);this.version++
  }
  picture(pic){
    if(this.images.at(-1)?.t===pic.t)return
    this.images.push(pic);this.bytes+=pic.gray.length;this.version++
    while(this.bytes>this.budget||this.images.length>4000){
      this.bytes-=this.images.shift().gray.length
      this.discarded++
    }
  }
  at(t,age=150){
    let i=nearest(this.images,t)
    if(this.images[i]?.t>t)i--
    const frame=this.images[i]
    return frame&&t-frame.t<=age?frame:null
  }
}
export function toCSV(trace){
  const keys=['t_ms',...[...trace.keys].filter(k=>!['ms','t'].includes(k))]
  return [keys.join(','),...trace.rows.map(r=>keys.map(k=>k==='t_ms'?r.ms??r.t:r[k]??'').join(','))].join('\r\n')+'\r\n'
}
// The local Seekfree oscilloscope frames use AA, 1n, sum, length, n little-endian floats.
export class Seekfree{
  constructor(){this.rest=new Uint8Array();this.bad=0}
  push(chunk){
    const block=new Uint8Array(this.rest.length+chunk.length)
    block.set(this.rest);block.set(chunk,this.rest.length)
    const view=new DataView(block.buffer),out=[]
    let offset=0
    while(offset+4<=block.length){
      if(block[offset]!==0xaa){offset++;continue}
      const count=block[offset+1]-0x10,n=block[offset+3]
      if(count<1||count>8||n!==count*4+4){this.bad++;offset++;continue}
      if(offset+n>block.length)break
      let sum=0
      for(let j=0;j<n;j++)if(j!==2)sum+=block[offset+j]
      if((sum&255)!==block[offset+2]){this.bad++;offset++;continue}
      const values=Array.from({length:count},(_,j)=>view.getFloat32(offset+4+4*j,true))
      if(values.every(finite))out.push(values.join(','))
      else this.bad++
      offset+=n
    }
    this.rest=block.slice(offset)
    return out
  }
}
async function picture(s){
  const [id,stamp,w,h,encoding,payload,...rest]=s.split(',')
  const ccd=+h===1&&+w<=1500&&encoding==='gray8'
  if(rest.length||![stamp,w,h].every(v=>/^\d+$/.test(v))||!u32(+stamp)||+w<1||(+w>320&&!ccd)||+h<1||+h>240||
     !payload||payload.length>102400||payload.length%4||!/^[A-Za-z0-9+/]+={0,2}$/.test(payload))throw Error('GV1 时间、尺寸或编码无效')
  let gray=decode(payload)
  if(encoding==='jpeg'){
    // Check SOF before handing a bounded JPEG to the image decoder.
    const word=i=>gray[i]*256+gray[i+1]
    let ok=false
    if(word(0)===0xffd8){
      for(let i=2;i+8<gray.length&&gray[i]===255;){
        const marker=gray[i+1],n=word(i+2)
        if(n<2||n+i+2>gray.length)break
        if([192,193,194].includes(marker)){ok=word(i+5)===+h&&word(i+7)===+w;break}
        i+=2+n
      }
    }
    if(!ok)throw Error('GV1 的 JPEG 尺寸不匹配')
    const bitmap=await createImageBitmap(new Blob([gray],{type:'image/jpeg'}),{imageOrientation:'none'})
    try{
      if(bitmap.width!==+w||bitmap.height!==+h)throw Error('GV1 图像尺寸不符')
      const cv=document.createElement('canvas');cv.width=+w;cv.height=+h
      const c=cv.getContext('2d');c.drawImage(bitmap,0,0)
      const rgba=c.getImageData(0,0,+w,+h).data
      gray=Uint8Array.from({length:w*h},(_,i)=>Math.round(.299*rgba[4*i]+.587*rgba[4*i+1]+.114*rgba[4*i+2]))
    }finally{bitmap.close()}
  }else if(encoding!=='gray8'||gray.length!==w*h)throw Error('GV1 灰度数据不匹配')
  return {ms:+stamp,w:+w,h:+h,gray}
}
const delta=(a,b)=>{let n=a-b;return n< -2147483648?n+4294967296:n>2147483648?n-4294967296:n}
const split=line=>line.includes(',')?parse(line,1):line.split(/[\t ;，]+/)
export class Source{
  constructor({mapping='',period=5,label='本地日志',live=false}={}){
    if(!finite(period)||period<.01||period>60000)throw Error('请设置有效的采样周期')
    this.mapping=mapping.trim()?headers(split(mapping.trim())):null
    this.period=period;this.live=live;this.index=0;this.bad=0
    this.trace=new Trace(label,live?50000:150000)
    this.trace.supplied=new Set()
  }
  async feed(lines){
    for(let line of lines){
      this.index++
      line=line.trim()
      if(this.index===1&&line==='# needle-synthetic-bench-v1')this.trace.origin='simulated-bench'
      if(!line||line.startsWith('#')||line.startsWith('//'))continue
      try{
        if(line.length>102464)throw Error('帧过长')
        if(line.startsWith('CCD1,')){
          const parts=line.split(',')
          if(parts.length!==4)throw Error('CCD1 须包含时间、像素数和灰度数据')
          line=['GV1',parts[1],parts[2],1,'gray8',parts[3]].join(',')
        }
        if(line.startsWith('GV1,')){
          const pic=await picture(line)
          this.origin??=pic.ms
          const prev=this.trace.images.at(-1)
          const point=this.prev??prev
          pic.t=point?point.t+delta(pic.ms,point.ms):0
          if(prev&&pic.t<=prev.t)throw Error('GV1 时间倒退或重复')
          this.trace.picture(pic)
          continue
        }
        const row=this.read(line)
        if(!row)continue
        const last=this.prev
        if(!finite(row.ms)){
          this.trace.inferred=this.period
          row.ms=(last?last.ms+this.period:0)%4294967296
        }
        if(row.ms<0||row.ms>=4294967296||('seq'in row&&!u32(row.seq)))throw Error('时间或序号越界')
        this.origin??=row.ms
        row.t=last?last.t+delta(row.ms,last.ms):delta(row.ms,this.origin)
        if(last&&row.t<=last.t)throw Error('时间重复或倒退，请按设备重启点分段')
        if(last&&finite(last.seq)&&finite(row.seq)){
          const n=(row.seq-last.seq)>>>0
          if(!n||n>=2147483648)throw Error('序号重复或复位')
          this.trace.dropped+=n-1
        }
        if(!this.live&&this.trace.rows.length>=150000)throw Error('请拆分至 15 万行以内')
        for(const key of ['filterL','filterR','diff','magAngle'])if(key in row)this.trace.supplied.add(key)
        this.prev=row;this.trace.add(row)
      }catch(e){
        this.lastError='第 '+this.index+' 行 · '+e.message
        if(!this.live)throw Error(this.lastError)
        this.bad++
      }
    }
    return this.trace
  }
  read(line){
    if(line.startsWith('GC1,'))return gcFrame(line.split(',').slice(1),this.index)
    if(line.length>8192)throw Error('数值行过长')
    let values=split(line)
    if(values.length>columnLimit)throw Error('超过 '+columnLimit+' 列')
    if(values.every(v=>/^[^:=]+[:=]/.test(v))){
      const pairs=values.map(v=>v.split(/[:=]/))
      if(pairs.some(p=>p.length!==2))throw Error('键值格式无效')
      const keys=headers(pairs.map(p=>p[0]))
      this.mapping??=keys
      if(this.mapping.join(',')!==keys.join(','))throw Error('键名或顺序改变')
      values=pairs.map(p=>p[1].trim())
    }
    if(!this.mapping){
      if(values.every(v=>!number(v))){this.mapping=headers(values);return null}
      this.mapping=values.map((_,i)=>'ch'+(i+1))
    }
    if(this.mapping.length!==values.length)throw Error('列数与映射不符')
    const row={}
    for(let i=0;i<values.length;i++){
      const k=this.mapping[i],v=values[i]
      if(k==='-'||v==='')continue
      if(!number(v)||Math.abs(+v)>1e15)throw Error(k+' 不是有效数值')
      row[k]=+v
    }
    if(!Object.keys(row).some(k=>k!=='ms'&&k!=='seq'))throw Error('缺少通道值')
    return row
  }
  finish(){
    const t=this.trace
    if(!t.rows.length&&t.images.length)for(const p of t.images)t.add({t:p.t,ms:p.ms})
    if(!t.rows.length)throw Error('没有可用数据，请核对格式与列名')
    return t
  }
}

export function magnetic(row,prev,alpha=.3){
  const {left:l,right:r}=row
  if(!finite(l)||!finite(r))return {}
  const filter=(n,p)=>finite(p)?p+alpha*(n-p):n
  const a=filter(l,prev?.filterL??prev?.left),b=filter(r,prev?.filterR??prev?.right)
  const result={filterL:a,filterR:b}
  if(a+b>0&&a>=0&&b>=0){
    result.diff=(a-b)/(a+b)
    result.magAngle=Math.atan2(a-b,a+b)*180/Math.PI
  }
  return result
}
export function diagnose(rows,vision,max=4095){
  const r=rows.at(-1),issues=[]
  if(!finite(r?.left)||!finite(r.right))return issues
  if(Math.max(r.left,r.right)>=max*.995)issues.push('电磁接近饱和')
  if(Math.min(r.left,r.right)<0||Math.max(r.left,r.right)>max)issues.push('ADC 量程不符')
  if(r.left+r.right<.02*max)issues.push('双路信号弱')
  if(rows.length>=12){
    const tail=rows.slice(-12)
    for(const [a,b,k] of [['left','right','左'],['right','left','右']]){
      if(tail.every(v=>v[a]<=2&&v[b]>.08*max))issues.push(k+'路持续近零，检查断线或接线')
    }
    if(tail.filter(v=>Math.abs(v.steer)>4&&Math.abs(v.diff)>.16&&v.diff*v.steer<0).length>=10)
      issues.push('转向与电磁持续反向，核对左右接线和转向符号')
  }
  if(Math.abs(vision)>.16&&Math.abs(r.diff)>.16&&r.diff*vision<0)issues.push('视觉和电磁方向相反，检查遮挡、接线或延迟')
  return issues
}
export function simulation(f,monitor){
  const byID=new Map(f.sensors.filter(z=>z.valid).map(z=>[z.id,z]))
  const row={t:Math.round(f.t*1e6)/1000,tick:f.tick}
  if(f.measures?.[0]>=0)row.host_us=f.measures[0]
  for(const [i,k] of ['pidP','pidI','pidD'].entries())keep(row,k,f.measures?.[i+1])
  const pair=monitor.magIDs||[]
  for(const [id,k] of [['coilL','left'],['coilR','right']])keep(row,k,byID.get(id)?.data[0])
  if(!pair.some(id=>['coilL','coilR'].includes(id))){
    keep(row,'left',byID.get(pair[0])?.data[0]);keep(row,'right',byID.get(pair[1])?.data[0])
  }
  for(const id of pair)if(!['coilL','coilR'].includes(id))keep(row,'mag_'+id,byID.get(id)?.data[0])
  for(let n=1;n<=6;n++)keep(row,'ir'+n,byID.get('ir'+n)?.data[0])
  const imu=byID.get(monitor.imuID)
  if(imu)for(const [j,k] of ['gx','gy','gz','ax','ay','az','mx','my','mz'].entries())keep(row,k,imu.data[j-(imu.aux?.[0]===2?3:0)])
  for(const [j,id] of (monitor.encoderIDs||[]).slice(0,2).entries())keep(row,j?'encR':'encL',byID.get(id)?.data[0])
  const tof=byID.get(monitor.tofID)
  if(tof)keep(row,'tof',Math.min(...tof.data.filter((d,i)=>d>0&&(!tof.quality||tof.quality[i]===0))))
  keep(row,'target',f.drive?.speed);keep(row,'steer',f.drive?.steer);keep(row,'fan',f.drive?.fan*100)
  keep(row,'speed',f.car.speed);keep(row,'force',f.car.suction);keep(row,'servo',f.car.servo*180/Math.PI)
  keep(row,'contact',f.car.contact);keep(row,'passed',f.race.completed);keep(row,'penalty',f.race.penalty)
  return row
}
