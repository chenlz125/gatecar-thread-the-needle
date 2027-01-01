// GC1 carries measured wheel speeds and gyro Z. Never invent encoder pulses or latency.
import {parse} from './calibration.js'

export const fields=['seq','t_ms','left_m_s','right_m_s','yaw_deg_s','battery_v','left_pwm','right_pwm']
export const number=v=>typeof v==='string'&&/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(v)&&Number.isFinite(+v)
export const u32=n=>Number.isInteger(n)&&n>=0&&n<4294967296
export function gcFrame(values,line=1){
 const fail=()=>{throw Error('第 '+line+' 行 GC1 数据不完整或越界')}
 if(values.length!==8||!values.every(number))fail()
 const [seq,ms,vl,vr,gz,battery,pwmL,pwmR]=values.map(Number)
 if(!u32(seq)||!u32(ms)||battery<0||battery>100||Math.max(Math.abs(pwmL),Math.abs(pwmR))>10000)fail()
 return {seq,ms,vl,vr,gz,battery,pwmL,pwmR}
}
export function parseHost(text){
 const lines=text.trim().split(/\r\n?|\n/)
 const header=parse(lines[0],1),raw=header[0]==='GC1'
 if(!raw&&!fields.every(k=>header.includes(k)))return null
 if(!raw&&new Set(header).size!==header.length)throw Error('GateCar CSV 表头重复')
 const rows=[]
 let dropped=0,prev=null,wrap=0
 for(let i=raw?0:1;i<lines.length;i++){
   if(!lines[i].trim()||raw&&lines[i].startsWith('GV1,'))continue
   const values=parse(lines[i],i+1)
   if(raw?values.shift()!=='GC1':values.length!==header.length)throw Error('第 '+(i+1)+' 行与 GC1 格式不符')
   const row=gcFrame(raw?values:fields.map(k=>values[header.indexOf(k)]),i+1)
   if(prev){
     const n=(row.seq-prev.seq)>>>0
     if(!n||n>=0x80000000||row.ms===prev.ms)throw Error('第 '+(i+1)+' 行序号或时间重复、复位，请分段导入')
     if(row.ms<prev.ms){
       if(prev.ms-row.ms<=0x80000000)throw Error('第 '+(i+1)+' 行时间倒退，请分段导入')
       wrap+=4294967296
     }
     dropped+=n-1
   }
   row.t=row.ms+wrap-(rows[0]?.ms??row.ms)
   rows.push(row);prev=row
   if(rows.length>150000)throw Error('请按场次拆分至 15 万行以内')
 }
 if(!rows.length)throw Error('GateCar 日志没有有效行')
 return {rows,dropped}
}
export function hostSummary({rows,dropped}){
 return 'GateCar · '+rows.length+' 帧 · '+(rows.at(-1).t/1000).toFixed(3)+' s · 缺 '+dropped+' 帧。已读双轮速度、角速度、电压和 PWM。按首个板端时间归零，仅使用匹配的 Z 轴角速度标定；无电磁、舵机和图像。'
}
