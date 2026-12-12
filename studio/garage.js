import {$,$$,num,round,kv,tag,esc,str,options,choice,value,toggle,readFields,dialog,safe,closeDialog,notify,download,csv,icon} from './common.js'
import {Vehicle,defaultBinding,axisNames,packModel,unpackModel,infoGLB,joinGLTF,sha256} from './vehicle.js'
import {dimensionReview} from './allowance.js'
import {hasRig,adjust} from './rig.js'
import {solve,rad,clamp,validateConfig} from './geometry.js'

export const pieces=['左前轮','右前轮','左后轮','右后轮']
const mm=(x,n=2)=>num(x*1000,n)
const fmtList=(a,sep=' × ')=>a.map(k=>mm(k)).join(sep)
const byName=arr=>Object.fromEntries(arr.map(k=>[k,k]))
export function madeBinding(spec){
 return {...structuredClone(defaultBinding),mounts:Object.fromEntries(Object.entries(spec.sensors).map(([k,v])=>[k,v.occurrence]))}
}
function checkKnown(app,json){
 return (json.extras?.source===app.presets.CCD_LINE.car.source&&Object.hasOwn(app.presets,json.extras?.configuration))?json.extras.configuration:null
}
export async function portable(app,data){
 const {cfg,binding,glb}=await unpackModel(data)
 const known=checkKnown(app,infoGLB(glb))
 if(known&&(known!==cfg.camera.kind||cfg.car.source!==app.presets[known].car.source||cfg.car.revision!==app.presets[known].car.revision))throw Error('相机与装配配置不匹配，请使用配套的车模包')
 if(!known&&hasRig(cfg.car))throw Error('外部模型不能使用内置支架参数，请按独立车模导入')
 const model=await Vehicle.create(glb,binding,known?app.aliases:{})
 if(!model.bound||!binding.confirmed){model.dispose();throw Error('便携车模缺少四轮绑定或尚未确认')}
 for(const key of ['axle','track','xmin','xmax','width','height'])if(Math.abs(model.measured[key]-cfg.car[key])>.001){
  model.dispose();throw Error('几何参数 '+key+' 与模型相差超过 1 mm，请重新绑定')
 }
 return {model,cfg,custom:true,known}
}
async function readSTEP(file){
 if(file.size>70*1024*1024)throw Error('单一 STEP 文件最大为 70 MiB')
 notify('本机正在读取 STEP 装配，可能需要几十秒…',false,0)
 const bytes=await file.arrayBuffer(),hash=await sha256(bytes)
 const worker=new Worker(new URL('./step-worker.js',import.meta.url))
 let timer
 try{
  return await new Promise((ok,no)=>{
   const fail=msg=>no(Error(msg))
   worker.onerror=e=>{e.preventDefault();fail('无法转换 STEP，请检查装配和本地 WebAssembly 支持')}
   worker.onmessage=({data})=>data.file?ok(data.file):fail(data.error)
   timer=setTimeout(()=>fail('STEP 读取超时，请减少复杂曲面或导出简化配置'),120000)
   worker.postMessage({bytes,hash,name:file.name},[bytes])
  })
 }finally{clearTimeout(timer);worker.terminate()}
}
export async function receiveVehicle(app,files){
 if(!files.length)return
 if(app.replay)throw Error('请先退出回放')
 await app.pause()
 const f=files.filter(x=>/\.(nmc|gl[bt]f?|step|stp)$/i.test(x.name))
 if(f.length!==1)throw Error('请选择一个 STEP、GLB、glTF 或 NMC。glTF 需要同时选中配套资源')
 const [file]=f
 if(file.size>181000000)throw Error('文件过大，请先简化装配')
 const data=/\.st(e)?p$/i.test(file.name)?await readSTEP(file):/\.gltf$/i.test(file.name)?await joinGLTF(files):await file.arrayBuffer()
 if(/\.nmc$/i.test(file.name)){
    const config=await portable(app,data)
    await app.install(config,true)
    await app.tab('car')
    notify('已载入便携车模和配套参数')
    return
 }
 const json=infoGLB(data),known=checkKnown(app,json)
 let b=known?madeBinding(app.specs[known]):{unit:'m',forward:'+X',up:'+Y',wheels:['','','',''],ack:false,confirmed:false,mounts:{}}
 const model=await Vehicle.create(data,b,known?app.aliases:{})
 if(!known){
   const guess=model.guess()
   if(guess.every(Boolean)){
     b.wheels=guess
     model.compute(b)
   }
 }
 const cfg=structuredClone(app.presets[known||app.cfg.camera.kind])
 cfg.map=structuredClone(app.cfg.map);cfg.policy=structuredClone(app.cfg.policy);cfg.mode='manual'
 if(!known){
   cfg.car.name=(model.extra.file||file.name).replace(/\.\w+$/,'').slice(0,90)
   cfg.car.source=typeof model.extra.source==='string'?model.extra.source:await sha256(data)
   cfg.car.revision='import';delete cfg.car.rigTilt;delete cfg.car.deck
 }
 if(known&&!model.bound)model.binding.confirmed=false
 await app.install({model,cfg,custom:true,known},false)
 await app.tab('car')
 notify(model.bound&&model.binding.confirmed?'已匹配两轴四轮和转向连杆':model.extra.kind==='part'?'单个零件仅供预览，试跑需要完整车模':'请检查比例与轮组映射，确认后才能试跑')
}
export function summary(model,cfg){
 const v=model.measured,b=cfg.car
 let report=null,why=''
 if(model.bound&&model.binding.confirmed){
  try{report=model.inspect(b)}catch(e){why=e.message}
 }else why=model.extra.kind==='part'?'这是单个零件，未绑定四轮。请选择完整装配或车模包。':'尚未确认四个轮组、车头和比例。未完成绑定时只能查看模型。'
 return {report,why}
}
function columns(m){
 const options=Object.fromEntries(m.parts.map(p=>[p.name,p.name]))
 return {'':'请选择零件',...options}
}
export function scanInfo(app,report){
 const el=dialog('转向包络 · '+report.rows.length+' 个位置',kv({'包络长 × 宽 mm':fmtList([report.length,report.width]),'直行长 × 宽 mm':fmtList([report.atZero.length,report.atZero.width]),
  '最大瞬时宽度':mm(report.widest.width)+' mm　@ '+num(report.widest.deg,2)+'°','对应零件':report.widest.limits[1]+' → '+report.widest.limits[3],
  '最大长宽值':mm(report.worst)+' mm　@ '+num(report.angle,2)+'°','相应边界零件':report.part,'相邻步长':num(report.interval,3)+'°'})+
  '<div class="note warn">本页按网格扫查名义尺寸。临界和超限件均需复核，未计入工艺公差、松动量、线束和材料变形。</div>'+
  '<div class="scrollbox"><table><thead><tr><th>目标 °</th><th>左轮 °</th><th>右轮 °</th><th>长 mm</th><th>宽 mm</th><th>预检</th></tr></thead><tbody>'+
  report.rows.map(r=>'<tr class="'+(r===report.widest?'hl':'')+'"><td><button class="plain" data-angle="'+r.deg+'">'+num(r.deg,2)+'</button></td><td>'+num(r.l,2)+'</td><td>'+num(r.r,2)+'</td><td>'+mm(r.length)+'</td><td>'+mm(r.width)+'</td><td>'+r.status+'</td></tr>').join('')+
  '</tbody></table></div><div class="actions"><button id="dump-scan">导出全部位置 CSV</button></div>',true)
 $$('[data-angle]',el).forEach(b=>b.onclick=()=>{
   $('#steer-scan').value=b.dataset.angle;$('#steer-scan').dispatchEvent(new Event('input'));closeDialog()
 })
 $('#dump-scan').onclick=()=>{
  download('NeedleMini-sweep.csv',csv([['target_deg','left_deg','right_deg','length_mm','width_mm','status','rear','right','front','left'],
    ...report.rows.map(r=>[r.deg,r.l,r.r,r.length*1000,r.width*1000,r.status,...r.limits])]),'text/csv')
 }
}
export function selectPart(app,name){
 const p=app.model.parts.find(p=>p.name===name)
 if(!p)return
 app.stage.highlight(name)
 $('#part-name').value=name
 const v=p.size
 $('#selected-part').textContent=fmtList([v.x,v.z,v.y])+' mm'
 const ids=app.cfg.devices.filter(d=>app.model.binding.mounts?.[d.id]===name).map(d=>d.id)
 $('#mapped-devices').textContent=ids.length?'已关联 '+ids.join('、'):''
}
export function garage(app){
 const cfg=app.cfg,model=app.model,b=cfg.car,m=model.measured,c=app.custom,view=$('#car')
 const {report,why}=summary(model,cfg)
 app.inspection=report
 const ready=!!report
 $('#steer-scan').min=-b.limit;$('#steer-scan').max=b.limit;$('#steer-scan').disabled=!ready
 $('#garage-title').textContent=b.name+'　·　'+(model.extra.configuration||'自定义模型')
 const origin=model.extra.massSI?'SW 质量属性':'手动输入 / 初值'
 const shell=kv({'外廓 mm':fmtList([m.xmax-m.xmin,m.width,model.mountedHeight??m.height]),
   ...(model.bound?{'轴距 / 轮距 mm':fmtList([m.axle,m.track],' / '),'轮径 × 胎宽 mm':fmtList([m.r*2,m.tread])}:{}),
   ...(ready?{'质量':num(b.mass*1000,2)+' g','惯性来源':origin,'传感器':cfg.devices.filter(d=>d.enabled).length+' 路启用'}:{})})
 view.innerHTML='<div class="section"><div class="heading"><h2>'+esc(b.name)+'</h2>'+tag(!c?'Rev C':ready?'已绑定':'预览',ready?'':'warn')+'</div>'+
  '<p>'+esc(c&&!app.known?'导入模型':'微型阿克曼 · 后轮驱动')+'　'+model.parts.length+' 个部件</p><div style="height:11px"></div>'+shell+
  '<div class="actions"><button id="shell-bind" '+(!c||model.extra.kind==='part'||app.replay?'disabled':'')+'>轴向与轮组</button><button id="car-info">质量与来源</button></div>'+
  (why?'<div class="note warn">'+esc(why)+'</div>':'')+'</div>'+
  (ready&&hasRig(b)&&app.known?'<form class="section" id="mount-rig"><div class="heading"><h2>实装调节</h2>'+tag('SW 联动')+'</div>'+
  '<div class="form">'+value('rigTilt','俯仰角 °',b.rigTilt,1,.5)+value('inlet','吸口离地 mm',b.clearance,1000,.1)+'</div>'+
  '<div class="actions"><button type="submit" '+(app.replay?'disabled':'')+'>应用并复位</button></div>'+
  '<p>抬头为正，范围 ±5°。吸口可调 8.5–10 mm，底板保持 9 mm。光心、质心与碰撞体随装配更新。</p></form>':'')+
  '<div class="section"><div class="heading"><h2>零件与连杆</h2></div><label class="field"><select id="part-name" aria-label="选择零件">'+options(columns(model),'')+'</select></label>'+
  '<div id="selected-part" class="caption"></div><p id="mapped-devices"></p>'+
  (ready?kv({'内 / 外轮角':'—'}).replace('<dd>','<dd id="angle-readout">')+'<p>拖动下方转向滑块。点选零件可查看尺寸，鼠标拖动旋转，滚轮缩放。</p>':'')+
  '</div><div class="section"><div class="heading"><h2>150 mm 尺寸预检</h2>'+(ready?tag(report.status,report.status==='范围内'?'':'warn'):'')+'</div>'+
  (ready?kv({'扫掠长 × 宽 mm':fmtList([report.length,report.width]),'最大瞬时宽度':mm(report.widest.width)+' mm','对应转角':num(report.widest.deg,2)+'°','检查间隔':num(report.interval,2)+'°'})+
  '<div class="actions"><button id="scan-info">查看全部 '+report.rows.length+' 个位置</button><button id="dim-info">检查余量</button></div>':'<p>完成四轮绑定后检查左右极限和中间位置。</p>')+
  '<p>只校核名义几何，赛前需另核实公差与实物尺寸。</p></div>'+
  '<div class="section"><div class="heading"><h2>车模文件</h2></div>'+
  '<div class="actions"><button id="download-sw" class="full">'+icon('save')+'内置原生 SW 工程</button><button id="download-nmc" '+(!ready?'disabled':'')+'>导出车模包</button><button id="receive-nmc">导入车模</button>'+
  '<button id="receive-sw">读取本机 SW</button><button id="stock">换回默认车</button></div>'+
  '<p>车模包 .nmc 自带装配网格、轮组绑定和参数。可离线读取单文件 STEP / STP、GLB 或同时选择 glTF、bin 和贴图。STEP 需保留装配层级，读入后核对轮组和材料参数。直接读取 SLDASM / SLDPRT 需要本机可用的 SOLIDWORKS，内置样车无此依赖。</p></div>'
 if($('#mount-rig')){
  const el=$('#mount-rig'),{rigTilt,inlet}=el.elements
  rigTilt.min=-5;rigTilt.max=5;inlet.min=8.5;inlet.max=10
  rigTilt.disabled=inlet.disabled=!!app.replay
  el.onsubmit=safe(async e=>{
   e.preventDefault()
   const next=adjust(structuredClone(cfg),rigTilt.valueAsNumber,inlet.valueAsNumber,model.binding.mounts)
   await app.exclusive(()=>app.apply(next,'已同步支架、吸口和质量属性'))
  })
 }
 $('#download-sw').onclick=safe(()=>app.api.export('sw'))
 $('#download-nmc').onclick=safe(async()=>{
    const data=await packModel(cfg,model.binding,model.glb)
    download('Vehicle-'+cfg.camera.kind+'.nmc',data)
 })
 $('#part-name').onchange=e=>selectPart(app,e.target.value)
 $('#shell-bind').onclick=()=>bind(app)
 $('#car-info').onclick=()=>dialog('质量属性与来源',kv({'来源':model.extra.file||b.name,'装配配置':model.extra.configuration||'外部几何','轴向':model.binding.forward+' / '+model.binding.up,'单位':model.binding.unit,'原件 SHA-256':b.source,...(model.extra.stepSha256?{'STEP SHA-256':model.extra.stepSha256}:{}),'质量来源':origin,
    '质心 mm':ready?fmtList([b.cg,b.cgy,b.cgz],' / '):'未确认','车轴系惯量 kg·m²':ready?[b.ix,b.iy,b.iz].map(k=>num(k,9)).join(' / '):'未确认',
    '面片数':model.extra.triangles||'未记录'})+'<p>默认车采用 SW 等效密度和设计质量，尚无实物称重。质心和惯性已经换算至前、左、上车体坐标。自定义模型如无材料属性，应在调校页输入实测值。</p>')
 if(ready){
  $('#scan-info').onclick=()=>scanInfo(app,report)
  $('#dim-info').onclick=()=>dimensionReview(app,report)
 }
 $('#receive-nmc').onclick=()=>$('#import-car').click()
 $('#receive-sw').onclick=()=>swRead(app)
 $('#stock').onclick=safe(()=>app.camera(cfg.camera.kind,true))
 if(app.replay)for(const id of ['#receive-sw','#stock','#receive-nmc'])$(id).disabled=true
 if(ready)steer(app)
 if(app.stage.selected)selectPart(app,app.stage.selected)
}
function swRead(app){
 const el=dialog('读取 SOLIDWORKS 模型','<p>插件会打开系统选取窗口，并在本机用只读方式提取模型。请将装配和引用零件放在可访问的位置。已打开的用户文档会保留。</p>'+
  '<label class="field" style="margin-top:14px">装配配置名，可留空<input id="sw-cfg" maxlength="100" placeholder="默认读取活动配置"></label>'+
  '<p>内置装配可填 CCD_LINE 或 ANALOG_VIDEO。直接选择零件时仅预览。</p><div class="actions"><button id="pick-sw" class="strong">选择 SLDASM 或 SLDPRT</button></div>')
 $('#pick-sw').onclick=safe(async()=>{
   const config=$('#sw-cfg').value
   closeDialog()
   await app.pause()
   await app.exclusive(async()=>{
     notify('等待选取或转换装配，请稍候…',false,0)
     const job=await app.api.choose('cad',config)
     const file=await app.api.retrieve(job)
     await receiveVehicle(app,[file])
   })
 })
}
export function steer(app){
 const v=Number($('#steer-scan').value)
 $('#steer-value').value=num(v,1)+'°'
 app.stage.steering=v;app.stage.explode=Number($('#explosion').value)*.0007
 if(app.stage.garage&&app.frame)app.stage.sync(app.frame)
 const [l,r]=solve(app.cfg.car,v).map(x=>Math.abs(x/rad))
 if($('#angle-readout'))$('#angle-readout').textContent=num(Math.max(l,r),2)+'° / '+num(Math.min(l,r),2)+'°'
}
function bind(app){
 const model=app.model,b=model.binding,v=app.cfg.car,axes=byName(axisNames)
 const el=dialog('确认轴向与轮组','<form><div class="form three">'+choice('unit','网格单位',{m:'米',cm:'厘米',mm:'毫米'},b.unit)+choice('forward','车头正向',axes,b.forward)+choice('up','车顶方向',axes,b.up)+
 '<h3 class="wide">轮组映射</h3><div class="wide form">'+pieces.map((title,i)=>choice('w'+i,title,columns(model),b.wheels[i])).join('')+'</div>'+
 '<div class="wide actions"><button type="button" id="guess">按轴向重新识别</button></div>'+
 '<h3 class="wide">转向机构</h3>'+[['k','主销间距 mm'],['arm','转向臂纵深 mm'],['toe','后臂内偏 mm'],['limit','内轮限位 °']].map(([key,title])=>value(key,title,v[key],key==='limit'?1:1000)).join('')+
 '<div class="note wide" id="dimensions">轮序按车上视角确定。单件只作为预览。导入外部网格时默认采用当前转向机构和传感器初值，需逐项核对。</div>'+
 toggle('confirmed','确认四轮与比例',b.confirmed)+'</div>'+
 '<div class="toolbar"><button type="button" id="dismiss-bind">取消</button><button type="submit" class="strong">应用车模</button></div></form>',true)
 const get=k=>$('[name="'+k+'"]',el)
 const make=async()=>{
   const binding={...b,unit:get('unit').value,forward:get('forward').value,up:get('up').value,
    wheels:pieces.map((_,i)=>get('w'+i).value),confirmed:get('confirmed').checked}
   return Vehicle.create(model.glb,binding,app.known?app.aliases:{})
 }
 $('#guess').onclick=safe(async()=>{
   const test=await make()
   try{
    const names=test.guess()
    names.forEach((name,i)=>get('w'+i).value=name)
    if(!names.every(Boolean))throw Error('无法自动定位四个车轮，请手动指定或检查轴向')
    test.compute({...test.binding,wheels:names},app.known?app.aliases:{})
    const d=test.measured
    $('#dimensions').textContent='预计轴距 '+mm(d.axle)+' mm，轮距 '+mm(d.track)+' mm，轮径 '+mm(d.r*2)+' mm，车高 '+mm(d.height)+' mm。请核对后确认。'
   }finally{test.dispose()}
 })
 $('#dismiss-bind').onclick=closeDialog
 $('form',el).onsubmit=safe(async e=>{
  e.preventDefault()
  const next=await make()
  try{
   if(!next.binding.confirmed||!next.bound)throw Error('请完成四轮绑定并确认，检查车辆前后与左右方向')
   const cfg=structuredClone(app.cfg)
   cfg.car={...readFields(el,v),...next.measured}
   if(app.known&&hasRig(v))for(const key of ['mass','cg','cgy','cgz','ix','iy','iz'])cfg.car[key]=v[key]
   if(!next.measured.mass)Object.assign(cfg.car,{cg:cfg.car.axle*.46,cgy:0,cgz:Math.min(cfg.car.height*.4,.14)})
   validateConfig(cfg)
   const s=next.inspect(cfg.car)
   if(s.status!=='范围内')notify('尺寸预检为'+s.status+'。仅用于研究试跑。',true)
   await app.install({model:next,cfg,custom:true,known:app.known},false)
   closeDialog()
  }catch(err){if(app.model!==next)next.dispose();throw err}
 })
}

