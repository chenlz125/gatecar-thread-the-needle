// Independent acceptance comparisons. These checks cannot authenticate the source of a log.
const usable=s=>['ok','high','low','left','right','still','forward','reverse','center'].includes(s)
const mean=a=>a.length?a.reduce((s,x)=>s+x,0)/a.length:null
const percentile=(a,f)=>{
 if(!a.length)return null
 const v=a.slice().sort((x,y)=>x-y),p=f*(v.length-1),i=Math.floor(p)
 return v[i]+((v[i+1]??v[i])-v[i])*(p-i)
}
const median=a=>percentile(a,.5)
export const names={motion:'动力学',mag:'电磁',ccd:'CCD 边缘',pal:'PAL 重投影',photo:'光电',tof:'ToF',imu:'惯性',sonar:'超声',encoder:'编码器'}
export const labels={missing:'证据不足',fail:'超限',ok:'数值达标'}
export function tasks(cfg){
 const all=[]
 function add(category,channel,scenarios,unit,method,rule){
  for(const scenario of scenarios.split(' '))all.push({category,channel,unit,method,scenario,rule})
 }
 const range='flat-250 flat-500 flat-1000 flat-2000'
 add('motion','vehicle.speed','straight','m/s','relative','稳态速度相对误差 ≤10%')
 add('motion','vehicle.radius','turn-left turn-right','m','relative','定圆半径相对误差 ≤10%')
 add('motion','vehicle.braking','brake','m','relative','制动距离相对误差 ≤15%')
 add('motion','vehicle.peak','push','mm','absolute','圆柱峰值位移差 ≤20 mm')
 add('motion','vehicle.tilt','topple recover','deg','tilt','三轮逐轮峰值倾角差 ≤5°，倾倒分类一致')
 add('motion','vehicle.tip_time','topple','ms','tipTime','从试验起点到首次达到 70° 的时差逐轮 ≤50 ms')
 add('motion','vehicle.grid_diff','grid','N','direction','过网前后下压力变化同向，须超过分辨率')
 add('motion','vehicle.fan_diff','fan','N','direction','开关风机下压力变化同向，须超过分辨率')
 for(const d of cfg.devices){
   const k=d.kind,id=d.id
   switch(k){
    case 'mag':
     for(const offset of ['center','left','right'])add(k,id,[250,500,1000].map(x=>offset+'-'+x).join(' '),'adc','range','MAE ≤有效跨度的 10%，死区外方向一致率 ≥95%')
     break
    case 'camera':
     if(cfg.camera.kind==='CCD_LINE')add('ccd',id+'.edge','edge','px','edge','边缘 MAE ≤2 像元，延迟中位差 ≤5 ms')
     else add('pal',id+'.feature','board gate','px','feature','二维重投影 RMS ≤2 像素，延迟中位差 ≤40 ms')
     break
    case 'photo':
     add(k,id,'white-bright white-dim dark-bright dark-dim','adc','range','MAE ≤有效跨度的 10%，开关一致率 ≥95%')
     break
    case 'tof':
     for(let i=0;i<d.zones**2;i++)add(k,d.zones===1?id:id+'.zone'+i,range,'mm','zone','分区距离 MAE ≤30 mm，无效率之差 ≤5 个百分点')
     break
    case 'imu':
     for(const axis of ['gx','gy','gz','ax','ay','az']){
      if(d.accelOnly&&axis.startsWith('g'))continue
      if(d.gyroOnly&&axis.startsWith('a'))continue
      const gyro=axis.startsWith('g')
      add(k,id+'.'+axis,'still turntable hill',gyro?'deg/s':'g',gyro?'gyro':'accel',gyro?'角速度 MAE ≤2 °/s':'加速度 MAE ≤0.1 g')
     }
     break
    case 'sonar':
     add(k,id,range,'mm','distance','硬质平板距离 MAE ≤30 mm')
     add(k,id,'blind timeout','mm','echo','盲区、超时状态一致率 ≥95%')
     break
    case 'encoder':add(k,id,'forward reverse still','pulse','pulse','累计计数相对误差 ≤1%，方向全对，静止无新增计数')
   }
 }
 return all
}
function audit(task,sessions){
 const {method,scenario:s,category:cat}=task
 const why=new Set(),fail=new Set(),metrics=[]
 function need(test,issue){if(!test)why.add(issue);return !!test}
 function check(test,issue){if(!test)fail.add(issue)}
 need(sessions.size>=3,'至少 3 轮验证')
 const isMotion=cat==='motion',min=isMotion?1:30
 const effect=[]
 for(const [session,rows] of sessions){
   const clean=rows.filter(r=>usable(r.status)&&usable(r.ref_status))
   let ref=clean.map(r=>r.predicted),obs=clean.map(r=>r.observed)
   const errors=obs.map((v,i)=>v-ref[i]),abs=errors.map(Math.abs),mae=mean(abs)
   const timed=rows.filter(r=>r.latency_ms!=null&&r.sim_latency_ms!=null)
   const lag=timed.length?median(timed.map(r=>r.latency_ms))-median(timed.map(r=>r.sim_latency_ms)):null
   const statusRate=mean(rows.map(r=>+(r.status===r.ref_status)))
   const invalid=mean(rows.map(r=>+!usable(r.status))),baseInvalid=mean(rows.map(r=>+!usable(r.ref_status)))
   const m={session,count:rows.length,usable:clean.length,bias:mean(errors),mae,p95:percentile(abs,.95),invalid,baseInvalid,lag_ms:lag,lagSamples:timed.length,statusRate}
   metrics.push(m)
   if(!need(rows.length>=min,'单轮至少 '+min+' 条'))continue
   if(method==='echo'){
    need(rows.every(r=>r.ref_status===s),'参考状态应为 '+s)
    check(statusRate>=.95,'状态一致率低于 95%')
    continue
   }
   if(method==='zone')check(Math.abs(invalid-baseInvalid)<=.0500000001,'无效率差超过 5 个百分点')
   if(!need(clean.length>=min,'单轮有效配对少于 '+min))continue
   if(isMotion){
     m.reference=median(ref);m.observed=median(obs)
     effect.push(m)
     if(method==='tilt'){
       m.reference=ref.reduce((a,b)=>Math.max(a,b));m.observed=obs.reduce((a,b)=>Math.max(a,b))
       need((m.observed>=70)===(s==='topple'),'观测峰值与工况不符')
       check((m.reference>=70)===(m.observed>=70),'倾倒分类不同')
       check(Math.abs(m.reference-m.observed)<=5,'峰值倾角差超过 5°')
     }
     if(method==='tipTime'){
       need(clean.length===1&&m.observed>0&&m.reference>0,'每轮需一对正的首次倾倒时间')
       check(Math.abs(m.reference-m.observed)<=50,'倾倒时差超过 50 ms')
     }
     if(method==='direction'){
       const resolution=rows.map(r=>r.resolution)
       if(need(resolution.every(x=>x>0),'缺少测量分辨率')){
        m.resolution=Math.max(...resolution.slice(0,10000))
        need(Math.min(Math.abs(m.reference),Math.abs(m.observed))>m.resolution,'变化未超测量分辨率')
       }
     }
     continue
   }
   if(method==='range'){
     const span=rows[0].span
     if(need(span>0&&span<=4095&&rows.every(r=>r.span===span),'需同一有效跨度 0–4095 ADC')){
       m.span=span;check(mae<=span*.1,'误差超过跨度的 10%')
     }
     if(cat==='photo'||!s.startsWith('center')){
       const validState=cat==='photo'?['high','low']:[s.split('-')[0]]
       if(need(rows.every(r=>validState.includes(r.ref_status)),'须明确参考方向或开关状态'))check(statusRate>=.95,'状态一致率低于 95%')
     }
   }
   if(method==='edge'||method==='feature'){
     if(need(timed.length>=30,'缺少延迟对照'))check(Math.abs(lag)<=(method==='edge'?5:40),'延迟中位数相差超过一个周期')
     if(method==='edge')check(mae<=2,'边缘平均绝对误差超过 2 像元')
     else if(need(clean.every(r=>Number.isFinite(r.observed_y)&&Number.isFinite(r.reference_y)),'缺少像点 y 坐标')){
       m.rms2D=Math.sqrt(mean(clean.map((r,i)=>errors[i]**2+(r.observed_y-r.reference_y)**2)))
       check(m.rms2D<=2,'二维重投影误差超过 2 像素')
     }
   }
   if(['zone','distance','gyro','accel'].includes(method))check(mae<=({gyro:2,accel:.1}[method]||30)+1e-10,'平均绝对误差超限')
   if(method==='pulse'){
     const change=v=>v.at(-1)-v[0],dx=change(ref),dy=change(obs)
     if(s==='still'){
      need(ref.every(v=>v===ref[0]),'参考未静止')
      check(obs.every(v=>v===obs[0]),'静止出现额外脉冲')
     }else{
      const sign=s==='forward'?1:-1
      if(need(dx*sign>0&&ref.every((v,i)=>!i||(v-ref[i-1])*sign>=0),'参考转向或转角无效')){
       m.relative=Math.abs(dy/dx-1)
       check(m.relative<=.0100000001,'累计计数误差超过 1%')
       check(dy*sign>0&&obs.every((v,i)=>!i||(v-obs[i-1])*sign>=0),'编码器方向错误')
      }
     }
   }
 }
 const scope={}
 if(isMotion&&effect.length>=3){
   const a=scope.reference=median(effect.map(s=>s.reference)),b=scope.observed=median(effect.map(s=>s.observed))
   if(method==='relative'&&need(Math.abs(b)>1e-9,'实测中位数为零，无法比较')){
    scope.relative=Math.abs(a/b-1);check(scope.relative<=(s==='brake'?.15:.10)+1e-10,'相对误差超限')
   }
   if(method==='absolute')check(Math.abs(b-a)<=20,'峰值位移差超过 20 mm')
   if(method==='direction'&&!why.size)check(a*b>0,'方向不一致')
 }
 return {...task,state:fail.size?'fail':why.size?'missing':'ok',messages:[...fail,...why],metrics,scope}
}
export function assess(cfg,rows,estimate){
 const groups=new Map()
 const get=(c,s)=>JSON.stringify([c,s])
 const checks=tasks(cfg)
 const keys=new Set(checks.map(t=>get(t.channel,t.scenario)))
 let unclassified=0
 for(const r of rows){
  if(r.split!=='verify')continue
  const key=get(r.channel,r.scenario)
  if(!keys.has(key)){unclassified++;continue}
  if(!groups.has(key))groups.set(key,new Map())
  const tests=groups.get(key)
  if(!tests.has(r.session))tests.set(r.session,[])
  tests.get(r.session).push({...r,predicted:estimate.get(r.channel)(r)})
 }
 const results=checks.map(t=>audit(t,groups.get(get(t.channel,t.scenario))||new Map()))
 const summary=[]
 for(const [key,name] of Object.entries(names)){
   const list=results.filter(r=>r.category===key)
   if(!list.length)continue
   const count=state=>list.filter(z=>z.state===state).length
   summary.push({key,name,total:list.length,ok:count('ok'),fail:count('fail'),missing:count('missing')})
 }
 return {config:cfg.camera.kind,source:rows[0].source,reference:cfg.car.source,scope:'current installation only',unclassified,summary,results}
}
