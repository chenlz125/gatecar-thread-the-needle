import {$,$$,set,esc,notify,safe,download} from './common.js'
import {openKeil} from './keil.js'
import {palSize} from './geometry.js'

const clamp=(v,min,max)=>Math.min(Math.max(v,min),Math.max(min,max))
const groups=['camera','range','mag','motion','channels']
const profileKey=row=>[row.name,row.cpu,row.compiler,row.index].join('|')

function resize(handle,dimension,update,reset){
 let start
 handle.addEventListener('pointerdown',e=>{
   if(e.button!==0)return
   e.preventDefault()
   handle.setPointerCapture(e.pointerId)
   start=dimension==='width'?e.clientX:e.clientY
 })
 handle.onpointermove=e=>{
   if(!handle.hasPointerCapture(e.pointerId))return
   const now=dimension==='width'?e.clientX:e.clientY
   update(start-now,false);start=now
 }
 handle.onlostpointercapture=()=>update(0,true)
 handle.ondblclick=reset
 handle.onkeydown=e=>{
   if(e.key==='Home')reset()
   else if(e.key.startsWith('Arrow')){
     e.preventDefault()
     update(['ArrowLeft','ArrowUp'].includes(e.key)?16:-16,true)
   }
 }
}

export function renderIssues(el,issues=[]){
 el.replaceChildren()
 for(const q of issues){
   const details=document.createElement('details')
   details.className='source-issue'
   details.innerHTML='<summary>'+esc(q.file)+' ('+q.line+', '+q.column+') · '+esc(q.message)+'</summary>'+
    '<small>临时编译副本 · '+esc(q.file)+' · 第 '+q.line+' 行</small><pre>'+q.text.split('\n').map((line,i)=>
       '<span'+(q.start+i===q.line?' class="issue-line"':'')+'>'+String(q.start+i).padStart(4)+'  '+esc(line)+'</span>').join('\n')+'</pre>'
   el.append(details)
 }
}
export class Workspace{
 constructor(app){
   this.app=app
   this.data={pins:[],projects:[]}
   this.tabs=new Map()
   this.register('build');this.register('terminal')
   $('#dock-collapse').onclick=()=>this.open(null)
   $('#work-project').onclick=safe(()=>app.control('keil'))
   $('#work-rebuild').onclick=safe(()=>this.rerun())
   window.addEventListener('keydown',safe(async e=>{
     if(e.code!=='F5'||e.ctrlKey||e.altKey||e.metaKey||!app.active||!app.keilState?.project)return
     e.preventDefault()
     if(!e.repeat&&!$('#detail').open&&!app.busy&&!app.replay)await this.rerun()
   }))
   const size=(which,element,min,max)=>(amount,save)=>{
     this.data[which]=Math.round(clamp(element.getBoundingClientRect()[which]+amount,min,max()))
     this.measure()
     if(save)this.save()
   }
   const reset=key=>()=>{delete this.data[key];this.measure();this.save()}
   resize($('#side-grip'),'width',size('width',$('aside'),282,()=>Math.min(740,innerWidth*.52)),reset('width'))
   resize($('#dock-grip'),'height',size('height',$('#dock-content'),86,()=>$('.primary').clientHeight*.46),reset('height'))
   window.addEventListener('resize',()=>this.measure())
   this.serial=''
   $('#serial-search').oninput=()=>this.drawText()
   $('#serial-pause').onclick=()=>{this.frozen=!this.frozen;set('#serial-pause',this.frozen?'继续显示':'冻结显示');this.readText()}
   $('#serial-save').onclick=()=>download('Keil-output.txt',this.serial,'text/plain')
   for(const key of groups){
     const head=$('#panel-'+key).previousElementSibling,btn=document.createElement('button')
     btn.type='button';btn.className='pin-section'
     const name=$('h2',head).textContent
     btn.title='置顶或取消置顶 · '+name;btn.setAttribute('aria-label',btn.title)
     btn.innerHTML='<svg width="14" height="14" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-width="1.6" aria-hidden="true"><path d="M6 3h8l-1 6 3 3H4l3-3zM10 12v6"/></svg>'
     btn.onclick=()=>{const pins=this.data.pins
       this.data.pins=pins.includes(key)?pins.filter(v=>v!==key):[key,...pins]
       this.arrange();$('#inspector').scrollTop=0;this.save()
     }
     head.append(btn)
   }
 }
 async restore(){
   try{
     const {value}=await this.app.api.send('preferences',{section:'workspace'})
     if(value?.v===1&&Array.isArray(value.projects)&&Array.isArray(value.pins)){
       this.data=value
       this.data.pins=[...new Set(value.pins.filter(x=>groups.includes(x)))]
     }
   }catch{notify('未读取到调试布局，使用默认设置。')}
   $('#work-dock').hidden=!this.app.canRun
   this.arrange();this.measure()
 }
 arrange(){
   for(const k of [...this.data.pins,...groups.filter(k=>!this.data.pins.includes(k))]){
     const section=$('#panel-'+k).parentElement
     $('.pin-section',section).setAttribute('aria-pressed',String(this.data.pins.includes(k)))
     $('#live').append(section)
   }
 }
 save(){
   this.data.v=1
   const value=structuredClone(this.data)
   this.saving=(this.saving||Promise.resolve()).then(()=>this.app.api.send('preferences',{section:'workspace',value}))
    .catch(()=>notify('调试布局未能保存，当前会话仍可用。',true))
   return this.saving
 }
 measure(){
   const main=$('main'),box=$('#dock-content')
   if(innerWidth>910&&Number.isFinite(this.data.width))
     main.style.gridTemplateColumns='minmax(0,1fr) '+clamp(this.data.width,282,Math.min(740,innerWidth*.52))+'px'
   else main.style.removeProperty('grid-template-columns')
   box.style.height=clamp(this.data.height||166,86,$('.primary').clientHeight*.46)+'px'
   $('#side-grip').setAttribute('aria-valuenow',$('aside').offsetWidth)
   $('#dock-grip').setAttribute('aria-valuenow',box.offsetHeight)
   this.app.stage.resize()
 }
 register(name,onOpen=()=>{}){
   const button=$('[data-dock="'+name+'"]'),panel=$('#dock-'+name)
   this.tabs.set(name,{button,panel,onOpen})
   button.onclick=()=>this.open(this.current===name?null:name)
   button.setAttribute('aria-expanded','false')
 }
 open(name){
   clearInterval(this.poll)
   this.current=name
   $('#dock-content').hidden=$('#dock-collapse').hidden=$('#dock-grip').hidden=!name
   for(const [key,item] of this.tabs){
      item.panel.hidden=key!==name
      item.button.setAttribute('aria-expanded',String(key===name))
   }
   if(name==='terminal'){this.readText();this.poll=setInterval(()=>this.readText(),350)}
   if(name)this.tabs.get(name).onOpen()
   this.measure()
 }
 remember(state,row,settings){
   const id=state.project.profile
   if(!id)return
   const name=profileKey(row)
   const rec={id,name,profile:{schema:'needle.keil.v1',cpu:row.cpu,compiler:row.compiler,settings}}
   this.data.projects=[rec,...this.data.projects.filter(x=>x.id!==id||x.name!==name)].slice(0,18)
   return this.save()
 }
 recall(state,wiring){
   const list=this.data.projects.filter(x=>x.id===state.project.profile)
   let found=false
   for(const match of list){
      const row=state.project.targets.find(t=>!t.error&&profileKey(t)===match.name)
      if(!row)continue
      try{
        state.profiles.set(row.index,wiring(match.profile,row))
        if(!found)state.index=row.index
        found=true
      }catch{}
   }
   return found
 }
 async compile(state,row,settings,check){
   const label=state.project.label+' · '+row.name
   const show=(s,issues=[])=>{set('#build-info',s);renderIssues($('#build-issues'),issues)}
   show(label+'　编译中…')
   try{
     const {controller}=await this.app.api.choose('keil-build',{token:state.project.token,index:row.index,settings,check})
     const k=controller.keil,c=k.cache
     show(label+'　'+(check?'检查通过，当前程序不变':'已载入')+' · '+c.ms+' ms · 编译 '+c.built+' 个，复用 '+c.reused+' 个\n'+
       [k.cpu+' / '+k.compiler+'　PAL '+k.bindings.pal.join(' × '),...k.warnings,...k.diagnostics].join('\n'))
     if(!check){
       this.app.useProgram(controller);state.program=controller
       state.loadedTarget={token:state.project.token,row,settings:structuredClone(settings)}
       this.serial='';this.drawText()
       this.refresh()
       await this.remember(state,row,settings)
     }
     return controller
   }catch(e){
     show(label+'　编译失败，原程序保持不变\n'+e.message,e.issues)
     throw e
   }
 }
 async rerun(){
   const app=this.app,state=app.keilState,old=state?.loadedTarget
   if(app.busy||app.replay||!app.active)return
   if(!old||old.token!==state.project.token||!state.program||app.controller!=='local-native'){
     notify('请先选择可信工程并编译载入，F5 只重跑已载入的目标。');return
   }
   await app.pause()
   notify('正在重新编译 '+old.row.name+'…')
   try{await app.exclusive(()=>this.compile(state,old.row,old.settings,false))}
   catch(e){this.open('build');throw e}
   if(app.active&&!app.replay)await app.toggle()
 }
 refresh(){
   const app=this.app,k=app.controller==='local-native'?app.keilState?.program?.keil:null
   const info=app.replay?app.replay.config.recording?.keil:k
   $('#work-rebuild').hidden=!k||!!app.replay||!app.keilState?.loadedTarget
   $('#work-rebuild').disabled=$('#work-project').disabled=app.busy||!!app.replay
   const line=info?info.cpu+' · '+info.compiler+' · '+info.hash?.slice(0,8):''
   set('#work-summary',line)
   $('#work-summary').title=line
   const width=app.cfg.camera.palWidth||320,b=info?.bindings?.pal
   const out=$('#pal-delivery')
   out.hidden=!b
   if(b){
      out.classList.toggle('converted',width!==b[0])
      out.textContent='采集 '+palSize(width)+' → 程序 pal_image '+b.join(' × ')+(width!==b[0]?' · 重采样':' · 原尺寸')
   }
 }
 drawText(){
   const query=$('#serial-search').value.toLowerCase(),log=$('#serial-tail')
   const text=query?this.serial.split('\n').filter(r=>r.toLowerCase().includes(query)).join('\n'):this.serial
   set(log,text||(query?'无匹配行':'等待程序输出。此处显示 Keil 仿真串口，未连接实车。'))
   $('#serial-save').disabled=!this.serial
   if(!this.frozen)log.scrollTop=log.scrollHeight
 }
 async readText(){
   if(this.frozen||this.reading||!this.app.active)return
   const program=this.app.keilState?.program
   set('#serial-source',program?'仿真 · 最近 8 KiB':'未载入工程')
   if(!program){this.serial='';this.drawText();return}
   this.reading=true
   try{
     const {text}=await this.app.api.send('choose',{op:'keil-output'})
     if(program===this.app.keilState?.program&&(text!==this.serial||!text)){this.serial=text;this.drawText()}
   }catch(e){set('#serial-source',e.message)}
   finally{this.reading=false}
 }
}
