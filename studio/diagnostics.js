import {$,esc,num,safe,set,saveJson} from './common.js'
import {inspect,defaults,breakNames} from './evidence.js'
const fields={
 weak:['双路和 ≤',0,8190,1],ratio:['绝对差比 ≥',.01,1,.01],cut:['亮点阈值',0,255,1],
 hold:['持续 ms',5,3000,5],atMs:['时间 ms',5,3600000,5]
}
const time=t=>num(t/1000,3)+' s'
const fmt=n=>Number.isFinite(n)?Number(n.toPrecision(6)):'—'
export class Diagnostics{
 constructor(lab){
   this.lab=lab;this.rules={...defaults};this.enabled=false
   $('#lab-diagnose').innerHTML=
     '<div class="lab-row lab-subhead"><strong>异常定位</strong><span id="d-count"></span><button id="d-scan">分析当前数据</button><button id="d-save">导出证据</button></div>'+
     '<div class="lab-row d-statement"><span id="d-state" role="status">条件暂停未启用</span><button id="d-last" hidden>定位暂停点</button></div>'+
     '<details id="d-settings"><summary>仿真条件暂停与分析阈值</summary>'+
     '<div id="d-switches" class="lab-row">'+Object.entries(breakNames).map(([key,label])=>'<label><input type="checkbox" id="d-'+key+'">'+label+'</label>').join('')+'</div>'+
     '<div id="d-values" class="lab-row">'+Object.entries(fields).map(([key,[name,min,max,step]])=>'<label>'+name+'<input type="number" id="d-'+key+'" min="'+min+'" max="'+max+'" step="'+step+'" value="'+defaults[key]+'" required></label>').join('')+'</div>'+
     '<div class="lab-row"><button id="d-apply" class="lab-action">应用到仿真</button><button id="d-clear">全部解除</button></div>'+
     '<p>条件需在暂停时设置，本次会话内生效。电磁以 coilL / coilR 原始 ADC 判定，图像使用首个有效相机。持续时间按 5 ms 向上取整，仅用于电磁、视觉和未起步条件。碰撞、过门、罚时和指定时间单独触发。不会暂停串口设备。</p></details>'+
     '<div class="lab-row"><strong>事件</strong><select id="d-filter" aria-label="事件筛选"></select><span id="d-hint"></span></div>'+
     '<div id="d-events" class="d-list"></div>'+
     '<div class="lab-row"><strong>变量监视</strong><span id="d-watch-time"></span></div>'+
     '<div id="d-watch" class="d-list"></div>'+
     '<p>点击异常点跳到对应波形或画面。诊断只提示可疑时段，转向符号、电压变化和启动过程请结合车模核实。分析使用当前缓存，点击分析可重新扫描最新一段。</p>'
   $('#d-apply').onclick=safe(()=>this.apply(true))
   $('#d-clear').onclick=safe(()=>this.apply(false))
   $('#d-scan').onclick=safe(()=>this.scan())
   $('#d-filter').onchange=()=>this.list()
   $('#d-save').onclick=safe(()=>{
     this.scan()
     const {label,dropped,trimmed,discarded,rows}=this.trace
     saveJson('穿针引线-诊断.json',{version:1,label,dropped,trimmed,discarded,rows:rows.length,
       settings:this.read(),adc:Number($('#scope-adc').value),...this.summary,paused:this.trace===lab.sim?this.last:null})
   })
   $('#d-last').onclick=()=>{
     lab.select('sim');this.goto(this.last.t,['left','right','speed','steer','contact','passed','penalty'])
   }
 }
 restore(settings){
   for(const [k,v] of Object.entries(settings.pause||{})){
     if(Object.hasOwn(fields,k)&&Number.isFinite(v))$('#d-'+k).value=v
     if(Object.hasOwn(breakNames,k))$('#d-'+k).checked=v===true
   }
 }
 read(){
   const rules={}
   for(const k of Object.keys(fields)){
     const el=$('#d-'+k)
     if(!el.checkValidity()){el.closest('details').open=true;el.reportValidity();throw Error('请核对暂停阈值')}
     rules[k]=el.valueAsNumber
   }
   for(const k of Object.keys(breakNames))rules[k]=$('#d-'+k).checked
   return rules
 }
 async apply(active){
   const app=this.lab.app
   if(app.running||app.busy||app.replay)throw Error('请先暂停仿真或退出回放')
   const rules=active?this.read():{...defaults}
   if(active&&!Object.keys(breakNames).some(k=>rules[k]))throw Error('请选择至少一个暂停条件')
   if(app.loaded)await app.exclusive(()=>this.install(rules))
   this.enabled=active;this.rules=rules
   if(!active)for(const key of Object.keys(breakNames))$('#d-'+key).checked=false
   this.lab.settings.pause=active?{...rules}:Object.fromEntries(Object.keys(fields).map(k=>[k,Number($('#d-'+k).value)]))
   this.lab.save();this.last=null;this.state()
   $('#d-settings').open=false
   if(active)this.scan()
 }
 async install(rules=this.rules){
   const app=this.lab.app
   await app.api.player('breakpoints',{breakpoints:rules,offset:app.frame.tick-1})
 }
 state(){
   const info=this.enabled?'已启用 · '+Object.keys(breakNames).filter(k=>this.rules[k]).map(k=>breakNames[k]).join(' / '):'条件暂停未启用'
   set('#d-state',this.last?this.last.reason+' · '+time(this.last.t)+' · 第 '+this.last.tick+' 步':info)
   $('#d-last').hidden=!this.last
 }
 stop(f,reason){
   if(this.last?.tick===f.tick&&this.last?.reason===reason)return
   this.last={reason,t:f.tick*5,tick:f.tick}
   this.state()
   if(this.lab.mode==='diagnose'&&this.lab.trace===this.lab.sim){
     this.lab.seek(this.last.t)
     this.scan(true)
   }
 }
 sample(f){
   if(f.tick===0&&this.last){this.last=null;this.state()}
 }
 open(){this.scan(true)}
 scan(quiet=false){
   const t=this.trace=this.lab.trace
   this.version=t.version
   let rules
   try{rules=this.read()}catch(e){if(!quiet)throw e;rules=this.rules}
   this.summary=inspect(t,rules,Number($('#scope-adc').value))
   const {total,step,entries,counts}=this.summary
   set('#d-count',total+' 处 · '+t.rows.length+' 点'+(step?' · 周期中位数 '+num(step,2)+' ms':''))
   const el=$('#d-filter'),previous=el.value
   el.replaceChildren(new Option('所有事件',''))
   for(const [code,count] of Object.entries(counts)){
     const item=entries.find(x=>x.code===code)
     if(item)el.add(new Option(item.name+' · '+count,code))
   }
   if(counts[previous])el.value=previous
   this.list()
 }
 list(){
   const name=$('#d-filter').value,box=$('#d-events')
   const entries=this.summary.entries.filter(e=>!name||e.code===name)
   box.replaceChildren()
   for(const e of entries){
     const b=document.createElement('button')
     b.innerHTML='<time>'+time(e.t)+'</time><strong>'+esc(e.name)+'</strong><span>'+esc(e.proof)+'</span><small>'+(e.vision?'看画面':'看波形')+' ›</small>'
     b.onclick=()=>this.goto(e.t,e.keys,e.vision)
     box.append(b)
   }
   if(!box.childElementCount)box.textContent=this.trace.rows.length?'当前可用通道未触发规则。':'先试跑或导入串口日志，再分析异常。'
 }
 goto(t,keys,vision=false){
   const lab=this.lab,trace=lab.trace
   if(!vision){
     lab.scope.custom=keys.filter(k=>trace.keys.has(k)).slice(0,8)
     lab.scope.signature=null;$('#scope-group').value='custom'
   }
   lab.open(vision?'vision':'scope');lab.seek(t)
 }
 render(trace,row){
   if(trace!==this.trace||(!this.version&&trace.version))this.scan(true)
   set('#d-hint',(this.summary.total>600?'列出前 600 处 · ':'')+(trace.version!==this.version?'有新数据，点击分析刷新':''))
   const box=$('#d-watch')
   const keys=[...trace.keys].filter(k=>k.startsWith('dbg_'))
   set('#d-watch-time',row?time(row.t):'')
   if(!keys.length){
     set(box,'在 Keil 工程填写要监视的变量，例如 main.c:light_level。编译后在这里查看读数、范围和波形。')
     this.watchTrace=null
     return
   }
   if(trace!==this.watchTrace||this.watchKeys!==keys.join('/')){
     this.watchTrace=trace;this.watchKeys=keys.join('/')
     box.replaceChildren()
     for(const key of keys){
       const btn=document.createElement('button')
       btn.innerHTML='<strong>'+esc(key.slice(4))+'</strong><b></b><span></span><small>看波形 ›</small>'
       btn.onclick=()=>this.goto(Number(btn.dataset.at),[key,'left','right','speed','steer'])
       box.append(btn)
     }
   }
   const rows=trace.rows
   keys.forEach((key,j)=>{
     let low=Infinity,high=-Infinity,observation
     // A controller consumes tick n and produces the state at n+1. Keep
     // the input timestamp visible without filling missing trace samples.
     for(const r of rows)if(Number.isFinite(r[key])){
       low=Math.min(low,r[key]);high=Math.max(high,r[key])
       if(row&&r.t<=row.t&&row.t-r.t<=10)observation=r
     }
     const b=box.children[j]
     b.dataset.at=observation?.t??row?.t??0
     set($('b',b),fmt(observation?.[key]))
     set($('span',b),(observation?'采样 '+time(observation.t)+' · ':'')+'范围 '+fmt(low)+' ～ '+fmt(high))
   })
 }
}
