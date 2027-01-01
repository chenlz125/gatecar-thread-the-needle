import {showHeat,bindHeat} from './heats.js'
import {$,$$,esc,set,time,kv,tag,dialog,icon,notify,safe,num,toggle,closeDialog,download,csv} from './common.js'

const names={size:'车模投影超限',start:'首门激活',early:'提前换门',pending:'停发中更新目标',switch:'切换发射',restore:'恢复发射',blackout:'暂停发射',hold:'保持原门',inactive:'非工作门',pass:'有效通过',repeat:'重复通过',complete:'完成',timeout:'超时',contact:'发生接触',pushed:'位移超 100 mm',tipped:'圆柱倒下',upright:'圆柱回正',light:'环境照度',fault:'设备注入',debug_tune:'仿真调参'}
const explain=v=>({'frame':'门框','cylinder':'圆柱','allowed during interruption':'停发期认可'}[v]||v||'')
function mark(e){return [names[e.type]||e.type,explain(e.id),explain(e.detail)].filter(Boolean).join(' · ')}
export function eventsView(app){
 const target=$('#markers')
 if(!target)return
 const replay=app.replay,t=app.frame?.tick??0
 const list=app.events
 const signature=[list.length,list.at(-1)?.tick,!!replay].join(':')
 if(target.dataset.key!==signature){
   target.dataset.key=signature
   target.innerHTML=list.slice(-300).reverse().map((e,i)=>'<button type="button" class="marker" data-tick="'+Number(e.tick)+'"><time>'+time(e.tick*.005)+'</time><span>'+esc(mark(e))+'</span>'+(e.add?'<b>+'+e.add+' s</b>':'')+'</button>').join('')||'<small>开始后记录事件</small>'
   for(const btn of $$('.marker',target)){
    btn.onclick=safe(async()=>{
      const tick=Number(btn.dataset.tick)
      if(!app.replay){if(!app.loaded||!app.recording)throw Error('需要开启记录并试跑');await app.review()}
      app.stopReview()
      await app.seek(tick)
    })
   }
   set('#event-total',list.length)
 }
 if(replay){
  for(const b of $$('.marker',target))b.classList.toggle('faint',Number(b.dataset.tick)>t)
 }
}
export function numbers(app){
 const f=app.frame,c=f?.car
 if(!c||!$('#force-now'))return
 set('#force-now',num(c.suction,3)+' N')
 set('#mesh-now',num(c.mesh*100,1)+'%')
 set('#floor-now',num(c.gap*1000,2)+' mm')
 set('#pitch-now',num(c.pitch*180/Math.PI,2)+'°')
 set('#current-contact',c.contact?['','门框','圆柱','门框、圆柱'][c.contact]:'无')
 set('#current-gate',f.race.blackout?'停发':f.race.active||'—')
 set('#ticks-now',f.tick+' 步')
 set('#log-stats',app.replay?'5 ms 回读':app.loaded?(app.reply?.records||0)+' 帧索引 · '+num((app.reply?.bytes||0)/1048576,2)+' MiB 已落盘':app.canRun?'等待载入':'选择已有 .nmr 文件查看试跑过程和采样数据。')
 for(const [i,w] of c.wheels.entries()){
   const row=$('#wheel'+i)
   if(!row)break
   set(row.children[1],w.grid?'网格':'平地')
   set(row.children[2],num(w.load,2))
   set(row.children[3],num(w.grip,2))
   set(row.children[4],num(w.slip,2))
 }
 for(const [i,p] of f.posts.entries()){
  set('#post'+i,num(p.move*1000,1)+' / '+num(p.peak*1000,1))
  set('#tilt'+i,p.tilt==null?'未记录':(p.fallen?'已倒':p.tilt>=2?'倾斜':'直立')+' · '+num(p.tilt,1)+'° / '+num(p.peakTilt,1)+'°')
 }
 showHeat(app)
 eventsView(app)
}
export function recordings(app){
 const cfg=app.cfg,r=app.replay
 const panel=$('#record')
 const monitoring=app.loaded&&app.recording&&!r
 const posts=cfg.map.objects.filter(v=>v.type==='cylinder')
 panel.innerHTML='<div class="section"><div class="heading"><h2>试跑记录</h2>'+tag(r?'回放中':!app.canRun?'仅回放':app.recording?'已开启':'关闭',!r&&!app.recording?'dry':'')+'</div>'+
  (!r&&app.canRun?toggle('write','下一轮录制',app.wantRecord)+'<small id="write-note">已开始的本轮保持原设置。复位或重新发车后生效。</small>':'')+'<p id="log-stats"></p>'+
  '<div class="actions"><button id="replay-now" '+(!monitoring?'disabled':'')+'>回看本轮</button><button id="open-replay">打开回放</button></div>'+
  '<div class="actions"><button id="export-replay" class="strong full" '+(!monitoring?'disabled':'')+'>'+icon('save')+'保存完整回放 .nmr</button>'+
  '<button id="export-csv" '+(!monitoring?'disabled':'')+'>车辆 CSV</button><button id="export-zip" '+(!monitoring?'disabled':'')+'>全部采样</button><button id="export-posts" '+(!monitoring||!posts.length?'disabled':'')+'>圆柱姿态 CSV</button></div>'+
  '<p>回放含逐步位姿、原始图像和全部交付值。另存后可跨会话打开。复位、载入参数或换车会替换当前临时记录。</p></div>'+
  '<div class="section"><div class="heading"><h2>场次结果</h2><button id="export-heat" class="plain">本轮 JSON</button></div><div id="heat-report"></div><div class="actions"><button id="export-runs" disabled>近五轮 CSV</button></div><p>仅统计本次打开工作室后结束的场次。复位前可保存单轮数据。</p></div>'+
  '<div class="section"><div class="heading"><h2>裁判事件</h2><span id="event-total" class="tag"></span><button id="event-csv" class="plain">CSV</button></div><div id="markers"></div></div>'+
  '<div class="section"><div class="heading"><h2>接触与路面</h2><span class="unit" id="ticks-now"></span></div><dl class="kv">'+
  [['当前发射','current-gate'],['触碰物体','current-contact'],['网格覆盖','mesh-now'],['下压力','force-now'],['吸口间隙','floor-now'],['车体俯仰','pitch-now']].map(([k,id])=>'<dt>'+k+'</dt><dd id="'+id+'"></dd>').join('')+'</dl>'+
  '<div style="height:12px"></div><table><thead><tr><th>轮</th><th>路面</th><th>载荷 N</th><th>附着</th><th>滑差</th></tr></thead><tbody>'+
  ['左前','右前','左后','右后'].map((s,i)=>'<tr id="wheel'+i+'"><td>'+s+'</td><td></td><td></td><td></td><td></td></tr>').join('')+'</tbody></table>'+
  (posts.length?'<p>圆柱位移 / 峰值 · mm</p><dl class="kv">'+posts.map((q,i)=>'<dt>'+esc(q.id)+'</dt><dd id="post'+i+'">—</dd><dt>倾角 / 峰值</dt><dd id="tilt'+i+'">—</dd>').join('')+'</dl>':'')+'</div>'+
  '<div class="section"><div class="heading"><h2>运行信息</h2></div>'+kv({'场地':cfg.map.name,'引擎':r?app.frame?.engine:app.loaded?app.reply.runner:'未载入','车模':cfg.car.name,'视觉':cfg.camera.kind,'随机种子':cfg.policy.seed,'规则':cfg.policy.routeMode==='draw'?'预排抽签':cfg.policy.legacy?'旧版训练':'训练判定','控制':r?r.config.mode:!app.canRun?'预览':$('#controller').selectedOptions[0]?.textContent||'—'})+
  '<div class="actions"><button id="sdk">控制器 SDK</button><button id="release">停止并释放</button></div></div>'
 if(!r&&app.canRun)$('[name="write"]',panel).onchange=e=>app.wantRecord=e.target.checked
 bindHeat(app)
 $('#replay-now').onclick=safe(()=>app.review())
 $('#open-replay').onclick=()=>$('#import-replay').click()
 for(const id of ['csv','zip','replay','posts'])$('#export-'+id).onclick=safe(async()=>{
  await app.pause()
  const b=$('#export-'+id);b.disabled=true
  try{
   if(id==='replay'){const f=await app.replayFile();download(f.name,f)}
   else await app.api.export(id==='zip'?'sensors':id)
  }finally{b.disabled=false}
 })
 $('#sdk').onclick=safe(()=>app.api.export('sdk'))
 if(!app.canRun){
  $('#release').hidden=true
  $('#replay-now').hidden=true
  $('#export-replay').parentElement.hidden=true
 }
 $('#release').disabled=!!r
 $('#release').onclick=safe(()=>app.release())
 $('#event-csv').onclick=()=>download('NeedleMini-events.csv',csv([['tick','time_s','event','id','detail','penalty_s'],...app.events.map(e=>[e.tick,e.tick*.005,e.type,e.id,e.detail,e.add])]),'text/csv')
 numbers(app)
}
export function help(app){
 dialog('物理试跑使用说明','<p>Godot 4.6.3 · Jolt 3D　每 5 ms 更新控制和采样。运行时已内置。</p><h3>从直线训练开始</h3><p>直接点「开始试跑」。默认控制器通过模拟读数穿过三扇依次激励的门，示例针对直线布置。试跑记分和数据独立于 GateCar 原生仿真。编辑场地时可返回场地编辑页，随后在顶部选「编辑中的场地」。</p>'+
 '<h3>按资料练习</h3><p>新建场地默认 270 mm 小门。把 3–10 扇标准门摆好后点「Godot 试车」，或直接选择「规则赛抽签练习」。点顶部「赛制」填写路线，每行一条，门号可重复。空白时使用自动生成的练习路线。复位按相同种子重跑，结束后直接开始会重新抽签。</p>'+
 '<p>规则赛以首门激励和末门有效遮光计时。连续误穿从第二次起每次加 30 秒，推移白柱（含超过 30 cm）、撞倒白柱或出界本身不加时。成绩及实际通过次序可从「记录」导出。训练按整车通过判断。</p>'+
 '<p>门区试验用第二扇门留出测量距离。点击「低速直行 · 风机关」设置 0.45 m/s 和零转角，再开始试跑。首门后 650 mm 记录质心相对门中心轴的横偏，正方向为门局部左侧。点复位可重做，记录页可导出最近五轮 CSV。</p>'+
 '<h3>圆柱倾倒与滚动</h3><p>选择同名场地，起跑后观察两侧斜柱，再前进撞击正前方的细柱。倾角从竖直向上计算，70° 记为倒下，回到 20° 内记为回正。倾倒事件本身不加罚，位移按质心在地面上的投影计算。</p><h3>试推圆柱</h3><p>将场地切到「推柱与倒车」。开始后按住 W 或 ↑ 加速，S 或 ↓ 倒车，A / D 左右打轮，松开回中，空格制动。也可直接调节速度、内轮角和风机。记录页可查看碰撞、网格覆盖及每根圆柱的位移。</p>'+
 '<h3>观察与调校</h3><p>点相机采样图放大，划过 ToF 网格查看距离和质量。在感知页底部点通道注入故障。车模页可分解装配、转动连杆、保存原生工程和便携包。运行中切换相机会先暂停，再装载另一套车模。修改前请保存本轮回放。</p>'+
 '<h3>调试与实车日志</h3><p>底部「波形」和「视觉」可冻结定位。在「诊断」设置条件暂停，点击事件返回对应时刻。用「回灌对比」把同一批观测交给两个已编译的 Keil 程序，查看最早出现差异的位置。</p>'+
 '<p>用「在线调参」修改本轮感知闭环，或调整 Keil 工程中已指定的仿真变量。用「实车」导入日志，再去「对齐分析」核对同名通道、循环耗时和台架数据。串口默认只读，模拟设备可离线试用。可选 NT1 需要配套固件、本地使能及逐次确认。实车与实测标定待验。</p>'+
 '<h3>控制器与规则</h3><p>内置 Python、C、C++ 示例无需额外工具。记录页可导出 SDK。本机源码以当前用户权限执行，只选择自己信任的单文件或 Keil 工程。当前实现用于训练，参数还需实车标定。组别答疑第 15 问提到超声波。硬件限定配件表有通用编码器，组别用法待核，竞赛预设关闭其输出。</p>'+
 '<div class="note">采集时钟上限为 30 MHz。默认 CCD 采用 1 MHz 读出、2 MHz 主时钟。调校页可填 500 kHz 板端候选值或选择 128 点线阵实验。模拟视频采用 27 MHz 接收链。两者的采样时序不随页面刷新率变化。</div>'+
 '<div class="toolbar"><button id="download-setup">保存安装与排错说明</button><button id="help-sdk">导出 SDK 与调试指南</button></div>')
 $('#help-sdk').onclick=safe(()=>app.api.export('sdk'))
 $('#download-setup').onclick=safe(()=>app.api.export('setup'))
}
