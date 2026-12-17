import {$,esc,dialog,closeDialog,choice,value,toggle,kv,num,time,saveJson,download,csv} from './common.js'
import {setCompetition,validateConfig} from './geometry.js'
import {setCourseRules,parseRoutes,freshSeed,gateNumbers,heatData} from './rules.js'

const gateList=cfg=>cfg.map.objects.filter(o=>o.type==='gate')
const digits=(table,ids)=>ids?.map(id=>table.get(id)||id).join(' → ')||'—'
const hardware='<details id="hardware"><summary>实车核对清单</summary>'+
 '<p>全程车体投影须能放入 150 × 150 mm。机械阿克曼前轮转向，后驱或四驱。负压限有防护装置的涵道风扇。</p>'+
 '<p>主控可选 Ai8051U、STC32G144K246、STC32G12K128、STC32G8K64、STC8H8K64U。禁用 K230 等额外 SoC，成品 IMU 模块不能带 MCU。</p>'+
 '<p>摄像头可不装。线阵 CCD 与模拟视频分别适配，车端采集时钟上限按本项目 30 MHz 检查。超声可用。编码器的参赛资格请现场确认，保守预设会关闭它。</p>'+
 '<p>电磁调理电路自行制作。可用主控内置 OPA、TSV774IPT 或 TSV772IDT，增益可编程放大器按专项例外核对。小门参考 150 kHz、6 匝、33 μH，发射功率不超过 5 W。激励安匝数需实测，不能用瓦数代替。</p>'+
 '<p>软件仅检查虚拟车模及配置，无法检验实物的元件、防护和加工误差。</p></details>'

export function setupHeat(app){
 const cfg=app.cfg,p=cfg.policy,table=gateNumbers(cfg.map),mode=p.routeMode==='draw'?'draw':p.training?'ordered':'practice'
 const sizes=[...new Set(gateList(cfg).map(g=>Math.round(g.width*1000)+' × '+Math.round(g.height*1000)))].join('、')
 const panel=dialog('赛制与电磁门',
  '<form id="heat-form"><div class="heat-intro"><strong>'+esc(cfg.map.name)+'</strong><span>'+table.size+' 扇 · '+esc(sizes)+' mm</span></div>'+
  '<p>本组问答第 37 问指定小门。中门可用于原版兼容练习。</p>'+
  '<div class="form">'+choice('heat-mode','判定方式',{draw:'规则赛 · 预排抽签',ordered:'顺序训练 · 整车通过',practice:'自由训练 · 随机切换'},mode)+
  choice('opening','统一净空',{keep:'保留当前尺寸',small:'小门 · 270 × 270 mm',medium:'中门练习 · 360 × 360 mm'},'keep')+
  choice('frame-tone','门框颜色',{white:'白色',gray:'灰色',sand:'沙色'},p.frameTone)+
  choice('axle-mode','阿克曼驱动',{rear:'前轮转向 · 后驱',all:'前轮转向 · 四驱'},cfg.physics.driveAxle)+'</div>'+
  '<section id="draw-settings"><div class="form">'+value('r-seed','抽签种子',p.seed,1,1)+
  value('r-visits','自动排程次数 · 0 为门数 × 3',p.visits,1,1)+
  value('r-beam','光束距坡顶 mm · ≥ 10',p.beamMm)+
  '<div class="redraw"><button type="button" id="redraw">换一个种子</button></div>'+
  '<label class="wide">预排路线 · 每行一条，可重复穿同一扇门<textarea id="route-lines" rows="3" maxlength="42000" spellcheck="false" placeholder="留空生成练习路线，或输入 G1 G2 G2 G3">'+esc(p.routes.map(r=>r.map(id=>table.get(id)).join(' ')).join('\n'))+'</textarea></label></div>'+
  '<p id="route-preview"></p><div class="heat-flags">'+toggle('r-interrupt','允许停发和提前换门',p.interruptions)+toggle('r-preset','保守传感器预设 · 关闭编码器',p.competition||mode!=='draw')+'</div>'+
  '<p>首门发射起表，末次有效遮光熄灯停表。连续误穿从第二次起每次加 30 秒。白柱推移、倾倒均不加时。停发期间原门有效。整车离开门框平面后才可再次触发。</p>'+
  '<p>抽签使用当前种子。复位重现本轮，完赛后重新试跑会换种子。调校页可改切换间隔、停发与保持。默认参数用于训练。</p></section>'+
  '<p id="practice-info"></p>'+hardware+
  '<div id="heat-error" role="alert" hidden></div><div class="toolbar"><button id="cancel-heat" type="button">取消</button><button type="submit" id="apply-heat" class="strong">应用并复位</button></div></form>',true)
 const field=name=>$('[name="'+name+'"]',panel)
 const lines=$('#route-lines',panel),err=$('#heat-error',panel)
 const info=()=>{
  const type=field('heat-mode').value,draw=type==='draw'
  const rows=lines.value.split(/\r?\n/).filter(l=>l.trim()).length
  $('#draw-settings').hidden=!draw
  for(const el of $('#draw-settings').querySelectorAll('input,textarea'))el.disabled=!draw
  field('r-visits').disabled=!draw||!!rows
  $('#route-preview').textContent=rows?'已输入 '+rows+' 条 · 每条次数须相同，最多 60 条。编号按当前场地。':'自动生成最多 30 条练习路线，按路程与入门角度筛选。无官方路线数据。'
  $('#practice-info').textContent=draw?'':type==='ordered'?'按门编号顺序走完全程，不停发、不提前换门。':'随机切换工作门，每扇实体门只累计一次。规则赛需要 3–10 扇标准门。'
  $('#practice-info').hidden=draw
  err.hidden=true
 }
 field('heat-mode').onchange=()=>{
   if(field('heat-mode').value==='draw'&&mode!=='draw')field('r-seed').value=freshSeed(p.seed)
   info()
 }
 lines.oninput=info;info()
 $('#redraw').onclick=()=>{field('r-seed').value=freshSeed(Number(field('r-seed').value))}
 $('#cancel-heat').onclick=closeDialog
 $('#heat-form').onsubmit=async event=>{
  event.preventDefault()
  const button=$('#apply-heat')
  if(button.disabled)return
  button.disabled=true
  try{
   const next=structuredClone(cfg),type=field('heat-mode').value,draw=type==='draw'
   const size={small:.27,medium:.36}[field('opening').value]
   if(size)for(const g of gateList(next))g.width=g.height=size
   setCourseRules(next,draw,type==='ordered')
   next.policy.frameTone=field('frame-tone').value
   next.physics.driveAxle=field('axle-mode').value
   if(draw){
    setCompetition(next,field('r-preset').checked)
    Object.assign(next.policy,{seed:field('r-seed').valueAsNumber,interruptions:field('r-interrupt').checked,
     beamMm:field('r-beam').valueAsNumber,visits:field('r-visits').disabled?0:field('r-visits').valueAsNumber,routes:parseRoutes(lines.value,next.map)})
   }
   validateConfig(next)
   await app.exclusive(()=>app.apply(next,draw?'已按种子抽签，可在记录页核对计时':'训练设置已应用'))
   closeDialog()
  }catch(e){err.hidden=false;err.textContent=e.message;err.scrollIntoView({block:'nearest'})}
  finally{button.disabled=false}
 }
}
export function saveHeat(app){
 if(app.replay||!app.loaded||!app.frame.race.ended||app.heatGeneration===app.generation)return
 app.heatGeneration=app.generation
 const item=heatData(app)
 const history=app.heats??=[]
 history.push(item)
 if(history.length>5)history.shift()
}
export function showHeat(app){
 const node=$('#heat-report')
 if(!node||!app.frame)return
 const {race:r}=app.frame,cfg=app.cfg,p=cfg.policy,draw=r.routeMode==='draw'||p.routeMode==='draw'
 const table=gateNumbers(cfg.map)
 const label=draw?(gateList(cfg).some(g=>g.width===.36)?'含中门 · ':'')+(p.routes?.length?'自排':'生成练习')+' · '+(r.routeNumber?r.routeNumber+' / '+r.poolSize:'待抽签'):p.training?'顺序训练':'自由训练'
 const d=r.ended?(r.finish==='complete'?time(((r.stopTick>=0?r.stopTick:app.frame.tick)-(r.startTick??0))*.005+r.penalty):'未完赛'):'进行中'
 const measured=Number.isFinite(r.peakLengthMm)
 node.innerHTML=kv({'赛制':label,'当前工作门':r.blackout?'停发 · '+(table.get(r.target)||'')+' 仍有效':table.get(r.active)||'—',
   '通过次数':r.completed+' / '+r.total,'种子':p.seed,'成绩':app.frame.tick?d:'待发车',
   ...(draw?{'路线直线距离':r.poolSize?num(r.plannedM,2)+' m':'—','路线池范围':r.poolSize?num(r.shortestM,2)+'–'+num(r.longestM,2)+' m':'—'}:{}),
   ...(measured?{'峰值长 × 宽':num(r.peakLengthMm,1)+' × '+num(r.peakWidthMm,1)+' mm','触门 / 刮底':r.gateContacts+' 次 / '+num(r.peakScrapeMm,2)+' mm',
     '峰值滑移 / 网格':num(r.peakSlip*100,1)+'% / '+num(r.peakMesh*100,1)+'%','首门后 650 mm':r.firstExitTick>0?num(r.firstExitOffsetMm,2)+' mm':'—','末次通过横偏':r.completed?num(r.exitOffsetMm,1)+' mm':'—'}:{})})+
   (draw?'<p>预排　'+(r.ended?esc(digits(table,r.planned)):'结束后显示')+'<br>实过　'+esc(digits(table,r.passed))+'</p>':'')+
   (r.sizeWarning?'<p class="limit-warning">车体投影超过 150 × 150 mm，请复核转向与装配。</p>':'')
 $('#export-heat').disabled=!app.frame.tick
 const n=app.heats?.length||0,b=$('#export-runs')
 b.disabled=!n;b.textContent='近 '+Math.min(5,n)+' 轮 CSV'
}
export function bindHeat(app){
 $('#export-heat').onclick=()=>saveJson('NeedleMini-heat.json',heatData(app))
 $('#export-runs').onclick=()=>{
  const rows=[['course','interface','drive','seed','route','visits','passed','finish','seconds','penalty_s','score_s','gate_contacts','scrape_mm','slip_ratio','grid_ratio','last_offset_mm','exit_gate','exit_650_tick','exit_650_lateral_mm','final_target_mps','final_steer_deg','final_fan','length_mm','width_mm','over_size']]
  for(const v of app.heats.slice(-5)){
   const r=v.race
   rows.push([v.course,v.camera,v.drive,v.seed,r.routeNumber,r.total,r.completed,r.finish,v.seconds,r.penalty,v.scoreSeconds,r.gateContacts,r.peakScrapeMm,r.peakSlip,r.peakMesh,r.completed?r.exitOffsetMm:null,r.firstExitId,r.firstExitTick>0?r.firstExitTick:null,r.firstExitTick>0?r.firstExitOffsetMm:null,v.inputs.speed,v.inputs.steer,v.inputs.fan,r.peakLengthMm,r.peakWidthMm,r.sizeWarning])
  }
  download('NeedleMini-last5.csv',csv(rows),'text/csv')
 }
}
