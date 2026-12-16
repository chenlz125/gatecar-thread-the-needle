import {$,esc,csv,dialog,download,safe} from './common.js'
import {calibrate,parse,parseData,modelCSV,showFit} from './calibration.js'
const columns='session,source,config,split,t_s,channel,unit,value,status,latency_ms,scenario,span,resolution,value_y'.split(',')
const combined='session,source,config,split,t_s,channel,unit,reference,observed,ref_status,status,latency_ms,sim_latency_ms,scenario,span,resolution,reference_y,observed_y'.split(',')
const table=(header,rows)=>csv([header,...rows.map(r=>header.map(k=>r[k]??''))])
export function pairExample(cfg,side,blank=false){
 const model=side==='sim'
 const rows=blank?[]:parseData(modelCSV(cfg),cfg).map(r=>({...r,source:model?'sim':'synthetic',t_s:r.t_s+(model?0:.002),value:model?r.reference:r.observed}))
 return table(columns,rows)
}
function stream(text,cfg,model){
 if(text.length>40000000)throw Error('请按场次拆分至 40 MB 内')
 const lines=text.replace(/^\ufeff/,'').trimEnd().split(/\r\n|\r|\n/),header=parse(lines.shift()||'',1)
 if(new Set(header).size!==header.length||columns.slice(0,11).some(k=>!header.includes(k)))throw Error('双日志列名重复或缺列，请对照模板')
 const list=[]
 for(const [i,line] of lines.entries()){
  if(!line.trim())continue
  const parts=parse(line,i+2)
  if(parts.length!==header.length)throw Error('第 '+(i+2)+' 行列数错误')
  const r=Object.fromEntries(header.map((k,j)=>[k,parts[j]]))
  if(model?r.source!=='sim':!['real','synthetic'].includes(r.source))throw Error('第 '+(i+2)+' 行 source 错误，仿真填 sim，观测填 real 或 synthetic')
  for(const k of ['session','scenario','status'])if(!/^[\p{L}\p{N}_][\p{L}\p{N}_.-]{0,99}$/u.test(r[k]))throw Error('第 '+(i+2)+' 行 '+k+' 标识无效')
  for(const k of ['value','value_y','latency_ms','span','resolution','t_s'])if(r[k]!==undefined&&r[k]!==''){
   if(!/^[-+]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(r[k])||!Number.isFinite(+r[k]))throw Error('第 '+(i+2)+' 行 '+k+' 数值错误')
   r[k]=+r[k]
  }
  list.push({...r,source:model?'synthetic':r.source,reference:r.value,observed:r.value,ref_status:r.status,reference_y:r.value_y,observed_y:r.value_y})
 }
 return parseData(table(combined,list),cfg)
}
export function align(model,actual,cfg,offsetMs=0,toleranceMs=3){
 if(!Number.isFinite(offsetMs)||Math.abs(offsetMs)>600000||!Number.isFinite(toleranceMs)||toleranceMs<0||toleranceMs>1000)throw Error('偏移范围 ±600000 ms，容差 0–1000 ms')
 const sim=stream(model,cfg,true),obs=stream(actual,cfg,false)
 const key=r=>[r.session,r.channel,r.scenario,r.split].join('|')
 const groups=new Map(),sessions=new Map(),matched=[],errors=[],byChannel={}
 for(const r of [...sim,...obs]){
  if(sessions.has(r.session)&&sessions.get(r.session)!==r.split)throw Error('两份日志的训练和验证轮次冲突')
  sessions.set(r.session,r.split)
 }
 for(const r of obs){
  const k=key(r)
  if(!groups.has(k))groups.set(k,{i:0,rows:[]})
  groups.get(k).rows.push(r)
 }
 for(const a of sim){
  const g=groups.get(key(a))
  if(!g)continue
  const delta=i=>(g.rows[i].t_s-a.t_s)*1000-offsetMs
  while(g.i<g.rows.length&&delta(g.i)<-toleranceMs-1e-7)g.i++
  while(g.i+1<g.rows.length&&Math.abs(delta(g.i+1))+1e-7<Math.abs(delta(g.i)))g.i++
  if(g.i>=g.rows.length||Math.abs(delta(g.i))>toleranceMs+1e-7)continue
  const dt=delta(g.i),b=g.rows[g.i++]
  errors.push(Math.abs(dt))
  matched.push({...b,t_s:a.t_s,reference:a.reference,ref_status:a.status,reference_y:a.reference_y,sim_latency_ms:a.latency_ms,span:b.span||a.span,resolution:b.resolution||a.resolution,observed_t_s:b.t_s,delta_ms:dt})
 }
 if(!matched.length)throw Error('未匹配到样本，请核对轮次、通道、工况、分组及钟差')
 const converted=table([...combined,'observed_t_s','delta_ms','basis'],matched.map(r=>({...r,basis:'configured'})))
 const result=calibrate(converted,cfg,true)
 for(const item of result.items)byChannel[item.channel]={fit:item.fit?.count||0,verify:item.verify?.count||0}
 const left=sim.length-matched.length,right=obs.length-matched.length
 result.pairing={offsetMs,toleranceMs,byChannel,left,right,unmatched:left+right,maxMs:errors.reduce((a,b)=>Math.max(a,b),0),csv:converted}
 return result
}
async function hash(file){
 if(!globalThis.crypto?.subtle)return null
 return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await file.arrayBuffer())),n=>n.toString(16).padStart(2,'0')).join('')
}
export function wizard(app){
 const cfg=app.cfg,mode=cfg.camera.kind
 dialog('实车标定 · 双日志对齐',
 '<h3>1　准备同一轮的两份 CSV · '+esc(mode)+'</h3><p>两个文件按场次、通道、工况和分组对应。仿真侧用 sim，观测侧用 real 或 synthetic。各通道时间递增。拟合用 fit，验证用独立的 verify 轮次。</p>'+
 '<div class="actions"><button id="pair-blank">空白表头</button><button id="pair-sim">仿真例表</button><button id="pair-obs">合成观测例表</button></div>'+
 '<details><summary>从本轮仿真提取参考 CSV</summary><p>先开启记录、运行并暂停。时间取采样时刻，视觉取整帧平均灰度。多分区 ToF 主值取首区，惯性主值取 gz。独立验证另含分区和各轴。圆柱与车辆在记录页单独导出。</p>'+
 '<label>场次 <input id="ref-session" value="run-01"></label> <label>工况 <input id="ref-case" value="straight"></label> <select id="ref-split"><option value="fit">拟合</option><option value="verify">验证</option></select> <button id="ref-export">导出本轮参考</button></details>'+
 '<h3>2　载入日志</h3><p>仿真参考　<input id="pair-model" type="file" accept=".csv"></p><p>实车观测　<input id="pair-actual" type="file" accept=".csv"></p>'+
 '<h3>3　校正时钟</h3><p>偏移 = 观测时钟 − 仿真时钟。按时间顺序取容差内最近点，同一样本只用一次。例表偏移为 +2 ms。</p>'+
 '<label>偏移 ms <input id="pair-offset" type="number" value="0" step="0.1"></label>　<label>容差 ms <input id="pair-range" type="number" value="3" min="0" max="1000" step="0.1"></label>'+
 '<div class="toolbar"><button id="pair-demo">合成演练</button><button id="pair-run" class="strong">对齐并预览</button></div>',true)
 const save=(id,str)=>download(mode+'-'+id+'.csv',str,'text/csv')
 $('#pair-blank').onclick=()=>save('blank',pairExample(cfg,'sim',true))
 for(const id of ['sim','obs'])$('#pair-'+id).onclick=()=>save(id,pairExample(cfg,id))
 $('#ref-export').onclick=safe(async()=>app.api.export(await app.api.send('files',{op:'reference',session:$('#ref-session').value,scenario:$('#ref-case').value,split:$('#ref-split').value})))
 $('#pair-demo').onclick=safe(()=>showFit(app,align(pairExample(cfg,'sim'),pairExample(cfg,'obs'),cfg,2,1),'双日志合成演练'))
 $('#pair-run').onclick=safe(async()=>{
   const a=$('#pair-model').files[0],b=$('#pair-actual').files[0]
   if(!a||!b)throw Error('请选择仿真与观测两份 CSV')
   if(Math.max(a.size,b.size)>40000000)throw Error('每个文件最多 40 MB')
   const result=align(await a.text(),await b.text(),cfg,$('#pair-offset').valueAsNumber,$('#pair-range').valueAsNumber)
   result.pairing.inputs=await Promise.all([a,b].map(async f=>({name:f.name,sha256:await hash(f)})))
   showFit(app,result,'双日志对齐')
 })
}
