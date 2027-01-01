// Work only with recorded channels. A suspected fault is a cue for inspection.
const finite=Number.isFinite
const median=a=>a.length?a.sort((a,b)=>a-b)[Math.floor(a.length/2)]:0
export const defaults={weak:80,ratio:.6,cut:148,hold:25,atMs:1000}
export const breakNames={contact:'碰撞',pass:'通过门',penalty:'新增罚时',loss:'电磁丢线',offset:'差比越界',blank:'视觉无亮点',stalled:'驱动未起步',at:'指定时间'}
export function inspect(trace,settings={},adc=4095){
 const cfg={...defaults,...settings},rows=trace.rows,pics=trace.images
 const gaps=[]
 for(let i=1;i<Math.min(rows.length,1501);i++)gaps.push(rows[i].t-rows[i-1].t)
 const step=median(gaps),gap=Math.max(2.5*step,step+2)
 const entries=[],active=new Map(),counts={},closed=new Map()
 function emit(code,t,name,proof,keys,vision=false){
   counts[code]=(counts[code]||0)+1
   if(entries.length<600)entries.push({code,t,name,proof,keys,vision})
 }
 function streak(code,condition,r,name,proof,keys,hold=cfg.hold){
   if(!condition){active.delete(code);return}
   if(!active.has(code))active.set(code,{t:r.t,proof})
   const a=active.get(code)
   if(a.done||r.t-a.t+step<hold)return
   a.done=true
   if(a.t-(closed.get(code)??-Infinity)<250)return
   closed.set(code,r.t)
   emit(code,a.t,name,a.proof+' · 持续 ≥ '+hold+' ms',keys)
 }
 const mag=['left','right','diff','steer'],speed=['target','speed','pwmL','pwmR','battery']
 for(let i=0;i<rows.length;i++){
   const r=rows[i],p=rows[i-1]
   if(p){
     const elapsed=r.t-p.t,seq=(r.seq-p.seq)>>>0
     if(elapsed>gap||seq>1&&seq<2147483648){
       active.clear()
       emit('gap',r.t,'采样中断',elapsed.toFixed(2)+' ms'+(seq>1&&seq<2147483648?' · 序号缺 '+(seq-1)+' 帧':''),['gz','speed','left','right'])
     }
     if(r.penalty>p.penalty)emit('penalty',r.t,'新增罚时','+'+(r.penalty-p.penalty)+' s',['penalty','speed','contact','passed'])
     if(r.passed>p.passed)emit('pass',r.t,'通过电磁门','已过 '+r.passed+' 门',['passed','speed','diff','steer'])
     if(r.battery>0&&p.battery-r.battery>=.5)emit('voltage',r.t,'供电下降',p.battery+' → '+r.battery+' V',speed)
   }
   if(r.contact&&!p?.contact)emit('contact',r.t,'发生接触','接触标记 '+r.contact,['contact','speed','steer','servo'])
   const pair=finite(r.left)&&finite(r.right),sum=r.left+r.right
   const diff=sum>cfg.weak?(r.left-r.right)/sum:0
   if(trace.keys.has('left')&&trace.keys.has('right')){
     const proof=pair?'L '+r.left+' · R '+r.right:'左右通道不全'
     streak('loss',!pair||sum<=cfg.weak,r,'双路信号弱或缺失',proof,mag)
     streak('range',pair&&(Math.max(r.left,r.right)>=adc*.995||Math.min(r.left,r.right)<0),r,'ADC 接近满量程或越界',proof,mag)
     streak('open',pair&&Math.min(r.left,r.right)<=2&&Math.max(r.left,r.right)>adc*.08,r,'单路近零，检查接线',proof,mag,Math.max(60,cfg.hold))
     streak('offset',pair&&Math.abs(diff)>=cfg.ratio,r,'原始电磁差比越界',proof,mag)
     streak('reverse',Math.abs(diff)>.16&&Math.abs(r.steer)>4&&diff*r.steer<0,r,'差比与转向反向，核对符号',proof+' · '+r.steer+'°',mag,Math.max(60,cfg.hold))
   }
   streak('stalled',Math.abs(r.target)>.35&&Math.abs(r.speed)<.035,r,'有驱动指令，车速近零','目标 '+r.target+' m/s',speed,Math.max(150,cfg.hold))
   streak('imu',Math.abs(r.gz)>=1990,r,'Z 轴接近 ±2000°/s','gz '+r.gz,['gx','gy','gz','steer'])
   if(p&&Math.abs(p.speed)>.3&&Math.max(Math.abs(p.pwmL),Math.abs(p.pwmR))>0&&r.pwmL===0&&r.pwmR===0)
      emit('pwm',r.t,'行驶中 PWM 归零','核对制动或保护逻辑',speed)
 }
 let before=''
 for(const pic of pics){
   let low=false,high=false
   for(const v of pic.gray){if(v>=cfg.cut)high=true;else low=true;if(low&&high)break}
   const kind=low&&high?'':low?'dark':'white'
   if(kind&&kind!==before)emit(kind,pic.t,low?'画面全低于阈值':'画面全高于或等于阈值',pic.w+' × '+pic.h+' · 阈值 '+cfg.cut,[],true)
   before=kind
 }
 entries.sort((a,b)=>a.t-b.t)
 return {entries,counts,step,total:Object.values(counts).reduce((a,b)=>a+b,0)}
}
export function compareRuns(runs){
 if(!runs.length||!runs[0].values.length)throw Error('没有有效输出')
 const a=runs[0].values,b=runs[1]?.values
 if(b&&a.length!==b.length)throw Error('版本输出步数不一致')
 const cols=[1,2,3].map(k=>({k,min:Infinity,max:-Infinity,peak:0,rms:0,peakTime:0}))
 let first=null
 for(let i=0;i<a.length;i++){
   if(b&&a[i][0]!==b[i][0])throw Error('版本时间轴不一致')
   for(const q of cols){
     const value=a[i][q.k],other=b?.[i][q.k]??value
     q.min=Math.min(q.min,value,other);q.max=Math.max(q.max,value,other)
     const d=Math.abs(value-other)
     if(d>1e-6&&first===null)first=i
     if(d>q.peak){q.peak=d;q.peakTime=a[i][0]}
     q.rms+=d*d
   }
 }
 for(const col of cols)col.rms=Math.sqrt(col.rms/a.length)
 return {cols,first}
}
export function outputCSV(runs){
 const labels=['speed_m_s','steer_deg','fan_pct']
 return [['t_ms',...runs.flatMap((_,i)=>labels.map(k=>(i?'B_':'A_')+k))].join(','),
   ...runs[0].values.map((row,i)=>[row[0],...runs.flatMap(r=>r.values[i].slice(1))].join(','))].join('\r\n')+'\r\n'
}
