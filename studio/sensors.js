import {$,$$,esc,kinds,states,kv,num,round,options,value,toggle,choice,readFields,dialog,closeDialog,safe,notify,tag} from './common.js'
import {acceptanceCSV,logHeader} from './calibration.js'
import {wizard} from './pairing.js'
import {benchCSV} from './bench.js'
import {download} from './common.js'
import {validateConfig,validateCamera,setCompetition,powerRange} from './geometry.js'

const faultModes=['ok','offline','freeze','drop','delay','bias','noise','disabled']
const modes=(d,pal)=>Object.fromEntries([...faultModes,...(pal&&d.kind==='camera'?['unlock','lost_field']:[])].map(k=>[k,k==='ok'?'恢复正常':states[k]]))
const groups={mag:'感应幅值 · ADC / µT',camera:'采样行或视频帧 · Y8',photo:'ADC / 阈值电平 / 环境光',tof:'距离 mm / 质量码 / 强度 · 双回波依层排列',imu:'角速度 · °/s 和加速度 · g',sonar:'距离 · mm / 回波时长 · µs',encoder:'累计 / 增量 / 方向 / rad/s · 附加模式与锁存值'}
const f=(v,items)=>items.map(([name,label,factor,step])=>value(name,label,v[name],factor,step)).join('')
export function port(app,id){
 const d=app.cfg.devices.find(v=>v.id===id)
 if(!d)return
 const mount=app.model.binding.mounts?.[id]
 const el=dialog(kinds[d.kind]+' · '+id,kv({'输出':groups[d.kind],'安装零件':mount||'未绑定','坐标 mm':[d.x,d.y,d.z].map(t=>num(t*1000,2)).join(' / '),'采样与延迟':d.hz+' Hz · '+d.delayMs+' ms'})+
 '<pre class="mono" id="device-values" data-id="'+esc(id)+'"></pre>'+
 (d.kind==='mag'&&d.demod?'<canvas width="940" height="232" style="display:block;width:100%;border-radius:10px" id="coil-wave" aria-label="线圈 64 点 ADC 原始读数"></canvas><div class="toolbar"><span id="coil-stats">等待读数</span><button id="coil-save" disabled>导出 64 点</button></div>':'')+
 '<div class="form">'+choice('fault','故障注入',modes(d,app.cfg.camera.kind==='ANALOG_VIDEO'),app.faults.get(id)??(d.enabled?d.fault:'disabled'))+
 '<label>立即生效<button id="set-fault">发送至本轮</button></label></div>'+
 '<p>冻结或失联保留旧值，并标记无效。恢复时清空延迟队列，等待新样本。偏置、噪声和延迟通过数值与时间戳体现。</p>'+
 '<div class="toolbar"><button id="bind-port">查看安装位置</button><button id="change-port" class="strong">编辑设备</button></div>')
 $('#bind-port').disabled=!mount||!app.model.parts.some(p=>p.name===mount)
 $('#bind-port').onclick=safe(async()=>{closeDialog();await app.tab('car');app.selectPart(mount)})
 $('#change-port').disabled=!!app.replay
 $('#set-fault').disabled=!!app.replay||!app.canRun
 if(!app.canRun)$('#set-fault').textContent='需本机试跑'
 if(app.cfg.policy.competition&&d.kind==='encoder'){
   $('#set-fault').disabled=$('select',el).disabled=true
   $('#set-fault').textContent='竞赛预设已锁定'
 }
 $('#set-fault').onclick=safe(async()=>{
   const mode=$('select',el).value
   await app.inject(id,mode);closeDialog()
   notify(id+'　'+(mode==='ok'?'等待新样本':states[mode]))
 })
 $('#change-port').onclick=safe(async()=>{await app.pause();editDevice(app,id)})
 if(app.frame)app.monitor.update(app.frame,true)
}
export function deviceList(app){
 const cfg=app.cfg
 const rows=cfg.devices.map(d=>'<tr><td><button class="plain" data-edit="'+esc(d.id)+'">'+esc(d.id)+'</button></td><td>'+kinds[d.kind]+'</td><td>'+esc(app.model.binding.mounts?.[d.id]||'—')+'</td><td>'+d.hz+'</td><td>'+tag(d.enabled?'启用':'关闭',d.enabled?'':'dry')+'</td><td><button data-clone="'+esc(d.id)+'" class="plain">复制</button></td></tr>').join('')
 const el=dialog('传感器配置','<p>点击 ID 调整安装、响应和误差。复制后可独立配置，最多 32 路，最多两路同制式视觉。切换制式请使用顶部按钮。</p><div class="scrollbox" style="max-height:53vh;margin-top:10px"><table><thead><tr><th>设备 ID</th><th>类别</th><th>关联零件</th><th>Hz</th><th>状态</th><th></th></tr></thead><tbody>'+rows+'</tbody></table></div>'+
  '<div class="toolbar"><select id="new-kind" aria-label="新建类别">'+options(kinds,'tof')+'</select><button id="add-device" class="strong">添加设备</button></div>',true)
 $$('[data-edit]',el).forEach(b=>b.onclick=()=>editDevice(app,b.dataset.edit))
 $$('[data-clone]',el).forEach(b=>b.onclick=()=>editDevice(app,b.dataset.clone,true))
 $('#add-device').onclick=()=>editDevice(app,null,true,$('#new-kind').value)
}
function fields(d){
 const range=['range','最大量程 m'],near=['near','盲区 mm',1000],beam=['beam','全波束角 °']
 switch(d.kind){
  case 'mag':return f(d,[['tau','包络时间常数 ms',1000],['phaseDeg','接收相移 °']])+toggle('demod','单频 DFT 和原始采样',d.demod)+'<p class="wide">150 kHz 参考载波。默认返回整流包络。开启后每次以 600 kS/s 读 64 点，输出 I/Q 与原始 ADC。正交通道对比请用相同采样相位，饱和或弱信号不使用相位。</p>'
  case 'photo':return f(d,[range,near,beam,['threshold','比较阈值',1,1],['hysteresis','滞回宽度',1,1]])+toggle('emitter','主动发光',d.emitter)
  case 'tof':return choice('zones','分区',{1:'单区',4:'4 × 4',8:'8 × 8'},d.zones)+f(d,[range,near,beam])+toggle('rejectMixed','混合目标置无效',d.rejectMixed)+toggle('dualReturn','分离近、远回波',d.dualReturn)+'<p>8 × 8 最高 15 Hz，其余最高 60 Hz。双回波由区内子射线分组，完全遮挡时无法取得远目标。</p>'
  case 'sonar':return f(d,[range,near,beam,['air','声速 m/s']])+toggle('acousticGuard','检测相邻探头串扰',d.acousticGuard!==false)
  case 'imu':return f(d,[['range','角速度满量程 °/s'],['accelG','加速度量程 g']])+toggle('gyroOnly','仅陀螺仪',d.gyroOnly)+toggle('accelOnly','仅加速度计',d.accelOnly)+toggle('magnetometer','六轴和三轴磁力计',d.magnetometer)+'<p class="wide">均不选时输出六轴惯性。加速度偏置与噪声用 mg。九轴扩展采用可调静磁场，不输出航向真值。</p><div id="flux" class="form three wide">'+f(d,[['earthX','场地 Bx µT'],['earthY','By µT'],['earthZ','Bz µT'],['hardX','硬铁 X µT'],['hardY','硬铁 Y µT'],['hardZ','硬铁 Z µT'],['magLimit','满量程 µT'],['magNoise','噪声 µT']])+'</div>'
  case 'encoder':return choice('side','计数车轮',{0:'左后轮',1:'右后轮'},d.side)+choice('decoder','输出方式',{0:'A / B 正交计数',1:'脉冲和方向',2:'单路霍尔',3:'单圈磁编码'},d.decoder)+f(d,[['counts','每轴转计数',1,1],['ratio','传感轴转数 / 轮转'],['missRate','漏计概率 %',100]])+'<p class="wide">正交填倍频后计数。单路霍尔仅输出速率和无符号计数。单圈磁编码按相邻读数展开，间隔超过半转会混叠，漏计选项模拟保持上一读数。</p>'
  case 'camera':return '<div class="note wide">视场角、曝光和采集时钟由同一制式的视觉通道共享。请在调校页调整。</div>'
 }
}
function editDevice(app,id,copy=false,prototype){
 const cfg=app.cfg,d=structuredClone(cfg.devices.find(v=>v.id===id)||app.presets[cfg.camera.kind].devices.find(v=>v.kind===prototype))
 const index=cfg.devices.findIndex(v=>v.id===id),competition=cfg.policy.competition&&d.kind==='encoder'
 const mounts=app.model.binding.mounts||{}
 let name=d.id
 if(copy){let j=2;while(cfg.devices.some(x=>x.id===name))name=d.kind+j++}
 const list={'':'未关联'}
 for(const p of app.model.parts)if(p.name!=='__proto__')list[p.name]=p.name
 const el=dialog((copy?'新建':'编辑')+' · '+kinds[d.kind],
 '<form id="device-form"><div class="form three"><label>通道 ID<input type="text" name="id" maxlength="48" pattern="[A-Za-z0-9_\\-]+" required value="'+esc(name)+'"></label>'+
 choice('mount','关联装配零件',list,mounts[id]||'')+toggle('enabled',competition?'竞赛预设已锁定':'启用此通道',d.enabled&&!competition,competition)+
 '<p class="wide">原点为后轴中点的地面投影，X 向前，Y 向左，Z 向上。俯仰正值向上。关联零件用于核对位置，输入位姿为传感器实际采样基准。</p>'+
 f(d,[['x','前向 X mm',1000],['y','左向 Y mm',1000],['z','高度 Z mm',1000],['yaw','偏航 °'],['pitch','俯仰 °'],['roll','横滚 °']])+
 '<h3 class="wide">采样与误差</h3>'+
 (d.kind==='camera'?'<label>固定采样率 Hz<input disabled value="'+d.hz+'"></label>':f(d,[['hz','采样率 Hz'],['phaseMs','相位 ms']]))+
 f(d,[['delayMs','交付延迟 ms'],['gain','增益'],['bias','固定偏置'],['noise','噪声标准差'],['drift','每秒漂移'],['walk','随机游走 / √s'],['dropout','丢样概率 %',100],['temp','温度 °C'],['tempCoeff','偏置 / °C']])+
 '<h3 class="wide">探头参数</h3>'+fields(d)+'</div>'+
 '<div class="toolbar">'+(!copy?'<button id="remove-port" type="button" class="danger">移除</button>':'')+
 '<button type="button" id="all-ports">返回列表</button><button type="submit" class="strong">保存并复位</button></div></form>',true)
 const form=$('#device-form')
 $('#all-ports').onclick=()=>deviceList(app)
 if(d.kind==='imu'){
   const modes=['gyroOnly','accelOnly','magnetometer'].map(k=>$('[name='+k+']',el))
   for(const mode of modes)mode.onchange=()=>{
     if(mode.checked)for(const other of modes)if(mode!==other)other.checked=false
     $('#flux').hidden=!modes[2].checked
   }
   $('#flux').hidden=!d.magnetometer
 }
 const dual=$('[name="dualReturn"]',el),mixed=$('[name="rejectMixed"]',el)
 if(dual&&mixed){
   dual.onchange=()=>{if(dual.checked)mixed.checked=false}
   mixed.onchange=()=>{if(mixed.checked)dual.checked=false}
 }
 const zones=$('[name="zones"]',el)
 if(zones)zones.onchange=()=>{
   const hz=$('[name="hz"]',el);hz.value=Math.min(Number(hz.value),zones.value==='8'?15:60)
 }
 if(!copy)$('#remove-port').onclick=safe(async()=>{
  const next=structuredClone(cfg);next.devices.splice(index,1)
  const to={...mounts};delete to[id]
  await app.apply(next,'已移除 '+id,to)
  deviceList(app)
 })
 form.onsubmit=safe(async e=>{
  e.preventDefault()
  const next=structuredClone(cfg)
  const updated=readFields(form,d);updated.fault='ok'
  if(copy)next.devices.push(updated);else next.devices[index]=updated
  validateConfig(next)
  const to={...mounts}
  if(!copy)delete to[id]
  const key=$('[name="mount"]',form).value
  if(key)to[updated.id]=key
  await app.apply(next,'已更新 '+updated.id,to)
  closeDialog()
 })
}
export function settings(app){
 const cfg=app.cfg,p=cfg.physics,b=cfg.car,a=cfg.camera,pol=cfg.policy
 const line=a.kind==='CCD_LINE'
 const label=cfg.calibration?(cfg.calibration.source==='synthetic'?'合成测试':'导入参数')+' v'+cfg.calibration.version:'未标定'
 const cylinders=cfg.map.objects.filter(v=>v.type==='cylinder')
 const el=$('#tune')
 el.innerHTML='<div class="section" id="power-limits"><div class="heading"><h2>车速与风机</h2><span class="tag">仿真参数</span></div>'+
 '<div class="form">'+f(p,[['vmax','控制器限速 · m/s'],['fanN','满档下压力 · N']])+'</div>'+
 '<p>手动驾驶可直接拉到 8.00 m/s，控制器限速仅用于自动驾驶和外部程序。</p><p id="power-hint"></p><div class="actions"><button id="power-stock" type="button">填入默认值</button><button type="submit" form="tuning" class="strong">应用并复位</button></div></div>'+
 '<div class="section"><div class="heading"><h2>传感器</h2>'+tag(cfg.devices.length+' 路')+'</div>'+
 '<div class="actions"><button id="ports" class="strong">编辑安装与采样</button></div>'+
 '<p>运行中点开感知页的通道可注入故障。组别答疑第 15 问提到超声波。编码器有通用附件依据，组别用法待核，竞赛预设关闭其输出。</p></div>'+
 '<div class="section"><div class="heading"><h2>实车标定</h2>'+tag(label,'warn')+'</div>'+
 '<div class="actions"><button id="pair-wizard" class="strong full">实车标定向导 · 双日志对齐</button></div>'+
 '<div class="actions"><button id="template">合成样表</button><button id="calibrate">导入 CSV</button></div>'+
 '<div class="actions"><button id="empty-log">空白表头</button><button id="requirements">验证工况表</button></div>'+
 '<details><summary>台架测量转参数</summary><p>输入称重、滚行、中位、定圆、阶跃、抓地、吸力、拖柱、滚阻和正碰的原始值。只保留已测行，未测参数沿用旧值。合成例表可看各列用途。</p>'+
 '<div class="actions"><button id="bench-blank">测量模板</button><button id="bench-demo">合成例表</button><button id="bench-import">计算参数</button></div></details>'+
 '<div class="actions"><button id="undo-fit" '+(app.undo?'':'disabled')+'>回滚上次标定</button><button id="prior">恢复默认</button></div>'+
 '<p>拟合与验证需分轮采集。导入结果仅用于当前配置，实测精度需独立验证。</p></div>'+
 '<form id="tuning"><div class="section"><div class="heading"><h2>规则与场景</h2></div>'+
 '<div id="policy" class="form">'+choice('legacy','判罚版本',{'false':pol.routeMode==='draw'?'规则赛 · 连续误穿罚时':'训练 · 连续误穿罚时','true':'旧版 · 推柱超 10 cm 加时'},pol.legacy,true)+
 toggle('competition','保守预设 · 无编码器',pol.competition)+toggle('stopOnContact','接触时调试暂停',pol.stopOnContact)+
 f(pol,[['seed','随机种子',1,1],['minSwitch','最短切换 s'],['maxSwitch','最长切换 s'],['blackout','停发概率 %',100],['hold',pol.routeMode==='draw'?'自动路线保持比例 %':'保持概率 %',100],['downMin','最短停发 s'],['downMax','最长停发 s']])+'</div>'+
 '<p>'+(pol.routeMode==='draw'?(pol.interruptions?'预排路线抽签。停发期原门有效，提前换门不送分。':'预排路线抽签。停发及提前换门已关闭。'):pol.training?'顺序训练不切换、不停发。':'自由训练只累计不同的门。')+'</p>'+
 '<div id="ambient" class="form" style="margin-top:10px">'+f(cfg,[['maxSeconds','时限 s',1,1],['light','相对照度']])+'</div>'+
 '<div class="actions"><button type="button" id="lamp">仅更新照度</button></div></div>'+
 '<div class="section"><div class="heading"><h2>采集与动力学</h2></div>'+
 '<details open><summary>视觉采集 · '+(line?'线阵':'PAL')+'</summary><div class="form" id="optics">'+
 (line?toggle('shortLine','128 点线阵实验 · TSL1401CL',a.shortLine)+'<div class="wide actions"><button type="button" id="ref-rate">1 MHz 参考</button><button type="button" id="slow-rate">500 kHz 板端候选</button></div>':'')+
 f(a,[['clockHz','采集 MHz',.000001],['driveHz',line?'主时钟 MHz':'解码时钟 MHz',.000001],['ppm','时钟公差 ppm'],['fov','水平视场 °'],['exposure','相对曝光'],['contrast','对比度'],['blur','运动积分比例 0–1'],['distort','径向畸变 k1']])+
 (line?'':toggle('rgb','附带 RGB 数据',a.rgb))+'</div>'+
 '<p>车端采集上限 30 MHz。<span id="line-note"></span></p><p role="status" id="budget"></p></details>'+
 '<div id="physics"><details><summary>附着、负压和圆柱</summary><div class="form">'+
 f(p,[['ampTurns','门激励 · 安匝'],['mu','平地摩擦系数'],['meshMu','网格附着倍率'],['meshLeak','网格泄漏 %',100],['fanTau','风机响应 ms',1000],['postKg','圆柱质量 g',1000],['postMu','柱底摩擦系数'],['bounce','恢复系数'],['postDamp','柱平移阻尼 1/s'],['postRoll','倒柱滚阻系数']])+'</div></details>'+
 '<details><summary>电机、转向与轮胎</summary><p>前轮机械阿克曼。四驱模拟四个独立轮端，沿用当前车模质量与几何，实车须重新标定。</p><div class="form">'+choice('driveAxle','驱动方式',{rear:'后轮驱动',all:'四轮驱动'},p.driveAxle,true)+f(p,[['zeroDeg','零位偏移 °'],['leftGain','左转比例'],['rightGain','右转比例'],['rollRadius','滚动半径 mm · 0 随几何',1000],['servoRate','舵速 °/s'],['servoTau','转向响应 ms',1000],['deadDeg','死区 °'],['motorTau','电机响应 ms',1000],['torque','单轮转矩 mN·m',1000],['rolling','滚阻系数'],['corner','侧偏参数']])+'</div></details></div>'+
 (cylinders.length?'<details id="cylinder-tests"><summary>圆柱初姿与尺寸 · 试验</summary><p>'+(pol.routeMode==='draw'?'规则赛使用直径 20 cm、高 20 cm 的白色圆柱，仿真从直立开始。可切换到训练模式调整尺寸和初倾。':'仅影响这次试跑。请确认柱体与车、门及其他柱体不重叠。')+'</p>'+cylinders.map((c,i)=>'<h3>'+esc(c.id)+'</h3><div id="cylinder-'+i+'" class="form">'+f({angle:0,leanDeg:0,...c},[['leanDeg','初倾 0–90°'],['angle','倾倒方位 °'],['radius','半径 mm',1000],['height','高度 mm',1000]])+'</div>').join('')+'</details>':'')+
 '<details><summary>车体与惯性</summary><div id="rig" class="form">'+f(b,[['mass','质量 g',1000],['cg','质心 X mm',1000],['cgy','质心 Y mm',1000],['cgz','质心 Z mm',1000],['ix','Ixx kg·m²'],['iy','Iyy kg·m²'],['iz','Izz kg·m²'],...(b.revision==='C'?[]:[['clearance','吸口间隙 mm',1000]]),['r','轮胎几何半径 mm',1000],['limit','内轮极限 °']])+'</div></details>'+
 '<div class="actions"><button class="strong" type="submit">应用参数并复位</button></div></div></form>'+
 '<div class="section"><div class="heading"><h2>项目设置</h2></div><div class="actions"><button id="save-setup">导出 JSON</button><button id="load-setup">导入 JSON</button></div><p>包含设备、场地和动力学。自定义几何请使用车模包单独保存。</p></div>'
 const power=$('#power-limits',el)
 for(const field of $$('input',power)){
   const [low,high]=powerRange[field.name]
   field.min=low;field.max=high;field.setAttribute('form','tuning')
   field.insertAdjacentHTML('afterend','<small>'+low+' – '+high+(field.name==='vmax'?' m/s':' N')+'</small>')
 }
 const powerReadout=()=>{
   const full=$('[name=fanN]',power).valueAsNumber
   setPowerHint(Number.isFinite(full)&&full>=0&&full<=powerRange.fanN[1]?
     '平地稳态　20% 档 '+num(full*.04,2)+' N · 满档 '+num(full,2)+' N':'请核对满档下压力范围')
 }
 function setPowerHint(text){$('#power-hint',power).textContent=text}
 power.oninput=powerReadout;powerReadout()
 $('#power-stock',power).onclick=()=>{
   for(const field of $$('input',power))field.value=app.presets[a.kind].physics[field.name]
   powerReadout()
 }
 if(pol.routeMode==='draw')for(const input of $$('#cylinder-tests input',el))input.disabled=true
 const preset=$('[name="competition"]',el),legacy=$('[name="legacy"]',el)
 preset.onchange=()=>{
   legacy.disabled=preset.checked||pol.routeMode==='draw'
   if(preset.checked)legacy.value='false'
 }
 preset.onchange()
 $('#ports').onclick=safe(async()=>{await app.pause();deviceList(app)})
 $('#pair-wizard').onclick=safe(async()=>{await app.pause();wizard(app)})
 $('#calibrate').onclick=()=>$('#import-calibration').click()
 $('#bench-blank').onclick=()=>download(cfg.camera.kind+'-bench.csv',benchCSV(cfg),'text/csv')
 $('#bench-demo').onclick=()=>download(cfg.camera.kind+'-bench-demo.csv',benchCSV(cfg,true),'text/csv')
 $('#bench-import').onclick=()=>$('#import-bench').click()
 $('#template').onclick=()=>app.saveTemplate()
 $('#empty-log').onclick=()=>download('NeedleMini-blank.csv',logHeader(),'text/csv')
 $('#requirements').onclick=()=>download(cfg.camera.kind+'-cases.csv',acceptanceCSV(cfg),'text/csv')
 $('#save-setup').onclick=()=>app.saveSetup()
 $('#load-setup').onclick=()=>$('#import-setup').click()
 $('#prior').onclick=safe(()=>app.restore())
 $('#undo-fit').onclick=safe(async()=>{
  if(!app.undo)return
  await app.apply(structuredClone(app.undo),'已恢复上一组参数和版本')
  app.undo=null;app.settings()
 })
 $('#lamp').onclick=safe(()=>app.lamp(Number($('[name="light"]',el).value)))
 const clk=$('[name="clockHz"]',el),drive=$('[name="driveHz"]',el)
 const sensor=$('[name="shortLine"]',el)
 if(line){
   clk.oninput=()=>drive.value=round(Number(clk.value)*(sensor.checked?1:2),8)
   sensor.oninput=()=>{clk.value=sensor.checked?.5:1;clk.oninput()}
   drive.readOnly=true
 }
 else{clk.readOnly=true;drive.readOnly=true}
 const budget=()=>{
   const node=$('#budget')
   const short=!!sensor?.checked
   $('#line-note').textContent=!line?'PAL 解码器使用 27 MHz 采样，参考源公差 ≤50 ppm。':short?'128 点光电二极管阵列，CLK 与读出同频。第 129 拍释放输出，曝光项调节亮度。此实验沿用线阵安装面，硬件需另配。':'默认 CCD 每行 1,546 个读出周期，另留 54 个周期，主时钟为数据率的两倍。'
   const cam={kind:cfg.camera.kind,shortLine:short,clockHz:clk.valueAsNumber*1e6,driveHz:drive.valueAsNumber*1e6,ppm:$('[name="ppm"]',el).valueAsNumber}
   try{
     validateCamera(cam)
     node.style.color='var(--teal)'
     const peak=cam.driveHz*(1+cam.ppm*1e-6)
     node.textContent=(line?'主时钟上界 ':'按源公差折算 ')+num(peak/1e6,6)+' MHz'+(line?'，含余量的最慢读出 '+num((short?.02:0)+(short?129000:1600000)/(cam.clockHz*(1-cam.ppm*1e-6)),4)+' ms / 5 ms。':'。一行 1,728 点，50 场 / 秒。锁相与抖动待实测。')
   }catch(e){node.style.color='#9d4512';node.textContent=e.message}
 }
 $('#optics').addEventListener('input',budget);budget()
 if(line){
   const rate=v=>{
     clk.value=v
     $('[name="ppm"]',el).value=50
     clk.dispatchEvent(new Event('input',{bubbles:true}))
     notify('已填入线阵候选值，点击“应用参数并复位”生效。板端 ADC 同步与 DMA 仍需实测。')
   }
   $('#ref-rate').onclick=()=>rate(1)
   $('#slow-rate').onclick=()=>rate(.5)
 }
 $('#tuning').onsubmit=safe(async e=>{
  e.preventDefault()
  const next=structuredClone(cfg)
  for(const [k,s] of [['physics','#physics'],['camera','#optics'],['policy','#policy'],['car','#rig']])next[k]=readFields($(s),cfg[k])
  next.physics=readFields(power,next.physics)
  next.map.objects.filter(v=>v.type==='cylinder').forEach((c,i)=>Object.assign(c,readFields($('#cylinder-'+i),{angle:0,leanDeg:0,...c})))
  next.policy.legacy=legacy.value==='true'
  const v=readFields($('#ambient'),cfg)
  next.light=v.light;next.maxSeconds=v.maxSeconds
  setCompetition(next,next.policy.competition)
  await app.apply(next,'参数已应用')
 })
 if(app.replay)$$('input,button,select',el).forEach(b=>b.disabled=!['save-setup','template','empty-log','requirements','bench-blank','bench-demo'].includes(b.id))
}

