import {$,$$,set,num,safe} from './common.js'
import {Trace,decode,simulation,nearest} from './signals.js'
import {analyze,paint} from './vision.js'
import {Connection} from './connection.js'
import {Oscilloscope} from './oscilloscope.js'
import {Diagnostics} from './diagnostics.js'
import {Experiments} from './experiments.js'
import {Tuning} from './tuning.js'
import {Alignment} from './alignment.js'

export class Lab{
 constructor(app){
   this.app=app
   this.sim=new Trace('仿真采样',16000)
   this.follow=true;this.mode='';this.focus=-1;this.settings={}
   this.scope=new Oscilloscope(this)
   this.link=new Connection(this)
   this.views=new Map()
   this.diagnostics=new Diagnostics(this)
   this.experiments=new Experiments(this)
   this.views.set('diagnose',this.diagnostics)
   this.views.set('compare',this.experiments)
   this.tune=new Tuning(this)
   this.views.set('tune',this.tune)
   this.views.set('align',new Alignment(this))
   this.bind()
   this.frames=['原图','二值','轮廓候选','中线与转向'].map((label,i)=>{
     const button=document.createElement('button')
     button.innerHTML='<span>'+label+'<small></small></span><canvas aria-label="'+label+'"></canvas>'
     button.title='点击放大或返回四图'
     $('#v-grid').append(button)
     button.onclick=()=>this.zoom(this.focus===i?-1:i)
     const cv=$('canvas',button)
     cv.onpointerleave=()=>set('#v-probe','移到图像读取灰度')
     cv.onpointermove=e=>{
       const p=this.currentPic
       if(!p)return
       const r=cv.getBoundingClientRect()
       const x=Math.min(p.w-1,Math.max(0,Math.floor((e.clientX-r.left)*p.w/r.width)))
       const y=Math.min(p.h-1,Math.max(0,Math.floor((e.clientY-r.top)*p.h/r.height)))
       set('#v-probe','x '+x+' · y '+y+' · 灰度 '+p.gray[y*p.w+x])
     }
     return {button,cv,note:$('small',button)}
   })
   $('#lab-wide').onclick=()=>{this.wide(!this.settings.wide);this.save()}
   $('#lab-close').onclick=()=>this.open('')
   $('#lab-source').onchange=e=>this.select(e.target.value)
   $('#lab-seek').oninput=e=>this.hold(Number(e.target.value))
   $('#lab-follow').onclick=()=>{this.follow=!this.follow;this.render(true)}
   $('#lab-prev').onclick=()=>this.move(-1)
   $('#lab-next').onclick=safe(()=>this.move(1))
   $('#v-back').onclick=()=>this.zoom(-1)
   $('#v-cut').oninput=$('#v-dark').onchange=()=>{this.analysis=null;this.render(true)}
   $('#v-cut').onchange=$('#v-dark').onclick=()=>{
     this.settings.threshold=Number($('#v-cut').value);this.settings.dark=$('#v-dark').checked;this.save()
   }
   document.addEventListener('visibilitychange',()=>{if(document.hidden)this.leave()})
   window.addEventListener('keydown',e=>{
     if(e.code==='Escape'&&this.mode&&!$('#detail').open)this.focus>=0?this.zoom(-1):this.open('')
   })
   new ResizeObserver(()=>this.render(true)).observe($('#lab-main'))
 }
 bind(){for(const b of $$('[data-lab]'))b.onclick=safe(async()=>{
   const mode=b.dataset.lab
   if(mode&&this.app.panel==='car')await this.app.tab('live')
   this.open(mode&&this.mode===mode&&b.closest('#dock-bar')?'':mode)
 })}
 restore(){
   this.settings=this.app.workspace.data.lab||{}
   this.scope.restore(this.settings);this.link.restore()
   for(const view of this.views.values())view.restore?.(this.settings)
   $('#v-cut').value=this.settings.threshold??148
   $('#v-dark').checked=!!this.settings.dark
 }
 save(){
   this.app.workspace.data.lab=this.settings
   this.app.workspace.save()
 }
 leave(){this.link.disconnect();for(const view of this.views.values())view.leave?.()}
 open(mode){
   if(this.mode==='link'&&mode!=='link')this.link.panel.disarm()
   this.mode=mode
   if(mode&&this.app.workspace.current)this.app.workspace.open(null)
   $('#instrument').hidden=!mode
   for(const el of $$('#lab-main>section'))el.hidden=el.id!=='lab-'+mode
   for(const b of $$('[data-lab]'))b.setAttribute('aria-pressed',String(mode===b.dataset.lab))
   $('#lab-clock').hidden=mode==='link'||!!this.views.get(mode)?.noClock
   $('#lab-source').hidden=!!this.views.get(mode)?.ownSource
   $('#lab-main').scrollTop=0
   this.wide(!!this.settings.wide)
   this.currentPic=null;set('#v-probe','移到图像读取灰度')
   this.zoom(-1)
   this.views.get(mode)?.open?.()
   this.render(true)
 }
 wide(enabled){
   this.settings.wide=enabled
   $('main').classList.toggle('lab-wide',!!this.mode&&enabled)
   set('#lab-wide',enabled?'还原':'展开')
   if(this.app.cfg){this.app.stage.resize();this.app.stage.dirty=true}
 }
 zoom(index){
   this.focus=index
   $('#v-grid').classList.toggle('focus',index>=0)
   this.frames.forEach(({button},i)=>button.hidden=index>=0&&index!==i)
   $('#v-back').hidden=index<0
 }
 setFile(trace){
   this.file=trace
   const el=$('#lab-source').options[1]
   el.disabled=false;el.textContent=trace.label;el.title=trace.label
   this.select('file')
 }
 select(name){
   $('#lab-source').value=name==='file'&&this.file?'file':'sim'
   this.follow=true;this.analysis=null
   this.render(true)
 }
 get trace(){return $('#lab-source').value==='file'&&this.file?this.file:this.sim}
 get list(){return this.mode==='vision'?this.trace.images:this.trace.rows}
 get position(){
   const rows=this.list
   if(this.follow||this.at==null)return rows.length-1
   return nearest(rows,this.at)
 }
 get row(){
   const t=this.trace
   return t.rows[nearest(t.rows,this.list[this.position]?.t??t.rows.at(-1)?.t??0)]
 }
 hold(index){
   const r=this.list[index]
   if(r){this.follow=false;this.at=r.t;this.render(true)}
 }
 seek(t){this.hold(nearest(this.list,t))}
 async move(by){
   const next=this.position+by
   if(next<this.list.length){this.hold(next);return}
   if(this.trace!==this.sim||this.app.running||this.app.busy)return
   const last=this.list.at(-1)
   for(let i=0;i<(this.mode==='vision'?16:1);i++){
     if(this.app.running||this.app.frame?.race.ended||!this.app.active)break
     await this.app.step()
     if(this.list.at(-1)!==last)break
   }
   this.hold(this.list.length-1)
 }
 observe(debug){
   if(!debug?.length)return
   const trace=this.sim
   for(const [tick,values] of debug){
     this.tune.acknowledge(tick,values)
     const row=trace.rows[nearest(trace.rows,tick*5)]
     if(row?.tick!==tick)continue
     for(const [key,v] of Object.entries(values)){
       if(key==='_nt_ack')continue
       const label=['targetX','targetY','targetW','targetH'].includes(key)?key:'dbg_'+key
       row[label]=v;trace.keys.add(label)
     }
   }
 }
 batch(samples){
   if(!samples)return
   for(const f of samples)if(f.tick>(this.sim.rows.at(-1)?.tick??-1))this.sample(f,false,true)
 }
 sample(f,force,intermediate=false){
   const previous=this.sim.rows.at(-1)
   if(previous&&(f.tick<previous.tick||!f.tick||this.replay!==this.app.replay)){
     this.sim=new Trace(this.app.replay?'离线回放':'仿真采样',16000)
     this.lastEye=null
     if(this.trace===this.sim)this.follow=true
   }
   this.replay=this.app.replay
   const monitor=this.app.monitor
   const row=simulation(f,monitor)
   const eye=f.sensors.find(o=>o.id===monitor.eyeID)
   const last=this.sim.rows.at(-1)
   if(!last||last.tick!==row.tick){
     if(last&&row.tick>last.tick+1&&!this.app.replay)this.sim.dropped+=row.tick-last.tick-1
     this.scope.derive(row,last);this.sim.add(row)
   }
   if(eye?.valid&&eye.seq&&(eye.image||eye.tiny)){
     const key=[eye.seq,eye.width,eye.height].join('/')
     if(key!==this.lastEye){
       const bytes=decode(eye.image||eye.tiny)
       const [w,h]=bytes.length===4800?[80,60]:[eye.width,eye.height]
       if(bytes.length===w*h){
         this.sim.picture({w,h,gray:bytes,seq:eye.seq,t:row.t,acquired:eye.time*1000,tiny:!eye.image})
         this.lastEye=key
       }
     }
   }
   for(const view of this.views.values())view.sample?.(f,row,last)
   if(!intermediate)this.render(force)
 }
 message(text,alert=true){
   set('#lab-status',text);$('#lab-status').classList.toggle('alert',alert)
   this.until=performance.now()+3500
 }
 analyze(pic){
   if(!pic)return null
   if(!this.analysis||this.analysis.pic!==pic){
     this.analysis={pic,...analyze(pic,Number($('#v-cut').value),$('#v-dark').checked)}
   }
   return this.analysis
 }
 render(force=false){
   if(!this.mode||!this.app.active||!this.app.cfg)return
   const now=performance.now()
   if(!force&&now-this.lastPaint<85)return
   this.lastPaint=now
   const trace=this.trace,list=this.list,pos=this.position,frame=list[pos],row=this.row
   const pic=this.mode==='vision'?frame:row?trace.at(row.t):null
   if(this.mode==='scope')this.scope.render(trace,row,this.analyze(pic)?.deviation)
   if(this.mode==='vision')this.visual(pic,row,force)
   this.views.get(this.mode)?.render?.(trace,row,pic)
   const max=Math.max(0,list.length-1),slider=$('#lab-seek')
   slider.max=max;slider.value=Math.max(pos,0);slider.disabled=!max
   $('#lab-prev').disabled=pos<=0
   $('#lab-next').disabled=pos>=list.length-1&&(trace!==this.sim||this.app.running||this.app.busy)
   set('#lab-follow',this.follow?'冻结':'跟随')
   set('#lab-time',frame?num(frame.t/1000,3)+' s · '+(pos+1)+' / '+list.length:'等待采样')
   if(this.until>now)return
   const active=this.views.get(this.mode)?.ownSource?this.sim:trace
   const info=[this.mode==='align'?active.label+' ↔ '+(this.file?.label||'未载入日志'):active.label]
   if(this.link.connected)info.push(this.link.panel.activity())
   if(active===this.sim)info.push((this.app.replay?'回放':'物理步 5 ms')+' · '+(this.app.running?'运行中':'已暂停'))
   if(active.inferred)info.push('推算周期 '+active.inferred+' ms')
   if(active.dropped)info.push('序号缺 '+active.dropped+' 帧')
   if(active.discarded)info.push('图像缓存已滚动')
   if(!this.follow&&!$('#lab-clock').hidden)info.push('冻结查看，后台采集继续')
   if(this.mode==='link')info.push('软件验收 · 物理串口与实车待验')
   $('#lab-status').classList.toggle('alert',!!active.dropped)
   set('#lab-status',info.join(' · '))
 }
 visual(pic,row,force){
   set('#v-value',$('#v-cut').value)
   $('#v-grid').hidden=!pic;$('#v-empty').hidden=!!pic
   if(!pic){
     set('#v-empty',this.trace===this.sim?'开始试跑或点右下方下一采样，等待首幅图像。':'此数据源没有图像。GC1 只含数值，请同时导入 GV1。')
     set('#v-explain','');return
   }
   const info=this.analyze(pic)
   if(!force&&this.displayed===info&&this.displayedX===row?.targetX&&this.displayedY===row?.targetY)return
   this.displayedX=row?.targetX;this.displayedY=row?.targetY
   this.displayed=info;this.currentPic=pic
   const linked=row&&Math.abs(row.t-pic.t)<=100?row:null
   const target=linked&&Number.isFinite(linked.targetX)&&Number.isFinite(linked.targetY)?
     {x:linked.targetX*pic.w/(linked.targetW||pic.w),y:linked.targetY*pic.h/(linked.targetH||pic.h)}:null
   const text=[pic.w+' × '+pic.h+(pic.tiny?' 缩略图':''),num(100*info.ratio,1)+'%',info.parts.length+' 处','偏差 '+num(info.deviation,3)]
   this.frames.forEach(({cv,note},i)=>{set(note,text[i]);paint(cv,pic,info,i,linked?.steer,target)})
   set('#v-explain','绿色为插件估算的中线与目标，左偏为正。'+(Number.isFinite(linked?.steer)?'橙箭头为目标转向 '+num(linked.steer,1)+'°。':'未采集转向。')+
     (target?'粉色为程序上报目标。':'未上报程序目标。')+'轮廓按亮度和形状筛选，仅供排查。点击图像放大。')
 }
}
