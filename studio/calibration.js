// Only training points update coefficients. Validation and invalid observations stay in the report.
import {csv,round,dialog,esc,num,kv,download,saveJson,closeDialog,$,safe} from './common.js'
import {assess,tasks,labels,names} from './validation.js'
import {validateConfig,clamp,powerRange} from './geometry.js'
export const primary={mag:'adc',camera:'gray8',tof:'mm',imu:'deg/s',encoder:'pulse',photo:'adc',sonar:'mm'}
export const measured={
 'physics.ampTurns':['At',0,100],
 'physics.zeroDeg':['deg',-6,6],'physics.leftGain':['1',.5,1.5],'physics.rightGain':['1',.5,1.5],'physics.rollRadius':['m',.006,.065],
 'car.r':['m',.006,.065],'car.mass':['kg',.04,5],'car.cg':['m',.005,.245],'car.cgz':['m',.002,.15],
 'physics.mu':['1',.05,3],'physics.meshMu':['1',.05,1.5],'physics.meshLeak':['1',0,1],'physics.fanN':['N',...powerRange.fanN],
 'physics.fanTau':['s',.005,2],'physics.servoRate':['deg/s',10,1500],'physics.servoTau':['s',.005,1],'physics.deadDeg':['deg',0,6],
 'physics.motorTau':['s',.005,2],'physics.vmax':['m/s',...powerRange.vmax],'physics.torque':['Nm',.001,.12],'physics.rolling':['1',0,.4],
 'physics.corner':['1',.2,20],'physics.postKg':['kg',.01,2],'physics.postMu':['1',0,2],'physics.bounce':['1',0,.9],
 'physics.postRoll':['1',0,.3],'physics.postDamp':['1/s',0,10],'camera.fov':['deg',25,135],'camera.distort':['1',-.35,.35]
}
const validation={'vehicle.speed':'m/s','vehicle.radius':'m','vehicle.braking':'m','vehicle.peak':'mm','vehicle.tilt':'deg','vehicle.tip_time':'ms',
   'vehicle.grid_diff':'N','vehicle.fan_diff':'N'}
const headings=['session','source','config','split','t_s','channel','unit','reference','observed','ref_status','status','latency_ms','sim_latency_ms','scenario']
const context=['cmd_speed_m_s','cmd_steer_deg','wheel_l_rad_s','wheel_r_rad_s','steer_deg','yaw_deg','pitch_deg','roll_deg','segment','fan_frac','file','sha256','temperature_C','battery_V','span','resolution','reference_y','observed_y']
const columns=headings.concat(context)
const average=a=>a.reduce((s,x)=>s+x,0)/a.length
const sum=a=>a.reduce((s,x)=>s+x,0)
const quantile=(a,f)=>{if(a.length===0)return null;const r=[...a].sort((x,y)=>x-y),t=(a.length-1)*f,k=Math.floor(t);return r[k]+((r[k+1]??r[k])-r[k])*(t-k)}
const median=a=>quantile(a,.5)
const valid=o=>o==='ok'||o==='high'||o==='low'||o==='left'||o==='right'||o==='still'||o==='forward'||o==='reverse'||o==='center'
export function parse(line,i){
 let text='',active=false,quote=false
 const out=[]
 for(let k=0;k<line.length;k++){
  const v=line[k]
  if(v==='"'){
    if(active&&line[k+1]==='"'){text+='"';k++;continue}
    if(active){quote=true;active=false}
    else{if(text||quote)throw Error('第 '+i+' 行第 '+(out.length+1)+' 列引号位置异常');active=true}
  }else if(v===','&&!active){out.push(text.trim());text='';quote=false}
  else if(quote){if(v!==' ')throw Error('第 '+i+' 行第 '+(out.length+1)+' 列引号后有多余字符')}
  else text+=v
 }
 if(active)throw Error('第 '+i+' 行第 '+(out.length+1)+' 列引号未闭合')
 out.push(text.trim())
 return out
}
export function parseData(raw,cfg){
 if(raw.length>40000000)throw Error('单个标定文件上限 40 MB，请按场次拆分')
 const lines=raw.replace(/^\ufeff/,'').trimEnd().split(/\r\n|\r|\n/),header=parse(lines.shift()||'',1)
 const missing=headings.filter(k=>!header.includes(k))
 if(missing.length)throw Error('第 1 行缺列 '+missing.join('、'))
 if(new Set(header).size!==header.length)throw Error('第 1 行出现重复列名')
 const last=new Map(),sessions=new Map(),rows=[]
 let source
 for(let i=0;i<lines.length;i++){
  const row=i+2
  if(!lines[i].trim())continue
  const arr=parse(lines[i],row)
  function bad(k,why){throw Error('第 '+row+' 行，第 '+(header.indexOf(k)+1)+' 列 '+k+'　'+why)}
  if(arr.length!==header.length)throw Error('第 '+row+' 行列数为 '+arr.length+'，应为 '+header.length)
  const a=Object.fromEntries(header.map((name,j)=>[name,arr[j]]))
  const number=(k,lo=-1e9,hi=1e9)=>{
    if(!/^[-+]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(a[k])||Number(a[k])<lo||Number(a[k])>hi)bad(k,'须为范围内的十进制数')
    a[k]=Number(a[k])
  }
  for(const k of ['session','scenario','ref_status','status','channel'])if(!a[k]||a[k].length>100)bad(k,'缺失或长度超过 100')
  if(!['synthetic','real'].includes(a.source)||source&&source!==a.source)bad('source','需统一为 real 或 synthetic')
  if(a.config!==cfg.camera.kind)bad('config','与当前 '+cfg.camera.kind+' 不一致')
  if(!['fit','verify'].includes(a.split))bad('split','须为 fit 或 verify')
  if(sessions.has(a.session)&&sessions.get(a.session)!==a.split)bad('session','同一轮不能既拟合又验证')
  sessions.set(a.session,a.split);source=a.source
  if(a.split==='verify'&&cfg.calibration?.fitSessions?.includes(a.session))bad('session','本配置已用这轮数据拟合，请另选独立验证轮次')
  if(!/^[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)?$/.test(a.channel))bad('channel','无效的通道名')
  const [id,metric]=a.channel.split('.')
  const d=cfg.devices.find(v=>v.id===id)
  const scalar=Object.hasOwn(measured,a.channel)?measured[a.channel]:null
  const field=Object.hasOwn(validation,a.channel)?validation[a.channel]:null
  if(!d&&!scalar&&!field)bad('channel','未知设备或未声明的参数')
  let expected=scalar?scalar[0]:field||primary[d.kind]
  if(metric&&d&&!field&&!scalar){
    if(a.split!=='verify')bad('split','分量和图像特征只用于独立验证')
    if(d.kind==='imu'&&/^[ag][xyz]$/.test(metric))expected=metric[0]==='a'?'g':'deg/s'
    else if(d.kind==='camera'&&metric===(cfg.camera.kind==='CCD_LINE'?'edge':'feature'))expected='px'
    else if(!(d.kind==='tof'&&/^zone(?:0|[1-9]\d?)$/.test(metric)&&Number(metric.slice(4))<d.zones*d.zones))bad('channel','未知分量')
  }
  if(field&&a.split!=='verify')bad('split','动力学指标只用于验证')
  if(a.unit!==expected)bad('unit','应为 '+expected)
  number('t_s',0)
  const key=JSON.stringify([a.session,a.channel])
  if(last.has(key)&&a.t_s<=last.get(key))bad('t_s','同场次同通道的时间戳重复或乱序')
  last.set(key,a.t_s)
  for(const [k,state] of [['reference',a.ref_status],['observed',a.status]]){
   if(valid(state)||a[k])number(k)
   else a[k]=null
  }
  if(['vehicle.tilt','vehicle.tip_time'].includes(a.channel))for(const k of ['reference','observed']){
    if(a[k]!=null&&(a[k]<0||a[k]>(a.channel==='vehicle.tilt'?180:1e9)))bad(k,'倾角应在 0–180° 内，时间不得为负')
  }
  for(const k of ['latency_ms','sim_latency_ms'])if(a[k])number(k,0,60000);else a[k]=null
  if(scalar&&a.observed!==null&&(a.observed<scalar[1]||a.observed>scalar[2]))bad('observed','超出允许参数范围 '+scalar[1]+' 至 '+scalar[2])
  if(a.file&&(/(^[\\/]|:|\.\.)/.test(a.file)||!/^([0-9a-f]{64})$/i.test(a.sha256)))bad('file','仅接受相对路径和对应 SHA-256')
  for(const k of context)if(a[k]&&!['file','sha256','segment'].includes(k))number(k)
  if(a.reference_y!=null&&a.reference_y!==''&&!Number.isFinite(a.observed_y)&&valid(a.status))bad('observed_y','有效二维像点需要成对提供')
  if(a.span!=null&&a.span!==''&&a.span<=0)bad('span','跨度必须为正')
  if(a.resolution!=null&&a.resolution!==''&&a.resolution<=0)bad('resolution','测量分辨率必须为正')
  a.row=row;rows.push(a)
 }
 if(!rows.length)throw Error('第 2 行起缺少测量记录')
 return rows
}
function summarise(rows,predict){
 const usable=rows.filter(r=>valid(r.status)&&valid(r.ref_status))
 const diff=usable.map(r=>r.observed-predict(r))
 const abs=diff.map(Math.abs)
 const latency=usable.filter(r=>r.latency_ms!==null&&r.sim_latency_ms!==null)
 const delays=latency.map(r=>r.latency_ms),base=latency.map(r=>r.sim_latency_ms)
 const packet={
   count:rows.length,usable:usable.length,missing:rows.length-usable.length,
   invalid:average(rows.map(a=>+!valid(a.status))),simInvalid:average(rows.map(a=>+!valid(a.ref_status))),
   statuses:average(rows.map(a=>+(a.status===a.ref_status))),
   lag:median(delays),predLag:median(base),latencySamples:latency.length,
   lagDelta:delays.length?median(delays)-median(base):null
 }
 if(usable.length)Object.assign(packet,{bias:average(diff),mae:average(abs),p95:quantile(abs,.95),rmse:Math.sqrt(average(diff.map(d=>d*d))),
   midMeasured:median(usable.map(r=>r.observed)),midModel:median(usable.map(r=>predict(r))),
   span:Math.max(...usable.slice(0,50000).map(r=>r.observed))-Math.min(...usable.slice(0,50000).map(r=>r.observed))})
 return packet
}
function fit(rows){
 const x=rows.filter(r=>valid(r.status)&&valid(r.ref_status))
 if(x.length<2)return
 const a=average(x.map(r=>r.reference)),b=average(x.map(r=>r.observed))
 const xx=sum(x.map(r=>(r.reference-a)**2))
 if(xx<1e-10)return
 const gain=sum(x.map(r=>(r.reference-a)*(r.observed-b)))/xx
 const bias=b-a*gain
 if(!Number.isFinite(gain)||!Number.isFinite(bias)||gain<.01||gain>100||Math.abs(bias)>5000)throw Error('第 '+x[0].row+' 行起 '+x[0].channel+' 的拟合超出增益或偏置范围')
 return {gain,bias}
}
export function calibrate(raw,cfg,relative=false){
 const rows=parseData(raw,cfg),next=structuredClone(cfg),items=[],changes=[]
 const basis=new Set(rows.map(r=>r.basis||'raw'))
 if(basis.size!==1||![...basis].every(b=>['raw','configured'].includes(b)))throw Error('同表参考值须使用一致的参数基准')
 relative=relative||basis.has('configured')
 const channels=[...new Set(rows.map(r=>r.channel))]
 const group=new Map(),predictors=new Map()
 for(const r of rows){if(!group.has(r.channel))group.set(r.channel,[]);group.get(r.channel).push(r)}
 for(const channel of channels){
   const list=group.get(channel),fitRows=list.filter(r=>r.split==='fit'),review=list.filter(r=>r.split==='verify')
   const device=next.devices.find(d=>d.id===channel)
   let update=null,before=null
   let predict=r=>r.reference
   if(device&&fitRows.length){
     const proposal=fit(fitRows)
     if(proposal){
       before={gain:device.gain,bias:device.bias}
       update=relative?{gain:before.gain*proposal.gain,bias:before.bias*proposal.gain+proposal.bias}:proposal
       Object.assign(device,update)
       predict=r=>proposal.gain*r.reference+proposal.bias
     }
   }else if(Object.hasOwn(measured,channel)&&fitRows.length){
     const values=fitRows.filter(r=>valid(r.status)&&valid(r.ref_status)).map(r=>r.observed)
     if(values.length){
      const [group,key]=channel.split('.')
      const v=median(values);before={[key]:next[group][key]};update={[key]:v}
      next[group][key]=v;predict=()=>v
     }
   }
   predictors.set(channel,predict)
   if(update)changes.push({channel,before,update})
   const cases=new Map()
   for(const r of review){
    const label=JSON.stringify([r.scenario,r.session]);if(!cases.has(label))cases.set(label,[]);cases.get(label).push(r)
   }
   const runs=[...cases.values()].map(set=>({scenario:set[0].scenario,session:set[0].session,...summarise(set,predict)}))
   items.push({channel,unit:list[0].unit,before,update,fit:fitRows.length?summarise(fitRows,predict):null,
     verify:review.length?summarise(review,predict):null,runs,
     points:list.filter(a=>valid(a.status)&&valid(a.ref_status)).map(a=>[a.t_s,a.observed,predict(a),a.split,a.session,a.scenario])})
 }
 validateConfig(next)
 const source=rows[0].source
 const fitSessions=[...new Set([...(cfg.calibration?.fitSessions||[]),...rows.filter(r=>r.split==='fit').map(r=>r.session)])]
 if(fitSessions.length>256)throw Error('独立拟合轮次过多，请导出并新建标定版本')
 if(changes.length)next.calibration={version:1+(cfg.calibration?.version||0),source,config:cfg.camera.kind,changes,fitSessions}
 return {next,source,items,changes,size:rows.length,rows,assessment:assess(cfg,rows,predictors)}
}
export function modelCSV(cfg){
 const out=[columns]
 for(const d of cfg.devices){
  const scale=({mag:2050,camera:185,photo:2600,tof:1700,imu:65,sonar:1550,encoder:700})[d.kind]
  const bias=d.kind==='imu'?.4:d.kind==='encoder'?0:3
  for(let r=0;r<4;r++)for(let j=0;j<32;j++){
   const base=round(scale*(.15+.8*j/31)+r*.1,5)
   out.push(['synth-'+r,'synthetic',cfg.camera.kind,r?'verify':'fit',round((j+1)/d.hz,6),d.id,primary[d.kind],base,round(1.025*base+bias,7),'ok','ok',d.delayMs,d.delayMs,'linear-test',...context.map(()=> '')])
  }
 }
 return csv(out)
}
export function acceptanceCSV(cfg){
 const header=['config','category','scenario','channel','unit','sessions','samples_per_session','requirement']
 return csv([header,...tasks(cfg).map(t=>[cfg.camera.kind,names[t.category],t.scenario,t.channel,t.unit,3,t.category==='motion'?1:30,t.rule])])
}
export function logHeader(){return csv([columns])}
export function scoresCSV(summary){
 return csv([['配置','数据来源','分类','通道','工况','轮次','状态','判据','问题','参考中位数','实测中位数','相对误差'],
 ...summary.results.map(z=>[summary.config,summary.source,names[z.category],z.channel,z.scenario,z.metrics.length,labels[z.state],z.rule,z.messages.join('、'),z.scope.reference,z.scope.observed,z.scope.relative])])
}
function chart(items,sel){
 const z=items[sel],canvas=$('#fit-plot'),ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height
 ctx.fillStyle='#f3f7f8';ctx.fillRect(0,0,w,h)
 if(!z.points.length){
   $('#fit-metrics').textContent=z.channel+'　此组未取得有效数值对，仍会保留全部状态记录。'
   return
 }
 const points=z.points
 let lo=Infinity,hi=-Infinity
 for(const p of points){lo=Math.min(lo,p[1],p[2]);hi=Math.max(hi,p[1],p[2])}
 const margin=44
 for(let k=1;k<=2;k++){
  ctx.strokeStyle=k===1?'#035f81':'#d26c23';ctx.lineWidth=k===1?3:2;ctx.setLineDash(k===1?[]:[9,5]);ctx.beginPath()
  for(let i=0;i<points.length;i++){
   const x=margin+44+(w-2*margin-44)*i/Math.max(1,points.length-1),y=h-30-(h-60)*(points[i][k]-lo)/Math.max(1e-8,hi-lo)
   if(i===0||points[i-1][4]!==points[i][4])ctx.moveTo(x,y)
   else ctx.lineTo(x,y)
  }
  ctx.stroke()
 }
 ctx.fillStyle='#486577';ctx.font='17px Consolas';ctx.fillText(num(lo,2),5,h-24);ctx.fillText(num(hi,2),5,32)
 const info=z.verify||z.fit
 $('#fit-metrics').innerHTML=kv({'通道':z.channel+' · '+z.unit,'输入 / 有效':info.count+' / '+info.usable,'平均绝对误差':num(info.mae,4),'绝对误差 P95':num(info.p95,4),'无效率':num(info.invalid*100,2)+'%','延迟中位差':info.lagDelta===null?'未提供':num(info.lagDelta,2)+' ms','独立验证工况轮次':z.runs.length})
}
export function showFit(app,result,name){
 const rows=result.items.map((z,i)=>'<tr><td><button class="plain" data-plot="'+i+'">'+esc(z.channel)+'</button></td><td>'+esc(z.update?Object.entries(z.update).map(([k,v])=>k+' '+round(v,6)).join('　'):'保留原值')+'</td><td>'+num(z.fit?.mae,4)+'</td><td>'+num(z.verify?.mae,4)+'</td></tr>').join('')
 const resultRows=result.assessment.summary.map(s=>'<tr><td>'+esc(s.name)+'</td><td>'+s.total+'</td><td>'+s.ok+'</td><td>'+s.fail+'</td><td>'+s.missing+'</td></tr>').join('')
 const body=dialog('标定对照 · '+name,'<div class="note '+(result.source==='synthetic'?'warn':'')+'">'+(result.source==='synthetic'?'合成自测，不能用于实车签收。':'来源由文件标为实测，仍需核查测量与安装条件。')+' '+result.size+' 条记录，拟更新 '+result.changes.length+' 项。验证记录不参与拟合。</div>'+
  (result.pairing?'<div class="note '+(result.pairing.unmatched?'warn':'')+'"><b>双日志对齐</b>　配对 '+result.size+' 条，未配对仿真 '+result.pairing.left+' 条、观测 '+result.pairing.right+' 条。最大时差 '+num(result.pairing.maxMs,3)+' ms。'+(result.pairing.unmatched?'请核查丢帧与时间基准。':'')+'<button id="pair-save">导出配对 CSV</button></div>':'')+
  (result.bench?'<div class="note"><b>台架估算</b>　'+result.bench.rows.length+' 条原始测量。表中拟合误差只反映各次估算相对中位数的偏差。'+result.bench.warnings.map(v=>'<p>'+esc(v)+'</p>').join('')+'<button id="bench-export">导出估算参数 CSV</button></div>':'')+
  '<div class="scrollbox"><table><thead><tr><th>通道</th><th>参数建议</th><th>拟合 MAE</th><th>验证 MAE</th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
  '<p>点选通道查看样本。蓝色为观测，橙色虚线为预测。下方指标优先使用独立验证记录。</p>'+
  '<canvas id="fit-plot" width="1080" height="270" style="width:100%;margin:12px 0"></canvas><div id="fit-metrics"></div>'+
  '<details><summary>独立验证 · 当前安装与工况</summary><p>按实施计划 7.3 和 P4-03 逐项核对。合成样本仅用于测试工具。未匹配规范工况的 '+result.assessment.unclassified+' 条记录保留在原始对照中。</p>'+
  '<div class="scrollbox"><table><thead><tr><th>类别</th><th>要求</th><th>数值达标</th><th>超限</th><th>证据不足</th></tr></thead><tbody>'+resultRows+'</tbody></table></div><div class="actions"><button id="report-matrix">导出逐项 CSV</button></div></details>'+
  '<div class="toolbar"><button id="fit-export">导出报告</button><button id="fit-cancel">取消</button><button id="fit-apply" class="strong">应用并复位</button></div>',true)
 body.querySelectorAll('[data-plot]').forEach(el=>el.onclick=()=>chart(result.items,Number(el.dataset.plot)))
 chart(result.items,0)
 if(result.pairing)$('#pair-save').onclick=()=>download('NeedleMini-paired.csv',result.pairing.csv,'text/csv')
 if(result.bench)$('#bench-export').onclick=()=>download('NeedleMini-estimates.csv',result.bench.converted,'text/csv')
 $('#report-matrix').onclick=()=>download('NeedleMini-comparison.csv',scoresCSV(result.assessment),'text/csv')
 $('#fit-export').onclick=()=>saveJson('NeedleMini-calibration.json',{version:2,assessment:result.assessment,installation:app.cfg.car,devices:app.cfg.devices,source:result.source,config:app.cfg.camera.kind,changes:result.changes,items:result.items,observations:result.rows,bench:result.bench,pairing:result.pairing?{...result.pairing,csv:undefined}:undefined})
 $('#fit-cancel').onclick=closeDialog
 $('#fit-apply').disabled=!result.changes.length||!!app.replay
 $('#fit-apply').onclick=safe(async()=>{
    const old=structuredClone(app.cfg)
    await app.apply(result.next,'参数已更新，可在调校中回滚')
    app.undo=old;app.settings();closeDialog()
 })
}

