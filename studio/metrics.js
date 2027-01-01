import {nearest} from './signals.js'

const finite=Number.isFinite
const average=a=>a.reduce((s,x)=>s+x,0)/a.length
const sorted=a=>[...a].sort((a,b)=>a-b)
const pct=(a,f)=>!a.length?null:f===.5&&!(a.length%2)?
   (a[a.length/2-1]+a[a.length/2])/2:a[Math.ceil(a.length*f)-1]
const median=a=>pct(sorted(a),.5)
export function timing(trace,budget=5000){
 if(!(budget>=1&&budget<=1e7))throw Error('循环预算须为 1 到 10000000 μs')
 const {rows}=trace
 const intervals=[],out={dropped:trace.dropped,estimated:!!trace.inferred,n:rows.length,budget,costs:{}}
 let duplicates=0
 for(let i=1;i<rows.length;i++){
   const d=rows[i].t-rows[i-1].t
   if(d>0)intervals.push(d);else duplicates++
 }
 if(intervals.length&&!out.estimated){
   const period=median(intervals),jitter=sorted(intervals.map(x=>Math.abs(x-period)))
   out.period=period;out.jitter95=pct(jitter,.95);out.jitterMax=jitter.at(-1)
   out.long=intervals.filter(x=>x>1.5*period).length;out.invalid=duplicates
 }
 for(const k of ['loop_us','isr_us','host_us']){
   const values=[],over=[]
   for(const r of rows)if(finite(r[k])&&r[k]>=0){
     values.push(r[k]);if(r[k]>budget)over.push(r.t)
   }
   if(values.length){
     values.sort((a,b)=>a-b)
     out.costs[k]={count:values.length,p50:pct(values,.5),p95:pct(values,.95),p99:pct(values,.99),
       max:values.at(-1),over:over.length,first:over[0],meanUtil:100*average(values)/budget}
   }
 }
 return out
}
function fit(points){
 if(points.length<3)return null
 const x=average(points.map(p=>p[0])),y=average(points.map(p=>p[1]))
 let xx=0,yy=0,xy=0
 for(const [a,b] of points){xx+=(a-x)**2;yy+=(b-y)**2;xy+=(a-x)*(b-y)}
 if(xx<1e-10||yy<1e-10)return null
 const k=xy/xx,b=y-k*x
 return {k,b,n:points.length,r:xy/Math.sqrt(xx*yy),rms:Math.sqrt(average(points.map(([a,v])=>(k*a+b-v)**2)))}
}
function paired(rows,k){return rows.filter(r=>finite(r[k]))}
function spacing(list){
 const ds=[]
 for(let i=1;i<Math.min(4000,list.length);i++)ds.push(list[i].t-list[i-1].t)
 return median(ds)||1
}
// Positive offset means the measured clock reads later than the simulated one.
// Correlation finds a candidate offset; periodic data can have ambiguous peaks.
export function suggest(sim,log,k,limit=500){
 const ref=paired(sim.rows,k),obs=paired(log.rows,k)
 if(ref.length<10||obs.length<10)throw Error('自动对齐至少需要双方各 10 个有效样本')
 const step=Math.max(1,Math.round(Math.min(spacing(ref),spacing(obs))))
 const interval=Math.max(1,Math.ceil(Math.min(obs.length,ref.length)/750))
 const short=ref.length<=obs.length?ref:obs,other=short===ref?obs:ref
 const tol=Math.max(.5,spacing(other)*.75)
 const scores=[]
 for(let shift=-Math.floor(limit/step)*step;shift<=limit;shift+=step){
   const points=[]
   let last=-1
   for(let i=0;i<short.length;i+=interval){
     const r=short[i],t=r.t+(short===ref?shift:-shift),j=nearest(other,t)
     if(j<=last||Math.abs(other[j].t-t)>tol)continue
     points.push([r[k],other[j][k]]);last=j
   }
   if(points.length<Math.max(8,short.length/interval*.5))continue
   const result=fit(points)
   if(result)scores.push({offset:shift,r:result.r,n:result.n})
 }
 if(!scores.length)throw Error('无明显变化或重叠不足，请选择变化较大的通道或手动填写偏移')
 scores.sort((a,b)=>b.r-a.r||b.n-a.n||Math.abs(a.offset)-Math.abs(b.offset))
 const best=scores[0],rival=scores.find(v=>Math.abs(v.offset-best.offset)>=Math.max(step*4,50))
 if(best.r<.45)throw Error('相关性不足，检查方向、量纲和通道，再手动对齐')
 return {...best,ambiguous:!!rival&&best.r-rival.r<.02,step}
}
export function align(sim,log,k,{offset=0,tolerance=5,threshold=1,hold=1}={}){
 if(![offset,tolerance,threshold,hold].every(finite)||Math.abs(offset)>3600000||tolerance<0||tolerance>500||threshold<0||hold<1||hold>1000||!Number.isInteger(hold))
    throw Error('请核对偏移、容差、阈值与连续点数')
 const ref=paired(sim.rows,k),obs=paired(log.rows,k)
 if(!ref.length||!obs.length)throw Error('双方都要有该通道的有效样本')
 const pairs=[],stride=Math.max(spacing(ref),spacing(obs))
 let peak=0,peakAt=0,first=null,streak=0,maxGap=0
 // Match the slower stream to its nearest unused point in the faster stream.
 const short=ref.length<=obs.length?ref:obs,other=short===ref?obs:ref
 let last=-1
 for(const r of short){
   const t=r.t+(short===ref?offset:-offset)
   const j=Math.max(last+1,nearest(other,t))
   if(j>=other.length||Math.abs(other[j].t-t)>tolerance+1e-7){streak=0;continue}
   const [a,b]=short===ref?[r,other[j]]:[other[j],r]
   last=j
   const dt=b.t-a.t-offset,error=b[k]-a[k]
   if(pairs.length&&(a.t-pairs.at(-1).t>stride*1.8||b.t-pairs.at(-1).observedTime>stride*1.8))streak=0
   pairs.push({t:a.t,observedTime:b.t,reference:a[k],observed:b[k],dt,error})
   maxGap=Math.max(maxGap,Math.abs(dt))
   if(Math.abs(error)>peak){peak=Math.abs(error);peakAt=pairs.length-1}
   streak=Math.abs(error)>threshold?streak+1:0
   if(first===null&&streak>=hold)first=pairs.length-hold
 }
 if(!pairs.length)throw Error('没有落在容差内的时间对，请检查偏移')
 return {k,offset,tolerance,threshold,hold,pairs,stats:{n:pairs.length,unusedRef:ref.length-pairs.length,
   unusedObs:obs.length-pairs.length,peak,peakAt,first,maxGap,bias:average(pairs.map(p=>p.error)),
   mae:average(pairs.map(p=>Math.abs(p.error))),rms:Math.sqrt(average(pairs.map(p=>p.error*p.error)))}}
}
function levels(rows,x,y,absolute=false){
 const grouped=new Map()
 for(const r of rows){
   if(!finite(r[x])||!finite(r[y]))continue
   const v=absolute?Math.abs(r[x]):r[x]
   if(!grouped.has(v))grouped.set(v,[])
   grouped.get(v).push(absolute?Math.abs(r[y]):r[y])
 }
 return [...grouped].filter(([,a])=>a.length>=3).map(([v,a])=>[v,median(a)]).sort((a,b)=>a[0]-b[0])
}
export function benchFit(trace){
 const {rows}=trace
 const out={mapping:{},warnings:[],levels:{}}
 const serv=levels(rows,'servo_us','servo').filter(([x,y])=>x>=500&&x<=2500&&Math.abs(y)<=60)
 const motor=levels(rows,'motor_pct','speed',true).filter(([x,y])=>x<=100&&y<=9)
 const vacuum=levels(rows,'fan','force').filter(([x,y])=>x>=20&&x<=100&&y>=0)
 out.levels={servo:serv.length,motor:motor.length,fan:vacuum.length}
 const s=fit(serv)
 if(s&&Math.abs(s.r)>=.98&&Math.abs(s.k)>=.001&&Math.abs(s.k)<=1&&serv.some(x=>x[1]<0)&&serv.some(x=>x[1]>0)){
   const center=-s.b/s.k
   if(center>=serv[0][0]&&center<=serv.at(-1)[0]){
     out.steering={...s,center};out.mapping.center=Math.round(center);out.mapping.gain=+s.k.toFixed(3)
   }
 }
 if(!out.steering)out.warnings.push('舵机需覆盖零位两侧，至少 3 个稳定脉宽档且 |r| ≥ 0.98')
 const moving=motor.filter(([x,y])=>x>0&&y>.04),m=fit(moving)
 if(m&&m.k>0&&m.r>=.98&&moving.at(-1)[0]-moving[0][0]>=20){
   const dead=-m.b/m.k,top=100*m.k+m.b
   if(dead>=-.05&&dead<=70&&top>=.01&&top<=8.00001&&motor.some(([x,y])=>y<.03&&x<=Math.max(.05,dead+.5))){
     out.motor={...m,dead:Math.max(0,dead),top};out.mapping.dead=+out.motor.dead.toFixed(2);out.mapping.speed=+top.toFixed(2)
   }
 }
 if(!out.motor)out.warnings.push('电机需有静止档及至少 3 个稳态非零档，跨度 ≥ 20%，r ≥ 0.98')
 if(vacuum.length>=3){
   const load=vacuum.map(([x,y])=>y/(x*.01)**2)
   const effective=median(load)
   if(effective>0&&effective<=25&&load.every(v=>Math.abs(v-effective)<=effective*.2))out.fan={effective,n:load.length}
 }
 if(!out.fan)out.warnings.push('风机需至少 3 个稳定档，输入扣除自重后的增量力，档位 ≥ 20%')
 return out
}
export function alignedCSV(result){
 const names=['t','observedTime','reference','observed','dt','error']
 return ['sim_ms,log_ms,reference,observed,dt_ms,error',...result.pairs.map(p=>names.map(k=>p[k]).join(','))].join('\r\n')+'\r\n'
}

export const benchHeader='t_ms,servo_us,servo_deg,motor_pct,speed_m_s,fan_pct,force'
// A reproducible software exercise, never recorded on a vehicle.
export function benchExample(){
 const lines=['# needle-synthetic-bench-v1',benchHeader]
 for(const [i,pct] of [0,20,35,55,80].entries()){
   const us=1300+100*i
   for(const error of [-1,0,1]){
     lines.push([lines.length*5-10,us,(.08*(us-1510)+error*.1).toFixed(2),pct,
       (pct?Math.max(0,pct-10)*.06+error*.01:0).toFixed(2),pct,
       (12*(pct/100)**2).toFixed(3)].join(','))
   }
 }
 return lines.join('\r\n')+'\r\n'
}
