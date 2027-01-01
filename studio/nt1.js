import {$,set,saveJson} from './common.js'
const val=(p,n=p.value)=>String(n/p.scale)
const locked='只读 · 等待 NT1 设备主动声明可调参数'
export class BenchParameters{
 constructor(link){
   this.link=link
   $('#nt1-box').innerHTML=
    '<p>仅供隔离台架。请架空车轮并在硬件上断开动力。需配套 NT1 固件和板端本地使能。普通 GC1、GV1 和逐飞示波器不提供写入，断开后不会重连。可先连接模拟设备试用。</p>'+
    '<div class="lab-row"><strong id="nt-id"></strong><span id="nt-status" role="status"></span></div>'+
    '<div id="nt-form" hidden><div class="lab-row"><select aria-label="车端声明的调试参数" id="nt-key"></select><span id="nt-old"></span>'+
    '<label>新值<input type="number" required id="nt-value"></label><button id="nt-undo">填回上次值</button></div>'+
    '<div class="lab-row"><label>输入设备标识<input type="text" id="nt-name" autocomplete="off" maxlength="16"></label>'+
    '<label><input type="checkbox" id="nt-safe">确认动力已断开，或正在使用模拟设备</label>'+
    '<button id="nt-arm">预览变更</button></div></div>'+
    '<div class="d-statement lab-row" id="nt-review" hidden><strong id="nt-preview"></strong>'+
    '<button id="nt-write">确认写入一次</button><button id="nt-cancel">取消</button></div>'+
    '<div class="lab-row"><span class="lab-note" id="nt-hint"></span><button id="nt-save" disabled>导出记录</button></div>'
   $('#nt-key').onchange=()=>{this.confirmClear();this.field(true)}
   $('#nt-arm').onclick=()=>this.action(()=>this.arm())
   $('#nt-write').onclick=()=>this.action(()=>this.commit())
   $('#nt-cancel').onclick=()=>this.disarm()
   $('#nt-undo').onclick=()=>{if(this.data?.undo)$('#nt-value').value=val(this.selected,this.data.undo.value)}
   $('#nt-save').onclick=()=>saveJson('NT1-台架记录.json',this.lastAudit||this.audit())
   $('#link-nt1').ontoggle=()=>{if(!$('#link-nt1').open)this.disarm()}
   this.reset()
 }
 activity(){return this.data?.blocked?'已锁定写入，请核对板端':this.sending||this.data?.pending?'串口等待回读':this.intent?'调参待确认，尚未发送':'串口只读接收中'}
 audit(data=this.data){
   return {simulator:!!this.demo,board:data?.params[0]?.board,events:data?.trail||[],
     sent:data?.sent??0,uncertain:!!(data?.pending||data?.blocked||this.sending)}
 }
 confirmClear(){
   this.intent=null
   $('#nt-review').hidden=true
   $('#nt-name').value='';$('#nt-safe').checked=false
   set('#nt-preview','')
 }
 reset(){
   this.confirmClear()
   this.gen=(this.gen||0)+1;this.data=null;this.busy=false;this.signature=''
   this.lastAudit=null;this.sending=false
   $('#nt-form').hidden=true;$('#nt-key').replaceChildren()
   $('#nt-save').disabled=true
   $('#nt-status').classList.remove('alert')
   set('#nt-status',locked);set('#nt-id','');set('#nt-hint','')
 }
 finish(data){
   const audit=this.audit(data?.identity===this.data?.identity?data:this.data)
   this.reset()
   if(!audit.events.length&&!audit.uncertain)return
   this.lastAudit=audit
   $('#nt-save').disabled=false
   set('#nt-id',(audit.simulator?'模拟设备 ':'板端 ')+(audit.board||''))
   set('#nt-status',audit.uncertain?'已断开，结果待核对。请先在板端确认当前值。':'已断开 · 已发送 '+audit.sent+' 次')
   $('#nt-status').classList.toggle('alert',audit.uncertain)
   set('#nt-hint','本次台架记录可导出，下一次连接时清除。')
 }
 get selected(){return this.data?.params.find(p=>p.key===$('#nt-key').value)}
 field(reset){
   const p=this.selected
   if(!p)return
   const input=$('#nt-value')
   if(reset){
     input.min=val(p,p.lo);input.max=val(p,p.hi);input.step=val(p,p.step);input.value=val(p)
   }
   set('#nt-id',(this.demo?'模拟设备 ':'板端 ')+p.board)
   set('#nt-old','当前 '+val(p)+' · 范围 '+val(p,p.lo)+' ～ '+val(p,p.hi)+' · 步长 '+val(p,p.step)+(p.fresh?'':' · 已过期'))
   const undo=this.data.undo
   $('#nt-undo').disabled=!undo||undo.key!==p.key||undo.item.nonce!==p.nonce||undo.item.value!==p.value||this.busy
   $('#nt-arm').disabled=this.busy||this.data.blocked||this.data.pending||!!this.intent||!p.fresh
   $('#nt-write').disabled=this.busy||!this.intent||!p.fresh||this.data.blocked||this.data.pending
   $('#nt-cancel').disabled=this.busy
   $('#nt-form').hidden=!!this.intent||this.data.pending||this.data.blocked
   $('#nt-review').hidden=!this.intent
 }
 update(data,demo){
   if(!data)return
   if(this.data&&data.identity!==this.data.identity)this.reset()
   this.demo=demo;this.data=data
   const sig=data.params.map(p=>[p.board,p.key,p.nonce,p.value,p.lo,p.hi,p.step,p.scale].join('/')).join(',')
   const reset=sig!==this.signature
   if(reset){
     const el=$('#nt-key'),prev=el.value
     el.replaceChildren(...data.params.map(p=>new Option(p.key,p.key)))
     if(data.params.some(p=>p.key===prev))el.value=prev
     this.signature=sig
   }
   const p=this.selected
   if(this.intent&&!this.busy&&(!p?.fresh||p.nonce!==this.intent.item.nonce||p.value!==this.intent.item.value||data.blocked||performance.now()>=this.until))this.disarm()
   this.field(reset)
   set('#nt-status',data.status+' · 已发送 '+data.sent+' 次'+(data.bad?' · 无效协议帧 '+data.bad:''))
   $('#nt-status').classList.toggle('alert',data.blocked)
   if(!data.pending&&!data.armed&&data.sent)set('#nt-hint',data.blocked?'请在板端检查。':'历史值仅填入表单，撤销也需要重新确认。')
   $('#nt-save').disabled=!data.trail.length
   if(this.link.connected)set('#live-state',this.link.source.trace.label+' · '+this.activity())
 }
 async action(task){
   if(this.busy)return
   this.busy=true;this.field(false)
   const gen=this.gen
   set('#nt-hint','')
   try{await task()}
   catch(e){if(this.gen===gen){this.confirmClear();set('#nt-hint',e.message)}}
   finally{if(this.gen===gen){this.busy=false;this.field(false)}}
 }
 async arm(){
   const p=this.selected,el=$('#nt-value')
   if(!p||!el.reportValidity())return
   if(!$('#nt-safe').checked||$('#nt-name').value!==p.board)throw Error('请手动核对设备标识，并确认台架已断开动力。')
   const raw=el.valueAsNumber*p.scale
   if(Math.abs(raw-Math.round(raw))>1e-6)throw Error('数值不能按设备精度表示')
   const identity=this.data.identity,revision=this.revision
   const reply=await this.link.send('prepare-param',{identity,isolated:true,board:p.board,parameterName:p.key,nonce:p.nonce,previous:p.value,value:Math.round(raw)})
   if(this.data?.identity!==identity||this.revision!==revision||!$('#link-nt1').open||this.link.lab.mode!=='link'){
     await this.link.send('cancel-param',{identity});return
   }
   this.intent=reply
   this.until=performance.now()+reply.validSeconds*1000
   set('#nt-preview',(this.demo?'模拟设备 ':'台架 ')+p.board+' · '+p.key+'　'+val(p)+' → '+val(p,reply.value)+'　'+reply.validSeconds+' 秒内确认')
 }
 async commit(){
   const p=this.selected
   if(!this.intent||!p?.fresh||this.link.lab.mode!=='link'||!$('#link-nt1').open||performance.now()>=this.until)throw Error('本次确认无效')
   const token=this.intent.token,identity=this.data.identity
   this.confirmClear()
   this.sending=true
   try{await this.link.send('commit-param',{identity,token,confirm:true})}
   finally{if(this.data?.identity===identity)this.sending=false}
   if(this.data?.identity===identity)set('#nt-hint','只发送一次。请等待板端应答及回读结果。')
 }
 disarm(){
   this.revision=(this.revision||0)+1
   const intent=this.intent,identity=this.data?.identity
   this.confirmClear()
   if(intent&&identity)this.link.send('cancel-param',{identity}).catch(()=>{})
   this.field(false)
 }
}
