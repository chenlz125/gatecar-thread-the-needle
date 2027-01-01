import {$,$$,dialog,closeDialog,esc,safe,set,saveJson} from './common.js'

const pins=['A1','A2','A3','A4','B1','B2','B3','B4']
const roles={auto:'自动识别',motor:'驱动电机',left:'左驱动',right:'右驱动','left-':'左反转','right-':'右反转',steer:'转向舵机',fan:'风机',esc:'风机电调',off:'断开'}
const adc={auto:'自动',coilL:'左电磁',coilR:'右电磁',coilQ:'正交电磁',ir1:'光电 1',ir2:'光电 2',ir3:'光电 3',ir4:'光电 4',ir5:'光电 5',ir6:'光电 6','':'断开'}
const numbers=[
 ['speed','满占空比车速 (m/s)',8,.01,8,.01],
 ['dead','电机死区 (%)',0,0,70,.01],
 ['full','PWM 满量程',10000,1,65535,1],
 ['center','舵机中位 (μs)',1500,500,2500,1],
 ['gain','转角系数 (°/μs)',.09,-1,1,.001],
 ['clock','系统时钟 (Hz)',30000000,1000000,240000000,1],
 ['press','按键时刻 (ms)',500,0,60000,5],
 ['hold','按住时长 (ms)',150,5,60000,5]
]
const options=group=>Object.entries(group).map(([value,name])=>'<option value="'+value+'">'+name+'</option>').join('')

function tuning(){
 return '<details id="keil-settings"><summary>通道与标定</summary>'+
  '<p>默认跟随逐飞常用引脚和工程宏。舵机按脉宽换算，风机电调按 1–2 ms 换算。车速仍受「调校」中的限速约束。</p>'+
  '<div id="k-bench" hidden><p id="k-readings"></p><button type="button" id="k-use-fit">填入台架拟合值</button> <button type="button" id="k-revert-fit" disabled>撤销填入</button></div>'+
  '<div class="form">'+numbers.map(([key,name,value,min,max,step])=>
   '<label>'+name+'<input type="number" id="k-'+key+'" required value="'+value+'" min="'+min+'" max="'+max+'" step="'+step+'"></label>').join('')+
  '<label>启动按键<input id="k-start" placeholder="不模拟按键" maxlength="4" pattern="!?[pP][0-9A-Fa-f][0-7]"></label>'+
  '<label>PAL 缓冲区<select id="k-pal"><option value="0">按工程，缺省 80 × 60</option><option value="80">80 × 60</option><option value="160">160 × 120</option><option value="320">320 × 240</option></select></label></div>'+
  '<p>若程序等待按键，在启动按键中填 !P70 表示低电平按下，P70 表示高电平按下。每次发车会按设定自动按一次。</p>'+
  '<label>观察变量（可选）<input id="k-watch" maxlength="650" placeholder="main.c:state,control.c:error"></label>'+
  '<p>最多 12 个文件作用域的数值变量，可包含 static。仅在编译副本中追加读取代码。试跑后在「诊断」或「波形 → 自选通道」查看。</p>'+
  '<label>仿真可调变量（可选）<textarea id="k-parameters" rows="2" maxlength="1100" placeholder="main.c:cruise_duty,0,6000,50"></textarea></label>'+
  '<p>每行填写 文件名:变量名,最小值,最大值,步长。最多 8 个可写标量，编译后在「在线调参」使用。仅改变仿真进程内存。</p>'+
  '<details><summary>PWM 与方向引脚</summary><p>方向留空自动识别。P64 表示高电平正转，!P64 表示低电平正转，填 off 可忽略方向。</p>'+
  '<div class="keil-pins">'+pins.map(pin=>'<label>PWM '+pin+'<select id="k-pwm-'+pin+'">'+options(roles)+'</select></label>'+
  '<label>方向 '+pin+'<input id="k-dir-'+pin+'" maxlength="4" placeholder="自动" pattern="!?[pP][0-9A-Fa-f][0-7]|off"></label>').join('')+'</div></details>'+
  '<details><summary>ADC 与电磁、光电</summary><div class="keil-adc">'+Array.from({length:32},(_,ch)=>
    '<label>ADC '+ch+'<select id="k-adc-'+ch+'">'+options(adc)+'</select></label>').join('')+'</div></details>'+
  '<div class="keil-actions"><button type="button" id="keil-save-pins">导出接线</button>'+
  '<button type="button" id="keil-read-pins">导入接线</button><input hidden type="file" accept=".json" id="keil-read-file">'+
  '<button type="reset" id="keil-defaults">恢复自动映射</button></div></details>'
}

function readSettings(){
 const settings={pwm:{},dir:{},adc:{},start:$('#k-start').value.toUpperCase(),pal:+$('#k-pal').value}
 settings.watch=$('#k-watch').value.trim()
 settings.parameters=$('#k-parameters').value.trim()
 for(const [key] of numbers)settings[key]=$('#k-'+key).valueAsNumber
 for(const pin of pins){
   settings.pwm[pin]=$('#k-pwm-'+pin).value
   const dir=$('#k-dir-'+pin).value
   settings.dir[pin]=dir==='off'?'off':dir.toUpperCase()||'auto'
 }
 for(let ch=0;ch<32;ch++){
   const v=$('#k-adc-'+ch).value
   if(v!=='auto')settings.adc[ch]=v
 }
 return settings
}
function restore(settings){
 if(!settings)return
 $('#k-start').value=settings.start||''
 $('#k-watch').value=settings.watch||''
 $('#k-parameters').value=settings.parameters||''
 $('#k-pal').value=String(settings.pal)
 for(const [key,,value] of numbers)$('#k-'+key).value=settings[key]??value
 for(const pin of pins){
   $('#k-pwm-'+pin).value=settings.pwm[pin]
   $('#k-dir-'+pin).value=settings.dir[pin]==='auto'?'':settings.dir[pin]
 }
 for(let ch=0;ch<32;ch++)$('#k-adc-'+ch).value=settings.adc[ch]??'auto'
}

function wiring(profile,row){
 if(profile?.schema!=='needle.keil.v1'||!profile.settings)throw Error('请选择工作室导出的 Keil 接线文件。')
 if(row.cpu!==profile.cpu||row.compiler!==profile.compiler)throw Error('接线文件的主控或工具链与当前目标不符。')
 const s=profile.settings
 s.dead??=0
 if(s.watch!=null&&(typeof s.watch!=='string'||s.watch.length>650))throw Error('观察变量设置无效。')
 if(s.parameters!=null&&(typeof s.parameters!=='string'||s.parameters.length>1100))throw Error('调参设置无效。')
 for(const [key,, ,min,max,step] of numbers){
    const n=s[key]
    if(!Number.isFinite(n)||n<min||n>max||Math.abs(n/step-Math.round(n/step))>1e-6)throw Error('接线文件参数超出范围。')
 }
 const pin=v=>typeof v==='string'&&/^!?P[0-9A-F][0-7]$/.test(v)
 if(![0,80,160,320].includes(s.pal)||!(s.start===''||pin(s.start)))throw Error('接线文件中的 PAL 或按键设置无效。')
 for(const p of pins){
   if(typeof s.pwm?.[p]!=='string'||!Object.hasOwn(roles,s.pwm[p]))throw Error('PWM 通道类型无效。')
   if(!['off','auto'].includes(s.dir?.[p])&&!pin(s.dir?.[p]))throw Error('方向引脚无效。')
 }
 if(!s.adc||typeof s.adc!=='object'||Array.isArray(s.adc)||
    Object.entries(s.adc).some(([key,v])=>!/^([0-9]|[12][0-9]|3[01])$/.test(key)||typeof v!=='string'||!Object.hasOwn(adc,v)))throw Error('ADC 通道无效。')
 return s
}

function explain(report){
 const map=report.bindings
 const adcLabels=map.adc.map((name,i)=>name?i+' → '+adc[name]:'').filter(Boolean)
 const pwmLabels=map.pwm.map((role,i)=>role==='auto'?'':pins[i]+' → '+roles[role]).filter(Boolean)
 return '<dl class="kv"><dt>主控</dt><dd>'+esc(report.cpu)+' · '+esc(report.compiler)+'</dd>'+
  '<dt>本次编译</dt><dd>'+report.cache.ms+' ms · 复用 '+report.cache.reused+' / '+report.files+'</dd>'+
  '<dt>编译内容</dt><dd>'+report.files+' 个源文件 · '+report.headers+' 个应用头文件</dd>'+
  '<dt>PAL 缓冲区</dt><dd>'+map.pal.join(' × ')+'</dd>'+
  (report.watch?.length?'<dt>观察变量</dt><dd>'+esc(report.watch.join('、'))+'</dd>':'')+
  (report.parameters?.length?'<dt>可调参数</dt><dd>'+esc(report.parameters.map(k=>k.name).join('、'))+'</dd>':'')+
  '<dt>替换的板级驱动</dt><dd>'+report.drivers+' 个</dd></dl>'+
  '<details><summary>实际映射与编译说明</summary>'+
  (map.start?'<p>启动按键　'+esc(map.start)+'，第 '+map.calibration.PRESS_MS+' ms 按下，持续 '+map.calibration.HOLD_MS+' ms</p>':'')+
  '<p>ADC　'+esc(adcLabels.join('，')||'未连接')+'</p><p>PWM　'+esc(pwmLabels.join('，')||'按初始化频率和通道自动识别')+'</p>'+
  '<p>未指定的 PWM 通道在 40–350 Hz 下按舵机处理，其他频率下 B3 接风机，其余接驱动。</p>'+
  [...report.warnings,...report.diagnostics].map(s=>'<p>'+esc(s)+'</p>').join('')+
  '<p class="mono">源码 SHA-256　'+esc(report.hash)+'</p></details>'
}

export function openKeil(app){
 const state=app.keilState??={project:null,profiles:new Map(),index:0,program:null}
 const body=dialog('导入 Keil 5 工程',
  '<div id="keil-box"><div class="keil-file"><div><b id="keil-name">选择 .uvproj 或 .uvprojx</b>'+
  '<p>保留工程原目录和引用的库。无需安装 Keil，无需改写源码。</p></div>'+
  '<button id="keil-pick" class="strong">选择工程</button></div>'+
  '<p>支持 Ai8051U、STC32G144K246、STC32G12K128、STC32G8K64、STC8H8K64U。按工程配置识别 C51 或 C251。</p>'+
  '<p class="note warn">只导入可信工程。程序在本机运行。使用传感器和仿真时钟，无法直接运行芯片汇编、专用二进制库或烧录文件。</p>'+
  '<form id="keil-form" hidden><label class="field">构建目标<select id="keil-target"></select></label>'+tuning()+'</form>'+
  '<p class="note" id="keil-status" role="status" aria-live="polite">单目标工程选择后自动编译，点击试跑才会执行。</p>'+
  '<div id="keil-report"></div>'+
  '<details id="keil-console" hidden><summary>串口输出</summary>'+
  '<p id="keil-source"></p><pre id="keil-output" tabindex="0"></pre>'+
  '<p>显示本次试跑最近 8 KiB 的文本。重新发车会清空，不连接物理串口。</p></details>'+
  '<div class="toolbar"><label class="check"><input id="keil-check" type="checkbox">仅检查</label>'+
  '<button id="keil-sdk">导出示例 SDK</button><button id="keil-compile" hidden>编译并载入</button>'+
  '<button id="keil-start" class="strong" hidden>开始试跑</button></div></div>')
 const modal=$('#detail'),pick=$('#keil-pick'),form=$('#keil-form'),compile=$('#keil-compile')
 const target=$('#keil-target'),start=$('#keil-start'),check=$('#keil-check'),status=$('#keil-status')
 const report=$('#keil-report')
 const fit=app.lab?.views.get('align')?.mapping()
 if(fit&&Object.keys(fit).length){
   let previous
   $('#k-bench').hidden=false
   set('#k-readings','当前日志拟合建议　'+Object.entries(fit).map(([k,v])=>numbers.find(n=>n[0]===k)[1]+' '+v).join(' · '))
   $('#k-use-fit').onclick=()=>{
     if(!$('#k-revert-fit').disabled&&previous?.target===target.value)return
     previous={target:target.value,values:Object.fromEntries(Object.keys(fit).map(k=>[k,$('#k-'+k).value]))}
     for(const [k,v] of Object.entries(fit))$('#k-'+k).value=v
     $('#k-revert-fit').disabled=false
     if(form.checkValidity())state.profiles.set(state.index,readSettings())
     pending()
   }
   $('#k-revert-fit').onclick=()=>{
     if(previous?.target===target.value){
       for(const [k,v] of Object.entries(previous.values)){
         const field=$('#k-'+k)
         if(field.valueAsNumber===fit[k])field.value=v
       }
       if(form.checkValidity())state.profiles.set(state.index,readSettings())
     }
     $('#k-revert-fit').disabled=true;pending()
   }
   target.addEventListener('change',()=>{$('#k-revert-fit').disabled=true})
 }
 const terminal=$('#keil-console'),output=$('#keil-output')
 function consoleState(){
   terminal.hidden=!app.keilState.program
   terminal.open=false;output.textContent=''
   set('#keil-source',app.keilState.program?.label||'')
 }
 terminal.ontoggle=async()=>{
   if(!terminal.open)return
   try{
     const {text}=await app.api.send('choose',{op:'keil-output'})
     output.textContent=text||'还没有输出。开始试跑后，可在此查看 printf 和串口调试文本。'
     output.scrollTop=output.scrollHeight
   }catch(err){output.textContent=err.message}
 }
 consoleState()
 const message=(s,failed=false)=>{status.textContent=s;status.classList.toggle('error',failed)}
 function pending(){
   start.hidden=true;report.replaceChildren()
   if(!state.project)return
   const row=state.project.targets[state.index]
   compile.disabled=!!row.error
   compile.textContent=check.checked?'检查编译':'编译并载入'
   message(row.error||'选择「'+compile.textContent+'」生成新的仿真程序。',!!row.error)
 }
 function select(){
   state.index=+target.value
   form.reset()
   $('#k-revert-fit').disabled=true
   target.value=String(state.index)
   $('#k-clock').value=state.project.targets[state.index].clock||30000000
   restore(state.profiles.get(state.index))
   pending()
 }
 function show(){
   form.hidden=compile.hidden=false
   set('#keil-name',state.project.label)
   pick.textContent='换工程'
   target.replaceChildren(...state.project.targets.map(t=>new Option(t.name+' · '+(t.cpu?(t.name===t.cpu?'':t.cpu+' / ')+t.compiler:'不支持'),String(t.index))))
   target.value=String(state.index)
   select()
 }
 async function busy(action){
   const controls=$$('input,button,select,textarea',body)
   const cancel=e=>e.preventDefault()
   const before=controls.map(el=>el.disabled)
   modal.addEventListener('cancel',cancel)
   $('#dismiss').disabled=true
   controls.forEach(el=>el.disabled=true)
   status.classList.add('working')
   try{await app.exclusive(action)}
   catch(e){
     message(e.message,true)
     if(e.issues?.length)report.replaceChildren(...Array.from($('#build-issues').children,n=>n.cloneNode(true)))
     status.scrollIntoView({block:'nearest'})
   }
   finally{
     controls.forEach((el,i)=>el.disabled=before[i])
     if(state.project)compile.disabled=!!state.project.targets[state.index].error
     modal.removeEventListener('cancel',cancel)
     $('#dismiss').disabled=false
     status.classList.remove('working')
   }
 }
 async function build(){
   pending()
   const settings=readSettings()
   state.profiles.set(state.index,settings)
   message('正在临时目录编译并链接。首次使用需要展开内置工具链…')
   const controller=await app.workspace.compile(state,state.project.targets[state.index],settings,check.checked)
   report.innerHTML=explain(controller.keil)
   if(check.checked){message('编译通过，当前控制器保持不变。');return}
   consoleState()
   start.hidden=false
   message('已载入。确认视觉组件与实车一致后即可试跑。')
 }
 pick.onclick=safe(()=>busy(async()=>{
    message('等待选择本机工程…')
    state.project=await app.api.choose('keil-open')
    state.index=Math.max(0,state.project.targets.findIndex(t=>!t.error))
    state.profiles.clear()
    const recalled=app.workspace.recall(state,wiring)
    show()
    if(recalled)message('已恢复上次成功载入的目标和接线。请核对后编译。')
    if(state.project.targets.length===1&&!state.project.targets[0].error)await build()
 }))
 target.onchange=select
 form.onsubmit=e=>e.preventDefault()
 $('#keil-defaults').onclick=e=>{
    e.preventDefault();state.profiles.delete(state.index);select()
 }
 function valid(){
    const field=$('input:invalid',form)
    if(!field)return true
    for(let node=field.parentNode;node!==form;node=node.parentNode)if(node.tagName==='DETAILS')node.open=true
    field.reportValidity()
    return false
 }
 $('#keil-save-pins').onclick=()=>{
   const {cpu,compiler,error}=state.project.targets[state.index]
   if(error||!valid())return
   saveJson('Keil-'+cpu+'-'+compiler+'.json',{schema:'needle.keil.v1',cpu,compiler,settings:readSettings()})
 }
 $('#keil-read-pins').onclick=()=>$('#keil-read-file').click()
 $('#keil-read-file').onchange=async e=>{
   const file=e.target.files[0],project=state.project,index=state.index
   e.target.value=''
   if(!file)return
   try{
     if(file.size>8192)throw Error('接线文件超过 8 KiB。')
     const settings=wiring(JSON.parse(await file.text()),project.targets[index])
     if(!body.contains(form)||project!==state.project||index!==state.index)return
     restore(settings);$('#k-revert-fit').disabled=true;state.profiles.set(index,readSettings());pending()
     message('已读入接线。重新编译后生效。')
   }catch(err){message('无法导入接线。'+err.message,true)}
 }
 form.oninput=e=>{
   if(e.target===target||e.target.type==='file')return
   if(form.checkValidity())state.profiles.set(state.index,readSettings())
   pending()
 }
 check.onchange=pending
 compile.onclick=safe(()=>{
    if(!valid())return
    return busy(build)
 })
 $('#keil-sdk').onclick=safe(()=>app.api.export('sdk'))
 start.onclick=safe(async()=>{closeDialog();await app.toggle()})
 if(state.project)show()
}
