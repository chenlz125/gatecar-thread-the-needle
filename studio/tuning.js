import {$,esc,num,safe,set,saveJson} from './common.js'
const params={
 kp:['电磁 Kp',-90,90,.1,5],ki:['电磁 Ki',-60,60,.1,0],kd:['电磁 Kd',-5,5,.001,0],
 gyro:['Z 轴阻尼',-1,1,.001,.043],vision:['视觉增益',-60,60,.1,5.5],trim:['舵角修正 °',-15,15,.1,0],
 limit:['电磁限幅 °',0,45,.1,1.3],cruise:['巡航 m/s',0,8,.01,.34],fan:['风机 %',0,100,1,20]
}
const keys=Object.keys(params)
const defaults=()=>Object.fromEntries(keys.map(k=>[k,params[k][4]]))
const clean=n=>Number(n.toPrecision(7))
const fmt=v=>Number.isFinite(v)?String(clean(v)):'—'
const when=step=>num(step*.005,3)+' s'
export class Tuning{
 constructor(lab){
   this.lab=lab;this.history=[];this.noClock=this.ownSource=true;this.current=defaults()
   $('#lab-tune').innerHTML=
    '<div class="lab-row lab-subhead"><strong id="t-title">仿真在线调参</strong><span id="t-clock"></span><button id="t-wave">查看响应波形</button></div>'+
    '<div class="d-statement lab-row"><span id="t-status" role="status">仅修改本轮仿真。实车写入只在「实车」页单独确认。</span></div>'+
    '<div id="t-pilot"><div id="t-controls">'+keys.map(k=>{
      const [name,lo,hi,step,v]=params[k]
      return '<label>'+name+'<input id="t-'+k+'" type="number" min="'+lo+'" max="'+hi+'" step="'+step+'" value="'+v+'" required></label>'
    }).join('')+'</div>'+
    '<div id="t-live" class="lab-row"></div><div class="lab-row"><button class="lab-action" id="t-apply">应用到本轮</button>'+
    '<button id="t-undo">撤销上次</button><button id="t-reset">填入默认值</button>'+
    '<button id="t-snapshot">保存预设</button><select id="t-presets" aria-label="历史预设"></select><button id="t-recall">填入预设</button></div>'+
    '<p>感知闭环每 10 ms 更新转向。电磁 PID 带积分限幅和微分滤波，叠加视觉修正及陀螺仪阻尼。应用时清空积分和微分历史。巡航受「调校」限速及避障约束。填入或保存预设不会自动应用，复位会还原默认值。</p></div>'+
    '<div id="t-keil" hidden><div class="lab-row"><select id="t-var" aria-label="仿真可调变量"></select><span id="t-readback"></span></div>'+
    '<div class="lab-row"><label>待写入值<input id="t-number" type="number" required></label><button class="lab-action" id="t-write">更新仿真变量</button><button id="t-rollback">撤销上次</button></div>'+
    '<p>仅向当前 Keil 仿真程序传递一次修改，下一控制步生效。暂停时可单步观察。变量如被代码再次赋值，以回读为准。重新加载或复位会清除改动。</p></div>'+
    '<div id="t-empty" class="lab-note" hidden></div>'+
    '<details id="t-log"><summary>调参记录与导出</summary><div class="lab-row"><button id="t-export">导出参数与记录</button></div><div id="t-events"></div></details>'
   $('#t-apply').onclick=safe(()=>this.apply(this.read()))
   $('#t-reset').onclick=()=>this.fill(defaults())
   $('#t-undo').onclick=safe(()=>this.apply(this.before,true))
   $('#t-wave').onclick=()=>{
     const t=this.lab.sim
     this.lab.select('sim')
     const keys=this.program?this.fields.map(x=>'dbg_'+x.name).slice(0,4):['pidP','pidI','pidD','diff']
     this.lab.diagnostics.goto(t.rows.at(-1)?.t??0,[...keys,'steer','speed','target','fan'])
     this.lab.follow=true;this.lab.render(true)
   }
   $('#t-snapshot').onclick=safe(()=>{
     const list=this.lab.settings.presets||[]
     const item={label:new Date().toLocaleString()+' · Kp '+$('#t-kp').value,values:this.read()}
     this.lab.settings.presets=[item,...list].slice(0,10)
     this.lab.save();this.restore(this.lab.settings)
     this.note('已保存输入值。选择预设后可先检查，再应用到本轮。')
   })
   $('#t-recall').onclick=()=>{
     const item=this.lab.settings.presets?.[$('#t-presets').value]
     if(item)this.fill(item.values)
   }
   $('#t-export').onclick=()=>saveJson('仿真调参记录.json',{pilot:this.current,presets:this.lab.settings.presets||[],history:this.history})
   $('#t-var').onchange=()=>this.field(true)
   $('#t-write').onclick=safe(()=>this.write(false))
   $('#t-rollback').onclick=safe(()=>this.write(true))
   this.bindings()
 }
 note(text,alert=false){set('#t-status',text);$('#t-status').classList.toggle('alert',alert)}
 restore(data){
   const list=Array.isArray(data.presets)?data.presets.slice(0,10):[]
   $('#t-presets').replaceChildren(...list.map((v,i)=>new Option(v.label,i)))
   $('#t-recall').disabled=$('#t-presets').disabled=!list.length
   $('#t-presets').hidden=!list.length
 }
 fill(values){
   for(const k of keys)$('#t-'+k).value=values[k]
   this.note('已填入，点击「应用到本轮」后生效。')
 }
 read(){
   const result={}
   for(const k of keys){
     const el=$('#t-'+k)
     if(!el.reportValidity())throw Error('请核对 '+params[k][0])
     result[k]=el.valueAsNumber
   }
   return result
 }
 loaded(reply){
   this.id=(this.id||0)+1
   this.before=null;this.undo=null;this.pending=null;this.values={}
   this.current=defaults()
   if(reply.pilot)for(const k of keys)if(Number.isFinite(reply.pilot[k]))this.current[k]=clean(reply.pilot[k]*(k==='fan'?100:1))
   this.fill(this.current)
   this.note('仅修改本轮仿真。实车写入只在「实车」页单独确认。')
   this.bindings()
 }
 get program(){const app=this.lab.app;return app.controller==='local-native'?app.keilState?.program:null}
 get fields(){return this.program?.keil?.parameters||[]}
 get selected(){return this.fields[Number($('#t-var').value)]}
 get writable(){
   const a=this.lab.app
   return a.loaded&&!a.busy&&!a.replay&&!a.frame?.race?.ended&&!this.busy
 }
 bindings(){
   const el=$('#t-var'),program=this.program
   this.build=program?.build
   el.replaceChildren(...this.fields.map((p,i)=>new Option(p.file+' · '+p.name,i)))
   this.field(true)
 }
 field(reset=false){
   const p=this.selected
   if(!p)return
   const input=$('#t-number'),value=this.values?.[p.name]
   if(reset){
     input.min=p.lo;input.max=p.hi;input.step=p.step
     input.value=Number.isFinite(value)?clean(value):''
   }
   if(!input.value&&document.activeElement!==input&&Number.isFinite(value))input.value=clean(value)
   set('#t-readback','回读 '+fmt(value)+' · 范围 '+p.lo+' ～ '+p.hi+' · 步长 '+p.step)
   $('#t-write').disabled=!this.writable||!!this.pending||!Number.isFinite(value)
   $('#t-rollback').disabled=!this.writable||!!this.pending||this.undo?.slot!==Number($('#t-var').value)
 }
 record(row){
   this.history.unshift({session:this.id,at:new Date().toISOString(),...row})
   this.history.length=Math.min(this.history.length,80)
   $('#t-events').innerHTML=this.history.map(h=>'<p>'+esc(when(h.tick)+' · '+h.label)+'</p>').join('')
 }
 async apply(next,undo=false){
   const app=this.lab.app
   if(!next||!this.writable||app.controller!=='demo')throw Error('请先启动感知闭环仿真')
   this.busy=true;this.render()
   const id=this.id
   try{
     const previous=this.current
     const reply=await app.api.player('pilot',{pilot:{...next,fan:next.fan/100},offset:app.frame.tick-1})
     if(this.id!==id||!app.loaded)return
     if(!reply.pilot||!keys.every(k=>Math.abs(reply.pilot[k]*(k==='fan'?100:1)-next[k])<1e-6))throw Error('未收到匹配的仿真参数回读')
     const changes=keys.filter(k=>previous[k]!==next[k]).map(k=>params[k][0]+' '+previous[k]+' → '+next[k])
     this.before=undo?null:previous;this.current=next
     this.fill(next)
     const label=changes.join('、')||'参数未变，重置了 PID 历史'
     this.record({tick:reply.steps,label,previous,next,source:'pilot'})
     this.note((undo?'已撤销':'已生效')+' · '+when(reply.steps)+' · '+label)
   }finally{this.busy=false;this.render()}
 }
 async write(rollback){
   const app=this.lab.app,p=this.selected,slot=Number($('#t-var').value),el=$('#t-number')
   if(!this.writable||this.pending||!p||!this.program?.build)throw Error('请先启动可调 Keil 工程')
   if(rollback){
     if(this.undo?.slot!==slot)return
     el.value=this.undo.value
   }
   if(!el.reportValidity())return
   const value=el.valueAsNumber,previous=this.values[p.name]
   if(!Number.isFinite(previous))throw Error('等待本轮变量读数')
   const change={slot,value,previous,rollback,build:this.program.build,name:p.name,step:app.frame.tick}
   this.pending=change;this.busy=true;this.field()
   this.note('正在提交给仿真进程…')
   try{
     const r=await app.api.player('parameter',{slot,level:value,build:change.build,offset:change.step-1})
     if(this.pending===change){
       change.step=r.steps
       this.note('已提交，等待第 '+(r.steps+1)+' 步回读。暂停时请单步一次。')
     }
   }catch(e){if(this.pending===change)this.pending=null;throw e}
   finally{this.busy=false;this.field()}
 }
 acknowledge(tick,values){
   if(!this.program||this.program.build!==this.build)return
   for(const p of this.fields)if(Number.isFinite(values[p.name]))this.values[p.name]=values[p.name]
   const edit=this.pending
   if(!edit||tick<edit.step)return
   if(values._nt_ack===undefined){
     if(tick-edit.step>64){this.pending=null;this.note('未收到本次修改应答，请核对回读值。',true)}
     return
   }
   this.pending=null
   const actual=values[edit.name],ok=values._nt_ack===1
   const fit=ok&&Number.isFinite(actual)&&Math.abs(actual-edit.value)<=1e-6*Math.max(1,Math.abs(edit.value))
   if(ok)this.undo=edit.rollback?null:{slot:edit.slot,value:edit.previous}
   const label=edit.name+'　'+fmt(edit.previous)+' → '+fmt(edit.value)+' · 回读 '+fmt(actual)
   this.record({tick,label,source:'keil',...edit,actual,accepted:ok})
   this.note((!ok?'类型或范围不兼容，已拒绝':!fit?'程序已改写该值，请核对赋值位置':edit.rollback?'已撤销':'回读一致')+' · '+label,!fit)
 }
 open(){this.render()}
 render(){
   const a=this.lab.app,program=this.program
   if(this.build!==program?.build)this.bindings()
   const demo=a.controller==='demo'&&!a.replay,keil=!!this.fields.length&&!a.replay
   $('#t-pilot').hidden=!demo;$('#t-keil').hidden=!keil
   $('#t-empty').hidden=demo||keil
   set('#t-empty',a.replay?'回放期间无法修改参数。':program?'在「Keil 工程 → 通道与标定」中添加可调变量，编译并启动。示例为 main.c:cruise_duty,0,6000,50。':'选择「感知闭环」或载入带可调变量的 Keil 工程。此处不操作物理设备。')
   set('#t-title',keil?'Keil 仿真 · '+program.versionHash.slice(0,8):demo?'感知闭环 · 仿真调参':'仿真在线调参')
   set('#t-clock',a.loaded?when(a.frame?.tick??0)+(a.running?' · 运行中':' · 暂停'):'等待试跑')
   $('#t-wave').disabled=!this.lab.sim.rows.length
   $('#t-apply').disabled=!this.writable;$('#t-undo').disabled=!this.writable||!this.before
   const r=this.lab.sim.rows.at(-1)
   if(demo)set('#t-live','当前输出　P '+num(r?.pidP,3)+'°　I '+num(r?.pidI,3)+'°　D '+num(r?.pidD,3)+'°　转向 '+num(r?.steer,2)+'°　目标 '+num(r?.target,2)+' m/s　风机 '+num(r?.fan,1)+'%')
   if(keil)this.field()
 }
}
