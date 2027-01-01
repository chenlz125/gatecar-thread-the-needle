import {setCourseRules,eligible,preserveDraw,freshSeed,fieldPractice,exerciseNames} from './rules.js'
import {setupHeat,saveHeat} from './heats.js'
import {$,$$,esc,icons,icon,str,set,num,time,download,saveJson,dialog,notify,local,Local,safe,error,closeDialog} from './common.js'
import {rad,clamp,powerRange,upgradePowerProfile,validateConfig,setCompetition,fixCourse,pushTrack,toppleTrack,palWidths,palSize} from './geometry.js'
import {Vehicle,packModel} from './vehicle.js'
import {Stage} from './view.js'
import {Telemetry} from './telemetry.js'
import {madeBinding,portable,receiveVehicle,garage,selectPart,steer,summary} from './garage.js'
import {port,settings,deviceList} from './sensors.js'
import {identify} from './bench.js'
import {modelCSV,calibrate,showFit} from './calibration.js'
import {Replay,attachVehicle} from './playback.js'
import {recordings,numbers,help} from './record.js'
import {openKeil} from './keil.js'
import {Workspace} from './workspace.js'
import {Lab} from './lab.js'
const clone=structuredClone
const path='../models/NeedleMini/'
const modes=['CCD_LINE','ANALOG_VIDEO']
const actionNames={ready:'准备试跑',lost_client:'失联暂停',slow_machine:'性能不足，已暂停',debug_contact:'接触暂停',timeout:'到达时限',complete:'任务完成'}
const sid=key=>key==='manual'?'manual':key==='demo'?'demo':'external'
const pressed=(query,key,value)=>$$(query).forEach(el=>el.setAttribute('aria-pressed',String(el.dataset[key]===value)))
const defaultDrive=(manual=false,exercise=false)=>({speed:manual&&!exercise?1.5:0,steer:0,fan:exercise?0:.2})
function preview(cfg){
 const o=cfg.map.objects,s=o.find(a=>a.type==='start')
 return {tick:0,t:0,car:{x:s.x,y:s.y,yaw:(s.angle||0)*rad,w:0,roll:0,pitch:0,z:0,servo:0,speed:0,fan:0,suction:0,gap:cfg.car.clearance,mesh:0,contact:0,wheels:Array.from({length:4},()=>({theta:0,angle:0,load:0,slip:0,grip:0}))},
 posts:o.filter(a=>a.type==='cylinder').map(d=>({...d,phase:0,move:0,peak:0})),race:{completed:0,total:o.filter(a=>a.type==='gate').length,active:cfg.policy.training?o.find(a=>a.type==='gate').id:'',penalty:0},drive:defaultDrive(),events:[],sensors:[]}
}
class Studio {
 constructor(auth){
  this.api=new Local(auth)
  this.stage=new Stage($('#arena'),$('#inset'))
  this.monitor=new Telemetry(this)
  this.workspace=new Workspace(this)
  this.lab=new Lab(this)
  this.panelScroll=new Map()
  this.active=true;this.panel='live';this.running=false;this.busy=false;this.loaded=false;this.failed=false;this.known=null
  this.generation=0;this.frames=0;this.updates=0;this.pending=null;this.seq=0;this.recording=true;this.wantRecord=true
  this.controller='demo';this.course='lane';this.drive=defaultDrive()
  this.events=[];this.presets={};this.specs={};this.buffers={};this.profiles={};this.keys=new Set()
  this.lastPaint=0;this.scheduled=0;this.clock=0;this.lastRate=performance.now()
  this.setup()
  this.paint=this.paint.bind(this);requestAnimationFrame(this.paint)
 }
 setup(){
   icons()
   $('#dismiss').onclick=closeDialog
   $('#help').onclick=()=>this.canRun?help(this):this.showSetup()
   $('#go').onclick=safe(()=>this.toggle())
   $('#step').onclick=safe(()=>this.step())
   $('#reset').onclick=safe(()=>this.reset())
   $('#connect').onclick=safe(async()=>{if(this.replay)return;if(!this.canRun)return this.showSetup();await this.pause();if(this.loaded)await this.release(false);await this.exclusive(()=>this.prepare())})
   $('#exercise-preset').onclick=()=>{
     this.keys.clear()
     this.setDrive({speed:.45,steer:0,fan:0},false)
     notify('已设定 0.45 m/s、直行、风机关闭。点击开始试跑后发车。')
   }
   $('#race-setup').onclick=safe(async()=>{await this.pause();setupHeat(this)})
   $('#course').onchange=safe(e=>this.track(e.target.value))
   $('#controller').onchange=safe(e=>this.control(e.target.value))
   this.stage.onMode=mode=>pressed('[data-view]','view',mode)
   this.stage.onPick=key=>this.selectPart(key)
   for(const b of $$('[data-view]'))b.onclick=()=>this.stage.viewpoint(b.dataset.view)
   for(const b of $$('[data-camera]'))b.onclick=safe(()=>this.camera(b.dataset.camera))
   const slider=$('#pal-res')
   slider.oninput=safe(()=>this.switchPal())
   $$('.pal-stops button').forEach((btn,i)=>btn.onclick=()=>{slider.value=i;slider.oninput()})
   for(const b of $$('[data-tab]'))b.onclick=safe(()=>this.tab(b.dataset.tab))
   $('#steer-scan').oninput=$('#explosion').oninput=()=>steer(this)
   $('#home-view').onclick=()=>{$('#steer-scan').value=0;$('#explosion').value=0;this.stage.resetView();steer(this)}
   $('#device-setup').onclick=safe(async()=>{await this.pause();deviceList(this)})
   $('#timeline').oninput=safe(async e=>{this.stopReview();await this.seek(+e.target.value)})
   $('#exitReplay').onclick=safe(()=>this.exitReview())
   const input=(id,fn)=>$(id).onchange=safe(async e=>{
     const files=Array.from(e.target.files);e.target.value=''
     if(!files.length)return
     await this.pause()
     await fn(files[0],files)
   })
   input('#import-replay',f=>this.review(f))
   input('#import-car',(_,files)=>this.exclusive(()=>receiveVehicle(this,files)))
   input('#import-setup',f=>this.readSetup(f))
   input('#import-bench',async f=>{
     if(f.size>8000000)throw Error('台架表过大，请按场次拆分')
     showFit(this,identify(await f.text(),this.cfg),f.name)
   })
   input('#import-calibration',async f=>{
     if(f.size>40000000)throw Error('文件过大，请按场次拆分')
     showFit(this,calibrate(await f.text(),this.cfg),f.name)
   })
   this.keyboard()
   window.addEventListener('pagehide',()=>{this.active=false;this.lab.leave();this.pause().catch(()=>{})})
   document.addEventListener('visibilitychange',()=>{if(document.hidden)this.pause().catch(error)})
 }
 async start(){
  for(const name of modes){
    const [cfg,spec]=await Promise.all([local(path+name+'.json'),local(path+name+'.bindings.json')])
    this.presets[name]=validateConfig(cfg);this.specs[name]=spec
  }
  this.aliases=Object.fromEntries(Object.entries(await local(path+'component-map.json')).map(([a,b])=>[b,a]))
  let preference=null
  const settings=await this.api.send('preferences')
  this.canRun=!!settings.canRun
  await this.workspace.restore()
  this.lab.restore()
  preference=settings.value
  if(!this.canRun){
   $('#controller').closest('label').hidden=true
   $('#tools .split').hidden=true
   $('#course').setAttribute('aria-label','预览场地')
   $('#setup-how').onclick=()=>this.showSetup()
   $('#source-check').onclick=()=>this.checkSource()
  }
  const chosen=modes.includes(preference?.camera)?preference.camera:modes[0]
  if(preference?.v===3)for(const key of modes){
    const profile=preference.profiles?.[key]
    if(!profile||profile.cfg?.camera?.kind!==key||profile.cfg.car?.source!==this.presets[key].car.source)continue
    try{validateConfig(profile.cfg);upgradePowerProfile(profile,this.presets[key]);this.profiles[key]=profile}catch{notify('旧设置未通过预检，使用默认车',true)}
  }
  const src=await this.stock(chosen)
  src.cfg.map=clone(this.presets[chosen].map);setCourseRules(src.cfg,false,true)
  await this.install(src,false)
  $('#empty').hidden=true
  if(!this.stage.renderer)notify('未取得 WebGL，当前使用场地平面图。',true)
  await this.exclusive(()=>this.prepare())
 }
 async stock(kind,original=false){
  const profile=original?null:this.profiles[kind]
  const cfg=clone(profile?.cfg||this.presets[kind])
  if(!this.buffers[kind])this.buffers[kind]=await local(path+kind+'.glb',true)
  const binding=madeBinding(this.specs[kind])
  if(profile?.mounts)binding.mounts=profile.mounts
  const model=await Vehicle.create(this.buffers[kind],binding)
  if(model.extra.configuration!==kind||model.extra.source!==cfg.car.source||!model.bound)throw Error('车模与配置来源不一致，无法载入')
  return {cfg,model,custom:false,known:kind}
 }
 async remember(){
   if(this.custom||this.replay)return
   const id=this.cfg.camera.kind
   const cfg=clone(this.cfg)
   for(const d of cfg.devices)d.fault='ok'
   cfg.mode='demo';cfg.map=clone(this.presets[id].map);setCourseRules(cfg,false,true)
   this.profiles[id]={cfg,powerVersion:1,mounts:clone(this.model.binding.mounts)}
   try{await this.api.send('preferences',{value:{v:3,camera:id,profiles:this.profiles}})}
   catch(e){notify('当前参数有效，但未能保存上次选择。'+e.message,true)}
 }
 async exclusive(action){
   if(this.busy)throw Error('上一项操作尚未完成')
   this.busy=true;this.buttons()
   try{return await action()}
   finally{this.busy=false;this.buttons()}
 }
 async install({cfg,model,custom,known},project=false,keepController=false){
   validateConfig(cfg)
   if(model.bound&&model.binding.confirmed)model.inspect(cfg.car)
   await this.pause()
   this.generation++;this.loaded=false;this.failed=false;this.reply=null
   if(!keepController){
    if(project){this.course='project';this.controller='manual'}
    else if(custom)this.controller='manual'
   }
   if(model.bound&&model.binding.confirmed)cfg.car.pads=model.pads()
   this.cfg=cfg;this.model=model;this.custom=custom;this.known=known;this.undo=null
   this.cfg.mode=sid(this.controller)
   this.stage.explode=this.stage.steering=0;this.stage.selected=null
   $('#steer-scan').value=$('#explosion').value=0
   this.events=[];this.refresh()
   this.present(preview(cfg),true)
   this.stage.workshop(this.panel==='car')
   this.status('等待载入')
   this.buttons()
   if(!custom&&!this.replay)await this.remember()
 }
 refresh(){
   const cfg=this.cfg
   this.faults=new Map()
   this.model.fitRig(cfg.car)
   this.stage.load(cfg.map,this.model,cfg,this.replay?.legacyGates===true)
   this.monitor.clear(cfg)
   $('#pal-output').hidden=cfg.camera.kind!=='ANALOG_VIDEO'
   $('#pal-res').value=palWidths.indexOf(cfg.camera.palWidth??320)
   this.palControls()
   if(this.course==='project'&&!$('#course option[value="project"]'))$('#course').add(new Option('导入的场地','project'))
   if(this.course!=='project')$('#course option[value="project"]')?.remove()
   $('#course').value=this.course;$('#controller').value=this.controller
   $('#turn').min=-cfg.car.limit;$('#turn').max=cfg.car.limit
   $('#gas').max=powerRange.vmax[1]
   this.setDrive(defaultDrive(this.controller==='manual',Object.hasOwn(exerciseNames,this.course)),false)
   pressed('[data-camera]','camera',cfg.camera.kind)
   this.frame=null
   garage(this);this.settings();recordings(this)
 }
 settings(){settings(this)}
 selectPart(name){selectPart(this,name)}
 port(id){port(this,id)}
 async tab(panel){
   if(!this.cfg)return
   if(panel==='car'||panel==='tune')await this.pause()
   if(panel==='car')this.lab.open('')
   this.panelScroll.set(this.panel,$('#inspector').scrollTop)
   this.panel=panel
   for(const page of $$('.page'))page.hidden=page.id!==panel
   pressed('[data-tab]','tab',panel)
   const car=panel==='car'
   for(const el of ['#results','#views','.lower'])$(el).hidden=car
   $('#garage-mode').hidden=$('#garage-bar').hidden=!car
   if(car!==this.stage.garage)this.stage.workshop(car)
   if(car)garage(this)
   if(panel==='record')recordings(this)
   if(panel==='live'&&this.frame)this.monitor.update(this.frame,true)
   $('#inspector').scrollTop=this.panelScroll.get(panel)||0
   this.buttons()
 }
 checkSource(){
   dialog('离线检查控制器',
    '<p>选择自己信任的单个 .py、.c 或 .cpp 文件（不超过 1 MiB）。请使用 Windows x64。检查使用随插件提供的 Python 3.14 和 LLVM-MinGW，无需另装编译器。</p>'+
    '<p>Python 检查语法，C11 和 C++17 编译并链接。检查不会启动或替换当前控制器。检查完毕后，临时编译结果将自动清理。</p>'+
    '<div class="toolbar"><button id="get-sdk">导出 SDK</button><button id="check-file" class="strong">选择可信源码</button></div>'+
    '<p id="check-result" role="status" style="overflow-wrap:anywhere;white-space:pre-wrap"></p>')
   $('#get-sdk').onclick=safe(()=>this.api.export('sdk'))
   const btn=$('#check-file'),result=$('#check-result')
   btn.onclick=safe(async()=>{
    btn.disabled=true;result.textContent='等待选择文件，首次编译需要解压工具链…'
    try{
     const {controller}=await this.api.choose('check')
     result.textContent=controller.label+' · '+(controller.id==='local-py'?'语法检查通过':'编译与链接通过')+'。未运行控制器。'
    }catch(e){result.textContent=e.message}
    finally{btn.disabled=false}
   })
 }
 showSetup(){
   dialog('启用 Godot 物理试跑',
    '<p>Windows x64 完整包内置 Godot 和 .NET 运行时，安装、启用后直接进入「物理试跑」。不需要另装引擎、SDK 或登录账号。</p>'+
    '<p>如果这里只能预览，请检查是否正在使用 64 位 Windows 和完整插件包，并确认磁盘和临时目录可写。重新安装前请导出布局、设置与回放。</p>'+
    '<div class="toolbar"><button id="download-setup" class="strong">保存安装与排错说明</button></div>')
   $('#download-setup').onclick=safe(()=>this.api.export('setup'))
 }
 status(msg,state=''){
   if(!this.canRun&&!this.replay){
    $('#dot').className=''
    set('#engine','预览版')
    $('#connect').title='查看本机试跑配置'
    return
   }
   $('#dot').className=state
   set('#engine',msg)
   $('#connect').title=this.loaded?(this.reply?.runner+' · 点击可重启引擎'):'点击连接物理引擎'
 }
 async switchPal(){
   const slider=$('#pal-res')
   if(slider.disabled||this.replay||this.cfg.camera.kind!=='ANALOG_VIDEO')return
   this.palControls()
   if(this.palPending)return
   const cfg=this.cfg,gen=this.generation
   this.palPending=true
   try{
     // Coalesce drag events, including a quick reversal while a response is in flight.
     while(this.cfg===cfg&&gen===this.generation&&!this.replay){
       const width=palWidths[slider.valueAsNumber]
       if(width===(cfg.camera.palWidth??320))break
       const reply=this.loaded?await this.api.player('pal',{level:width,offset:this.frame.tick-1,raw:cfg.camera.rgb}):null
       if(this.cfg!==cfg||gen!==this.generation||this.replay)return
       cfg.camera.palWidth=width
       this.monitor.cfg.camera.palWidth=width
       set('#eye-shape',palSize(width)+' · 25 帧/s')
       if(reply&&reply.steps>=(this.reply?.steps??0))this.accept(reply,true)
       this.palControls()
     }
     if(this.cfg===cfg&&!this.replay)await this.remember()
   }catch(e){
     if(cfg===this.cfg)slider.value=palWidths.indexOf(cfg.camera.palWidth??320)
     throw e
   }finally{
     this.palPending=false;this.palControls()
     if(cfg===this.cfg&&gen===this.generation&&palWidths[slider.valueAsNumber]!==cfg.camera.palWidth&&!this.replay)slider.oninput()
   }
 }
 palControls(){
   this.workspace.refresh()
   if($('#pal-output').hidden)return
   const slider=$('#pal-res'),width=palWidths[slider.valueAsNumber],label=palSize(width)
   set('#pal-size',label)
   slider.setAttribute('aria-valuetext',label)
   slider.disabled=this.busy||!!this.replay
   set('#pal-status',this.replay?'回放只读':width!==(this.cfg.camera.palWidth??320)?'正在切换…':'实时切换')
   $$('.pal-stops button').forEach((button,i)=>{
     button.disabled=slider.disabled
     button.setAttribute('aria-pressed',String(i===slider.valueAsNumber))
   })
 }
 buttons(){
   if(!this.cfg)return
   this.palControls()
   const r=!!this.replay,b=this.busy,can=!!this.inspection
   $('#controller').disabled=$('#course').disabled=$('#race-setup').disabled=b||r
   const draw=this.cfg.policy.routeMode==='draw'
   $('#race-setup').classList.toggle('draw',draw)
   set('#race-setup',draw?'赛制 · 抽签':'赛制 · 训练')
   $('#reset').title=draw?'按当前种子复位，重现本轮抽签':'复位'
   const previewOnly=!this.canRun&&!r
   document.body.classList.toggle('preview',previewOnly)
   $('#preview-note').hidden=$('#preview-bar').hidden=!previewOnly
   $('#connect').disabled=b||r||(!can&&this.canRun)
   $('#device-setup').disabled=b||r
   for(const btn of $$('[data-camera]'))btn.disabled=b||r||!!(this.custom&&!this.known)
   $('#go').disabled=b||(!can&&!previewOnly&&!r)
   $('#go').classList.toggle('pause',this.running)
   $('#go i').innerHTML=icon(previewOnly?'help':this.running?'pause':'play')
   set('#go span',previewOnly?'安装说明':this.running?'暂停':r?'播放':!can?'待绑定':this.failed?'重新连接':this.frame?.race?.ended?'重新试跑':this.loaded&&this.frame?.tick?'继续试跑':'开始试跑')
   $('#step').disabled=b||this.running||!can
   $('#reset').disabled=b||!can
   $('#seek').hidden=!r
   $('#manual').hidden=previewOnly||r||this.controller!=='manual'||this.panel==='car'
   $('#exercise-preset').hidden=$('#manual').hidden||this.running||!Object.hasOwn(exerciseNames,this.course)||!!this.frame?.tick
   $('#exercise-preset').disabled=b
   $('#state-led').className=this.failed?'bad':this.running?'on':''
   this.label()
 }
 label(){
  if(!this.frame)return
  const r=this.frame.race
  const desc=this.replay?(this.running?'回放中':'回放暂停'):!this.canRun?'静态预览':this.failed?'连接已中断':!this.inspection?'请先绑定车轮':
    r.ended?(r.finish==='complete'?'任务完成':'到达时限'):this.running?(r.blackout?'试跑中 · 停发':this.cfg.policy.routeMode==='draw'?'规则赛中':this.cfg.policy.training?'顺序训练中':'试跑中'):this.frame.tick?'已暂停':'准备试跑'
  set('#raceLabel',desc)
 }
 disconnect(e){
   this.generation++;this.failed=true;this.running=false;this.loaded=false;this.busy=false
   this.status('重新连接','failed');this.buttons();error(e)
 }
 async prepare(){
   if(!this.canRun){this.status('预览版');this.buttons();return}
   if(this.replay||!this.inspection)throw Error('请先完成四轮绑定并核对尺寸')
   if(this.loaded)return
   const cfg=clone(this.cfg);cfg.mode=sid(this.controller)
   // Only the manual session uses the full slider range. Leave saved controller limits intact.
   if(cfg.mode==='manual')cfg.physics.vmax=powerRange.vmax[1]
   validateConfig(cfg)
   this.status('引擎启动中')
   this.recording=this.wantRecord
   try{
     const reply=await this.api.player('load',{config:cfg,mounts:this.model.binding.mounts,id:this.controller,record:this.recording,offset:-1})
     this.loaded=true;this.failed=false;this.cfg.mode=cfg.mode;this.generation++;this.events=[]
     this.faults.clear();this.monitor.clear(cfg);this.reply=null
     this.accept(reply,true)
     this.lab.tune.loaded(reply)
     if(this.lab.diagnostics.enabled)await this.lab.diagnostics.install()
     this.status(/^Godot /.test(reply.runner)?'Godot 已连接':'接口测试','ready')
     recordings(this);this.buttons()
   }catch(e){this.disconnect(e);throw e}
 }
 async release(show=true){
   await this.pause()
   this.generation++;this.loaded=false;this.failed=false;this.running=false
   await this.api.player('stop')
   this.status('引擎已停止');this.buttons()
   if(show)notify('已释放 Godot 引擎与控制器')
 }
 async apply(next,message,mounts){
   if(this.replay)throw Error('请先退出回放')
   await this.pause()
   validateConfig(next)
   if(this.known&&(next.car.source!==this.cfg.car.source||next.car.revision!==this.cfg.car.revision))throw Error('装配版本不匹配')
   if(this.known&&this.known!==next.camera.kind)throw Error('采集接口必须对应装配配置')
   if(this.model.bound&&this.model.binding.confirmed){
     try{this.model.inspect(next.car);next.car.pads=this.model.pads()}
     catch(e){this.model.fitRig(this.cfg.car);throw e}
   }
   const old=this.cfg,previous=this.model.binding.mounts
   this.cfg=next
   if(mounts)this.model.binding.mounts=mounts
   this.loaded=false;this.generation++
   const position=$('#inspector').scrollTop
   try{
    this.refresh();this.events=[];this.present(preview(next),true)
    if(this.inspection&&!this.controller.startsWith('local-'))await this.prepare()
    else this.status('等待载入')
   }catch(e){
    this.cfg=old;this.model.binding.mounts=previous;this.loaded=false
    this.refresh();this.present(preview(old),true);this.buttons();throw e
   }
   this.buttons();$('#inspector').scrollTop=position
   await this.remember()
   if(message)notify(message)
 }
 async camera(name,force=false){
  if(!force&&this.cfg.camera.kind===name)return
  if(this.replay)throw Error('请先退出回放')
  await this.pause()
  await this.exclusive(async()=>{
    const stock=await this.stock(name)
    stock.cfg.map=clone(this.cfg.map)
    stock.cfg.policy=clone(this.cfg.policy)
    stock.cfg.physics.driveAxle=this.cfg.physics.driveAxle
    setCompetition(stock.cfg,this.cfg.policy.competition)
    await this.install(stock,false,true)
    if(!this.controller.startsWith('local-'))await this.prepare()
    notify((name==='CCD_LINE'?(stock.cfg.camera.shortLine?'128 点线阵':'线阵 CCD'):'模拟 PAL')+' 装配已加载，旧样本已清空')
  })
 }
 async restore(){
   if(this.custom)throw Error('导入车模请通过车模页换回默认车')
   const cfg=clone(this.presets[this.cfg.camera.kind]);cfg.map=clone(this.cfg.map)
   cfg.policy=clone(this.cfg.policy)
   this.undo=null
   setCompetition(cfg,this.cfg.policy.competition)
   await this.apply(cfg,'已恢复车模配置，保留当前赛制',madeBinding(this.specs[cfg.camera.kind]).mounts)
 }
 saveTemplate(){download(this.cfg.camera.kind+'-synthetic.csv',modelCSV(this.cfg),'text/csv')}
 saveSetup(){saveJson('NeedleMini-settings.json',{schema:'needle.settings.v3',config:this.cfg,mounts:this.model.binding.mounts})}
 async readSetup(file){
  if(file.size>300000)throw Error('设置文件过大')
  const setup=JSON.parse(await file.text())
  if(setup.schema!=='needle.settings.v3')throw Error('需要工作室导出的 v3 设置')
  const cfg=validateConfig(setup.config)
  if(cfg.car.source!==this.cfg.car.source||cfg.camera.kind!==this.cfg.camera.kind)throw Error('请先选择与配置匹配的车模和相机')
  for(const key of ['axle','track','xmin','xmax','width','height'])if(Math.abs(cfg.car[key]-this.model.measured[key])>.001)throw Error('设置与车模的几何参数不匹配')
  cfg.mode='manual';this.controller='manual';this.course='project'
  await this.apply(cfg,'已导入设置，手动控制。'+(cfg.policy.competition?'竞赛预设，编码器关闭。':'训练预设，编码器按配置启用。'),setup.mounts||{})
 }

 async track(course,update=false){
   if(this.replay)return
   const previous=this.course,driver=this.controller
   try{
     if(course==='editor'&&!this.draft)throw Error('场地仍在读取，请先打开场地编辑页')
     const cfg=clone(this.cfg),exercise=Object.hasOwn(exerciseNames,course)
     cfg.map=course==='lane'||course==='r22'?clone(this.presets[cfg.camera.kind].map):
       course==='push'?pushTrack():course==='topple'?toppleTrack():exercise?fieldPractice(course):fixCourse(this.draft)
     if(course==='r22')cfg.map.name='抽签练习 · 三门'
     const draw=course==='r22'||(course==='editor'&&eligible(cfg.map))
     const keep=update&&previous==='editor'&&course==='editor'&&preserveDraw(this.cfg,cfg.map)
     if(!keep)setCourseRules(cfg,draw,course==='lane'||exercise)
     if(draw&&!keep){
       cfg.policy.seed=freshSeed(cfg.policy.seed)
       cfg.policy.interruptions=true
       cfg.policy.beamMm=10
       setCompetition(cfg,true)
     }
     if(course==='lane')setCompetition(cfg,false)
     validateConfig(cfg)
     this.course=course
     if(!update&&!(this.controller==='local-native'&&this.keilState?.program))this.controller=course==='lane'?'demo':'manual'
     const message=course==='editor'?'已载入编辑区布局，'+(keep?'已保留原门 ID、路线设置和种子':draw?'已抽签，点「赛制」配置路线':'自由训练。规则赛需 3–10 扇标准门'):
       draw?'已抽签。点「赛制」可自排路线，记录页查看结果':course==='lane'?'三门顺序训练，感知闭环':
       course==='topple'?'左右两柱分别回正和倒下。按 W 撞击中间细柱，记录页查看倾角。':
       exercise?exerciseNames[course]+' · W 前进，第二门结束，记录页可导出近五轮':'按 W 前进，S 倒车，空格制动'
     await this.exclusive(()=>this.apply(cfg,!this.canRun?'场地预览已更新':message))
   }catch(e){this.course=previous;this.controller=driver;$('#course').value=previous;$('#controller').value=driver;throw e}
 }
 useProgram(controller){
   $('#controller option[data-local]')?.remove()
   const el=new Option(controller.label,controller.id)
   el.dataset.local='1';el.title=controller.sha256;$('#controller').add(el)
   this.controller=controller.id;$('#controller').value=controller.id
   this.loaded=false;this.failed=false;this.cfg.mode='external'
   this.status('等待载入');this.buttons()
 }
 async control(chosen){
   const old=this.controller
   try{
    await this.pause()
    if(chosen==='check'){$('#controller').value=old;this.checkSource();return}
    if(chosen==='keil'){$('#controller').value=old;openKeil(this);return}
    if(chosen==='choose'){
      $('#controller').value=old
      const box=dialog('本机控制器','<p>仅运行自己信任的源码。控制器在本机以当前用户身份执行，接口只提供传感器观测。请勿选择来源不明的文件。</p>'+
       '<p>支持单个 .py、.c 或 .cpp 文件（≤ 1 MiB）。内含 Python、C11 和 C++17 环境。首次选择 C / C++ 时会在临时目录展开编译器，可能需要数秒。</p>'+
       '<div class="toolbar"><button id="export-sdk">导出 SDK</button><button id="confirm-source" class="strong">选择可信源码</button></div>')
      $('#export-sdk').onclick=safe(()=>this.api.export('sdk'))
      $('#confirm-source').onclick=safe(async()=>{
        closeDialog()
        await this.exclusive(async()=>{
          this.loaded=false;this.status('选择文件与准备环境')
          const {controller}=await this.api.choose('controller')
          if(this.keilState)this.keilState.program=null
          this.useProgram(controller)
          notify('已选择 '+controller.label+'。点击开始后才会运行。')
          this.buttons()
        })
      })
      return
    }
    if(chosen===old)return
    const cfg=clone(this.cfg);cfg.mode=sid(chosen);this.controller=chosen
    await this.exclusive(()=>this.apply(cfg))
    if(chosen!=='manual'&&this.course!=='lane'&&!chosen.startsWith('local-'))notify('示例针对三门直线训练，其他布局建议使用手动驾驶。')
   }catch(e){this.controller=old;$('#controller').value=old;throw e}
 }
 async inject(id,mode){
   if(!this.loaded)await this.prepare()
   const d=this.cfg.devices.find(v=>v.id===id)
   if(this.cfg.policy.competition&&d.kind==='encoder')throw Error('竞赛预设暂时关闭编码器')
   if(d.kind==='camera'&&mode!=='disabled'&&this.cfg.devices.filter(x=>x.id!==id&&x.kind==='camera'&&(this.faults.has(x.id)?this.faults.get(x.id)!=='disabled':x.enabled)).length>=2)throw Error('最多同时启用两套同类视觉探头')
   const r=await this.api.player('fault',{id,value:mode,offset:this.frame.tick-1})
   this.faults.set(id,mode)
   set('#device-count',this.cfg.devices.filter(x=>this.faults.has(x.id)?this.faults.get(x.id)!=='disabled':x.enabled).length+' / '+this.cfg.devices.length)
   this.accept(r,true)
 }
 async lamp(level){
  if(!this.canRun)return this.apply({...this.cfg,light:level},'已保存照度设置')
  if(!this.loaded)await this.prepare()
  this.accept(await this.api.player('light',{level,offset:this.frame.tick-1}),true)
  this.cfg.light=level;notify('照度更新为 '+level)
 }
 accept(r,force=false){
  if(!r?.frame||this.replay)return
  const f=r.frame
  if(r.measures)f.measures=r.measures
  if(!force&&this.reply?.steps>r.steps)return
  const prev=this.reply?.frame?.index||0
  if(f.events?.length){
    const n=f.index>=prev?f.index-prev:f.events.length
    if(n>0)this.events.push(...f.events.slice(-n))
  }
  this.reply=r
  const before=this.running
  this.running=!r.paused
  this.lab.batch(r.samples)
  this.lab.observe(r.debug)
  this.present(f,force||r.paused)
  if(r.reason?.startsWith('条件暂停')&&r.paused)this.lab.diagnostics.stop(f,r.reason)
  if(before!==this.running||force)this.buttons()
  if(before&&!this.running&&r.reason&&!['paused','complete','timeout','step','ready','reset'].includes(r.reason)){
    notify(actionNames[r.reason]||r.reason,true,8500)
  }
 }
 present(f,force=false){
  const prev=this.frame
  this.frame=f
  if(!force&&prev?.tick===f.tick)return
  if(this.replay&&this.cfg.camera.kind==='ANALOG_VIDEO'){
    const width=this.replay.palWidthAt(f.tick)
    if(this.cfg.camera.palWidth!==width){
      this.cfg.camera.palWidth=width
      $('#pal-res').value=palWidths.indexOf(width)
      this.palControls()
    }
  }
  this.stage.sync(f)
  this.updates++
  if(force||this.panel==='live'||$('#detail').open)this.monitor.update(f,force)
  this.lab.sample(f,force)
  const c=f.car
  set('#clock',time(f.t));set('#gates',f.race.completed+' / '+f.race.total)
  if(force||prev?.race.penalty!==f.race.penalty)$('#penalty').innerHTML='+'+Number(f.race.penalty)+' <em>s</em>'
  $('#finish').hidden=!f.race.ended
  if(f.race.ended){
   set('#finish-time',f.race.finish==='complete'?time(f.t+f.race.penalty):'未完赛')
   saveHeat(this)
  }
  set('#speed',num(c.speed,2))
  set('#angle',num(c.wheels[0].angle/rad,1)+' / '+num(c.wheels[1].angle/rad,1))
  set('#force',num(c.suction,2))
  set('#push',num(Math.max(0,...f.posts.map(p=>p.move*1000)),1))
  const tilted=f.posts.filter(p=>p.fallen).length
  $('#contact').hidden=!c.contact&&!tilted
  if(c.contact||tilted)set('#contact',[['','门框接触','正在推柱','门框与圆柱接触'][c.contact],tilted?'已倒 '+tilted+' 根':''].filter(Boolean).join(' · '))
  if(this.replay)$('#timeline').value=f.tick
  this.label()
  if(force||this.panel==='record'&&performance.now()-this.lastData>90){this.lastData=performance.now();numbers(this)}
 }
 async pause(){
  if(this.replay){this.stopReview();return}
  if(this.pausing)return this.pausing
  if(!this.running)return
  ++this.generation
  this.running=false
  if(!this.loaded){this.buttons();return}
  $('#go').disabled=true;set('#go span','暂停中')
  this.pausing=(async()=>{
    try{this.accept(await this.api.player('pause',{offset:this.frame.tick-1,raw:this.cfg.camera.rgb}),true)}
    catch(e){this.disconnect(e)}
    finally{this.pausing=null;this.buttons()}
  })()
  return this.pausing
 }
 async toggle(){
   if(!this.canRun&&!this.replay)return this.showSetup()
   if(this.busy)return
   if(this.running){await this.pause();return}
   if(this.panel==='car'||this.panel==='tune')await this.tab('live')
   if(this.replay){
    if(this.frame.tick>=this.replay.duration)await this.seek(0)
    this.playTime=performance.now()-this.frame.tick*5
    this.running=true;this.buttons();return
   }
   await this.exclusive(async()=>{
    if(this.failed)await this.release(false)
    if(this.frame.race.ended&&this.cfg.policy.routeMode==='draw'){
     this.cfg.policy.seed=freshSeed(this.cfg.policy.seed);this.settings()
    }
     await this.prepareNextTick()
    if(!this.active)return
    if(!$('#toast').classList.contains('error'))$('#toast').hidden=true
    const reply=await this.api.player('run',{offset:this.frame.tick-1,input:this.drive})
    this.accept(reply,true)
    if(!this.active)await this.pause()
    this.poll()
   })
 }
 async prepareNextTick(){
   // Changing next-run preferences must never discard a paused run.
   if(!this.loaded||this.frame.race.ended||(!this.frame.tick&&this.recording!==this.wantRecord)){
     this.loaded=false;await this.prepare()
   }
 }
 async step(){
  if(this.busy||this.running)return
  if(this.panel==='car')await this.tab('live')
  if(this.replay)return this.seek(this.frame.tick+1)
  await this.exclusive(async()=>{
    if(this.frame.race.ended&&this.cfg.policy.routeMode==='draw'){
     this.cfg.policy.seed=freshSeed(this.cfg.policy.seed);this.settings()
    }
    await this.prepareNextTick()
    this.accept(await this.api.player('step',{offset:this.frame.tick-1,input:this.drive,raw:this.cfg.camera.rgb}),true)
  })
 }
 async reset(){
  await this.pause()
  if(this.replay)return this.seek(0)
  await this.exclusive(async()=>{
   this.setDrive(defaultDrive(this.controller==='manual',Object.hasOwn(exerciseNames,this.course)),false)
   for(const d of this.cfg.devices)if(d.fault!=='ok'){
      d.fault='ok'
   }
   this.loaded=false;await this.prepare()
  })
 }
 poll(){
   if(!this.running||!this.active||this.replay||this.pending)return
   const generation=this.generation,begin=performance.now()
   this.pending=this.api.player('frame',{offset:Math.max(-1,this.frame.tick-1),raw:this.cfg.camera.rgb&&$('#detail').open}).then(reply=>{
    if(this.generation===generation&&this.running&&!this.replay)this.accept(reply)
   }).catch(e=>{if(this.generation===generation)this.disconnect(e)}).finally(()=>{
    this.pending=null
    if(this.running&&!this.replay){
      const elapsed=performance.now()-begin
      this.scheduled=setTimeout(()=>this.poll(),Math.max(0,14-elapsed))
    }
   })
 }
 paint(now){
  requestAnimationFrame(this.paint)
  if(!this.active||!this.cfg)return
  if(this.replay&&this.running&&!this.seeking){
    const tick=Math.min(this.replay.duration,Math.floor((now-this.playTime)/5))
    if(tick>this.frame.tick)this.seek(tick,true).catch(e=>{this.stopReview();error(e)})
    if(this.frame.tick>=this.replay.duration)this.stopReview()
  }
  if(this.stage.dirty)this.stage.draw()
  if(now-this.lastRate>=1000){
    this.stage.canvas.dataset.frames=String(this.stage.frames);this.stage.canvas.dataset.poses=String(this.updates)
    this.stage.canvas.dataset.renderer=this.stage.renderer?'webgl':'plan'
    this.stage.canvas.dispatchEvent(new CustomEvent('needle:performance',{detail:{ms:now,frames:this.stage.frames,updates:this.updates,tick:this.frame?.tick||0,active:this.running&&!this.replay,wall:this.reply?.wall,lag:this.reply?.lag,bytes:this.reply?.bytes,steps:this.reply?.steps,reason:this.reply?.reason,rec:this.recording}}))
    this.lastRate=now
  }
 }
 async replayFile(){
   const f=await this.api.retrieve('replay')
   return this.custom?attachVehicle(f,await packModel(this.cfg,this.model.binding,this.model.glb)):f
 }
 async review(file){
   await this.pause()
   if(this.replay)await this.exitReview()
   await this.exclusive(async()=>{
     const r=await Replay.open(file||await this.replayFile())
     const f=await r.at(0)
     const o=r.model?await portable(this,await r.model.arrayBuffer()):await this.stock(r.config.camera.kind,true)
     if(r.config.recording?.mounts)o.model.binding.mounts=clone(r.config.recording.mounts)
     if(o.cfg.car.source!==r.config.car.source){o.model.dispose();throw Error('回放未匹配到车模')}
     this.hold={cfg:this.cfg,custom:this.custom,known:this.known,binding:this.model.binding,glb:this.model.glb,frame:this.frame,events:this.events,loaded:this.loaded,reply:this.reply,drive:this.drive,undo:this.undo}
     this.replay=r;this.events=r.events;this.model=o.model;this.cfg=clone(r.config);this.custom=o.custom;this.known=o.known;this.loaded=false
     if(this.cfg.camera.kind==='ANALOG_VIDEO')this.cfg.camera.palWidth=r.palWidthAt(0)
     this.refresh()
     $('#timeline').max=r.duration;set('#seek-end',time(r.duration*.005))
     this.present(f,true);this.status('离线回放','ready')
     if(this.panel==='car'||this.panel==='tune')await this.tab('record')
     recordings(this)
   })
 }
 stopReview(){
  this.running=false;this.seq++;this.seeking=false;this.buttons()
 }
 async seek(tick,play=false){
   if(!this.replay)return
   const seq=++this.seq;this.seeking=true
   try{
    const frame=await this.replay.at(clamp(Math.round(tick),0,this.replay.duration),play)
    if(seq===this.seq)this.present(frame,!play)
   }finally{if(seq===this.seq)this.seeking=false}
 }
 async exitReview(){
   if(!this.replay)return
   this.stopReview()
   const old=this.hold
   const model=await Vehicle.create(old.glb,old.binding,old.known?this.aliases:{})
   this.replay=null;this.hold=null;this.cfg=old.cfg;this.model=model;this.events=old.events
   this.loaded=old.loaded;this.reply=old.reply;this.known=old.known;this.custom=old.custom;this.undo=old.undo
   this.refresh();this.setDrive(old.drive,false);this.present(old.frame,true)
   this.status(this.loaded?/^Godot /.test(this.reply.runner)?'Godot 已连接':'接口测试':'等待载入',this.loaded?'ready':'')
   this.buttons()
 }
 setDrive(d,send=true){
   const speed=clamp(d.speed,Number($('#gas').min),Number($('#gas').max)),steer=clamp(d.steer,Number($('#turn').min),Number($('#turn').max))
   this.drive={speed,steer,fan:clamp(d.fan,0,1)}
   $('#gas').value=speed;$('#turn').value=steer;$('#vac').value=this.drive.fan*100
   $('#gas-v').value=num(speed,2)+' m/s';$('#turn-v').value=num(steer,1)+'°';$('#vac-v').value=num(this.cfg.physics.fanN*this.drive.fan**2,2)+' N'
   $('#gas').setAttribute('aria-valuetext',$('#gas-v').value)
   $('#vac').setAttribute('aria-valuetext',num(this.drive.fan*100,0)+'% · '+$('#vac-v').value)
   if(send&&this.running&&this.controller==='manual'&&!this.replay)this.sendInput()
 }
 async sendInput(){
   if(this.sending)return
   this.sending=true
   try{
    while(this.loaded&&this.running&&!this.replay&&this.controller==='manual'){
     const input=this.drive;await this.api.player('input',{input})
     if(input===this.drive)break
    }
   }catch(e){if(this.running)this.disconnect(e)}
   finally{this.sending=false}
 }
 keyboard(){
   const slider=()=>this.setDrive({speed:+$('#gas').value,steer:+$('#turn').value,fan:+$('#vac').value/100})
   for(const id of ['#gas','#turn','#vac'])$(id).oninput=slider
   const keyset={KeyW:'up',KeyS:'down',KeyA:'left',KeyD:'right',ArrowUp:'up',ArrowDown:'down',ArrowLeft:'left',ArrowRight:'right',Space:'stop'}
   const change=down=>e=>{
    if(this.controller!=='manual'||this.replay||$('#detail').open||$('#manual').hidden||e.ctrlKey||e.metaKey||e.altKey)return
    if(e.target.closest('#instrument,select,textarea,input:not([type="range"])'))return
    const key=keyset[e.code]
    if(!key)return
    if(e.target.matches('input[type=range]')&&e.code.startsWith('Arrow')&&(down||!this.keys.has(key)))return
    e.preventDefault()
    if(e.repeat)return
    if(down)this.keys.add(key);else this.keys.delete(key)
    const on=q=>this.keys.has(q)
    const steer=on('left')===on('right')?0:(on('left')?1:-1)*this.cfg.car.limit
    const speed=on('stop')||on('up')===on('down')?0:on('up')?.45:-.35
    this.setDrive({...this.drive,speed,steer})
   }
   window.addEventListener('keydown',change(true));window.addEventListener('keyup',change(false))
   const brake=()=>{this.keys.clear();this.setDrive({...this.drive,speed:0,steer:0})}
   $('#brake').onclick=brake
   window.addEventListener('blur',()=>{if(this.keys.size)brake()})
 }
}
let app,draft,requestTrial=false,ready=false
window.addEventListener('message',safe(async e=>{
 if(e.source!==parent||e.origin!==location.origin)return
 const data=e.data
 if(data?.type==='needle:auth'&&!app){
  app=new Studio(data.auth);app.draft=draft
  try{await app.start()}catch(e){
    if(!app.model){$('#empty').textContent='初始化失败。'+e.message;throw e}
    app.disconnect(e)
  }
  ready=true
  if(requestTrial&&app.cfg){requestTrial=false;await app.track('editor')}
 }
 if(data?.type==='needle:draft'){
  draft=data.map
  requestTrial||=!!data.trial
  if(app){
   const changed=JSON.stringify(draft)!==JSON.stringify(app.draft);app.draft=draft
   if(requestTrial&&ready&&app.cfg){
     requestTrial=false
     if(app.replay)await app.exitReview()
     await app.track('editor',app.course==='editor')
   }else if(ready&&changed&&app.course==='editor'&&!app.replay&&app.cfg&&!app.busy)await app.track('editor',true)
  }
 }
 if(!app)return
 if(data?.type==='needle:leave'){app.active=false;app.stage.active=false;app.lab.leave();await app.pause()}
 if(data?.type==='needle:show'){app.active=true;app.stage.active=true;app.stage.resize();app.stage.dirty=true}
}))
parent.postMessage({type:'needle:studio'},location.origin)
