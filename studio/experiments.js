import {$,esc,set,num,safe,download,saveJson} from './common.js'
import {compareRuns,outputCSV} from './evidence.js'

const names=['目标速度 m/s','目标转向 °','风机 %']
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms))
const short=v=>v?.slice(0,10)||'—'
function bytes64(data){
 if(data.toBase64)return data.toBase64()
 let raw=''
 for(let i=0;i<data.length;i+=16384)raw+=String.fromCharCode(...data.subarray(i,i+16384))
 return btoa(raw)
}
function hash(v){return short(v?.hash)}
export class Experiments{
 constructor(lab){
   this.lab=lab;this.versions=[];this.pinned=[]
   this.send=(op,data={})=>lab.app.api.send('reinject',{op,...data})
   $('#lab-compare').innerHTML=
    '<div class="lab-row lab-subhead"><strong>同一份输入 · 控制器对比</strong><button id="x-refresh">刷新版本</button><button id="x-build">Keil 工程</button></div>'+
    ['a','b'].map((k,i)=>'<div class="lab-row x-program"><strong class="x-'+k+'">'+k.toUpperCase()+'</strong><select aria-label="控制器 '+k.toUpperCase()+'" id="x-'+k+'"></select><button id="x-load-'+k+'">载入 '+k.toUpperCase()+' 试跑</button></div>').join('')+
    '<details><summary>源文件摘要、硬件映射与构建参数</summary><pre id="x-settings"></pre></details>'+
    '<div class="lab-row"><label>起点 ms <input type="number" id="x-start" step="any" value="0" required></label>'+
    '<label>区间 ms <input type="number" min="5" max="60000" step="5" id="x-span" value="5000" required></label>'+
    '<label>数值保持 ms <input type="number" min="5" max="500" step="1" id="x-hold" value="50" required></label>'+
    '<button id="x-cursor">从游标开始</button><button id="x-from">从首帧开始</button></div>'+
    '<div class="lab-note" id="x-input"></div>'+
    '<div class="lab-row"><button class="lab-action" id="x-run">开始回灌</button><button id="x-abort" disabled>取消</button><span id="x-state" role="status"></span></div>'+
    '<div id="x-result" hidden><div class="lab-row"><select id="x-axis" aria-label="比较通道">'+names.map((n,i)=>'<option value="'+(i+1)+'">'+n+'</option>').join('')+'</select>'+
    '<button id="x-first">首个差异</button><button id="x-locate">定位原始波形</button><button id="x-export">导出 CSV</button><button id="x-back">返回版本选择 ↑</button></div>'+
    '<div id="x-legend" class="lab-row"></div><canvas id="x-plot" aria-label="回灌结果，点击选取时间" width="730" height="180"></canvas>'+
    '<input type="range" id="x-index" aria-label="回灌游标" min="0" max="1" step="1" value="0"><div class="lab-note" id="x-diff"></div>'+
    '<details open><summary>输入质量与缺失通道</summary><div class="lab-note" id="x-quality"></div></details></div>'+
    '<details id="x-closed"><summary>闭环试跑快照 · 对比实际过门与成绩</summary><div class="lab-row"><button id="x-pin">记录本轮</button><button id="x-clear">清空</button><button id="x-save">导出快照</button></div><div id="x-scores"></div></details>'+
    '<p>仅在本次会话保留最近 6 个不同的已编译版本。只运行你信任的本地代码。回灌会重新执行选定的程序，每 5 ms 输入截至该时刻的传感器数据。无赛道坐标，不连接车辆。输出差异不能预测圈速，请分别载入版本，在同一场地与种子下闭环试跑。</p>'
   $('#x-refresh').onclick=safe(()=>this.refresh())
   $('#x-back').onclick=()=>{$('#lab-main').scrollTop=0}
   $('#x-build').onclick=()=>$('#work-project').click()
   $('#x-cursor').onclick=()=>{if(lab.row)$('#x-start').value=lab.row.t;this.render(lab.trace)}
   $('#x-from').onclick=()=>{this.range(lab.trace);this.render(lab.trace)}
   for(const k of ['a','b']){
     $('#x-'+k).onchange=()=>this.controls()
     $('#x-load-'+k).onclick=safe(()=>this.load(k))
   }
   for(const id of ['#x-start','#x-span','#x-hold'])$(id).onchange=()=>this.render(lab.trace)
   $('#x-run').onclick=safe(()=>this.run())
   $('#x-abort').onclick=safe(()=>this.cancel())
   $('#x-axis').onchange=$('#x-index').oninput=()=>this.plot()
   $('#x-plot').onpointerdown=e=>{
     const rect=e.currentTarget.getBoundingClientRect()
     const p=(e.clientX-rect.left-56)/Math.max(1,rect.width-72)
     $('#x-index').value=Math.round(Math.max(0,Math.min(1,p))*Number($('#x-index').max))
     this.plot()
   }
   $('#x-first').onclick=()=>{$('#x-index').value=this.stats.first??0;this.plot()}
   $('#x-export').onclick=()=>download('回灌指令-'+hash(this.result.runs[0])+'.csv',outputCSV(this.result.runs),'text/csv')
   $('#x-locate').onclick=safe(()=>{
     if(this.source!==lab.sim&&this.source!==lab.file)throw Error('原始数据已替换')
     const t=this.result.meta.first+Number($('#x-index').value)*5
     if(t<this.source.rows[0]?.t){lab.message('原始波形已移出缓存');return}
     lab.select(this.source===lab.sim?'sim':'file')
     lab.diagnostics.goto(t,['left','right','diff','gz','steer','speed','target'])
   })
   $('#x-pin').onclick=safe(()=>this.pin())
   $('#x-clear').onclick=()=>{this.pinned=[];this.scores()}
   $('#x-save').onclick=()=>saveJson('闭环试跑对比.json',this.pinned)
   this.scores();this.controls()
 }
 range(t){
   const first=Math.min(t.rows[0]?.t??Infinity,t.images[0]?.t??Infinity)
   $('#x-start').value=Number.isFinite(first)?first:0
 }
 open(){this.refresh().catch(e=>set('#x-state',e.message))}
 leave(){if(this.busy)this.cancel().catch(()=>{})}
 async refresh(){
   if(this.busy)return
   const {items}=await this.send('versions')
   const fresh=this.versions[0]?.build!==items[0]?.build
   this.versions=items
   for(const k of ['a','b']){
     const el=$('#x-'+k),old=el.value
     el.replaceChildren()
     if(k==='b'||!items.length)el.add(new Option(k==='b'?'仅运行 A':'请在 Keil 工程中编译并载入',''))
     items.forEach((v,i)=>el.add(new Option((i===0?'最新 · ':'')+hash(v)+' · '+v.cpu+' · '+v.label,v.build)))
     if(!fresh&&items.some(v=>old===v.build))el.value=old
     else el.value=(k==='a'?items[0]:items[1])?.build||''
   }
   this.controls()
 }
 get chosen(){return ['a','b'].map(k=>this.versions.find(v=>v.build===$('#x-'+k).value))}
 controls(){
   const [a,b]=this.chosen
   for(const id of ['#x-refresh','#x-a','#x-b','#x-start','#x-span','#x-cursor','#x-from','#x-hold','#x-build'])$(id).disabled=!!this.busy
   $('#x-load-a').disabled=!!this.busy||!a;$('#x-load-b').disabled=!!this.busy||!b
   $('#x-run').disabled=!!this.busy||!a||a===b
   $('#x-abort').disabled=!this.busy
   set('#x-settings',[a,b].filter(Boolean).map((v,i)=>(i?'B':'A')+' · '+v.compiler+' · 源码 '+v.source+'\n'+JSON.stringify({bindings:v.bindings,settings:v.settings},null,2)).join('\n')||'暂无会话版本。')
   if(!this.busy&&(!a||a===b))set('#x-state',a?'请选择不同的版本。':'请先编译并载入一个可信工程。')
   else if(!this.busy&&!this.result)set('#x-state',b?'两版独立启动，输入逐字节相同。':'已选择单版本回灌。')
 }
 async load(k){
   const app=this.lab.app
   if(app.running||app.replay||app.busy||this.busy)throw Error('请先暂停试跑或退出回放')
   const build=$('#x-'+k).value
   await app.exclusive(async()=>{
     if(app.loaded)await app.release(false)
     const {controller}=await this.send('load-build',{build})
     app.useProgram(controller)
     const s=app.keilState??={}
     s.program=controller;s.loadedTarget=null
     app.workspace.serial='';app.workspace.drawText();app.workspace.refresh()
   })
   set('#x-state','已载入 '+k.toUpperCase()+' · '+short(app.keilState.program.versionHash)+'，点击试跑从起点开始。')
 }
 render(trace){
   if(this.trace!==trace){this.trace=trace;this.range(trace)}
   const min=$('#x-start').valueAsNumber,max=min+$('#x-span').valueAsNumber
   let n=0,pics=0,preview=0
   for(const r of trace.rows)if(r.t>=min&&r.t<=max)n++
   for(const p of trace.images)if(p.t>=min&&p.t<=max){pics++;if(p.tiny)preview++}
   set('#x-input',trace.label+' · 区间内 '+n+' 行 · '+pics+' 帧图像'+(preview?'（含 '+preview+' 帧缩略图）':'')+(trace.inferred?' · 时间根据采样周期推算':''))
   if(this.result&&!this.busy&&this.lastWidth!==$('#x-plot').clientWidth)this.plot()
 }
 async cancel(){
   if(!this.busy)return
   this.cancelled=true
   set('#x-state','正在取消…')
   await this.send('abort')
 }
 async run(){
   const app=this.lab.app
   if(app.running||app.busy||this.busy)throw Error('请先暂停试跑，再开始离线回灌')
   if(!['#x-start','#x-span','#x-hold'].every(id=>$(id).reportValidity()))return
   const trace=this.lab.trace
   const a=$('#x-start').valueAsNumber,b=a+$('#x-span').valueAsNumber
   const rows=trace.rows.filter(r=>r.t>=a&&r.t<=b)
   const pics=trace.images.filter(r=>r.t>=a&&r.t<=b)
   if(!rows.length&&!pics.length)throw Error('该时间段没有数据')
   if(rows.length>30000)throw Error('区间内超过 3 万行，请缩短区间')
   const builds=this.chosen.filter(Boolean).map(v=>v.build)
   if(!builds.length||builds[0]===builds[1])return
   this.cancelled=false;this.busy=true;this.controls()
   const check=()=>{if(this.cancelled)throw Error('已取消回灌')}
   try{
     set('#x-state','正在准备传感器输入…')
     const {token}=await this.send('begin')
     const send=async(rows,images)=>{check();await this.send('append',{token,rows,images})}
     for(let i=0;i<rows.length;i+=200)await send(rows.slice(i,i+200),[])
     let batch=[],size=0
     for(const {t,w,h,gray} of pics){
       if(batch.length>=120||size+gray.length>200000){await send([],batch);batch=[];size=0}
       batch.push({t,w,h,gray:bytes64(gray)});size+=gray.length
     }
     if(batch.length)await send([],batch)
     check()
     await this.send('launch',{token,builds,hold:$('#x-hold').valueAsNumber})
     for(;;){
       await pause(150)
       const {busy,progress,result}=await this.send('poll')
       if(busy){set('#x-state',this.cancelled?'正在取消…':progress);continue}
       check()
       if(!result||result.problem)throw Error(result?.problem||'未收到回灌结果')
       this.source=trace;this.result=result;this.stats=compareRuns(result.runs)
       const {meta:m}=result
       $('#x-result').hidden=false
       $('#x-first').disabled=this.stats.first===null
       $('#x-index').max=m.ticks-1;$('#x-index').value=this.stats.first??0
       const preview=pics.filter(p=>p.tiny).length
       set('#x-quality',trace.label+' · '+m.ticks+' 步 · 输入 '+short(m.sha256)+' · '+m.pictures+' 帧'+(preview?'（含 '+preview+' 帧缩略图）':'')+
        '\n数值保持上限 '+m.hold+' ms · 保持 '+m.held+' 步 · 合并 '+m.coalesced+' 行 · 未采入 '+m.skippedImages+' 帧 · 无观测 '+m.empty+' 步 · 脉冲重置 '+m.resets+
        '\n已用 '+(m.inputs.join('、')||'仅图像')+' · 缺少 '+(m.missing.join('、')||'无')+'。板级适配器可能把缺失轴读作零。')
       set('#x-state',result.runs.length===1?'单版回灌完成':this.stats.first===null?'两版输出相同（容差 10⁻⁶）':'首次差异在 '+this.stats.first*5+' ms')
       this.plot()
       const main=$('#lab-main'),resultBox=$('#x-result')
       main.scrollTop+=resultBox.getBoundingClientRect().top-main.getBoundingClientRect().top-46
       break
     }
   }catch(e){set('#x-state',e.message);if(!this.cancelled)await this.send('abort').catch(()=>{})}
   finally{this.busy=false;this.controls()}
 }
 plot(){
   if(!this.result)return
   const runs=this.result.runs,k=Number($('#x-axis').value),index=Number($('#x-index').value)
   const q=this.stats.cols[k-1],n=runs[0].values.length,point=runs[0].values[index][0]
   const cv=$('#x-plot'),w=this.lastWidth=cv.clientWidth,h=170,d=Math.min(2,devicePixelRatio||1)
   if(!w)return
   cv.width=w*d;cv.height=h*d
   const ctx=cv.getContext('2d');ctx.scale(d,d)
   const x=i=>56+(w-72)*i/Math.max(1,n-1),y=v=>q.max===q.min?74:14+120*(q.max-v)/(q.max-q.min)
   ctx.font='11px Consolas, monospace';ctx.fillStyle='#b8cbdb'
   for(let j=0;j<=4;j++){
     const v=q.min+(q.max-q.min)*j/4
     ctx.fillStyle='#314555';ctx.fillRect(56,y(v),w-72,1)
     ctx.fillStyle='#b8cbdb';ctx.fillText(num(v,2),5,y(v)+4)
     if(q.min===q.max)break
   }
   ctx.fillText('0 ms',55,158);ctx.textAlign='right';ctx.fillText((n-1)*5+' ms',w-16,158)
   const colors=['#68e7c7','#ffc06b']
   runs.forEach((r,i)=>{
     ctx.strokeStyle=colors[i];ctx.lineWidth=i?1.8:2.4;ctx.setLineDash(i?[6,4]:[])
     ctx.beginPath()
     r.values.forEach((v,j)=>ctx.lineTo(x(j),y(v[k])));ctx.stroke()
     ctx.fillStyle=colors[i];ctx.fillRect(x(index)-2.5,y(r.values[index][k])-2.5,5,5)
   })
   ctx.fillStyle='#e6eff4';ctx.fillRect(x(index),4,1,139)
   $('#x-legend').innerHTML='<time>+'+point+' ms</time>'+runs.map((r,i)=>'<b class="x-'+(i?'b':'a')+'">'+(i?'B 虚线':'A 实线')+' · '+hash(r)+'　'+num(r.values[index][k],3)+'</b>').join('')
   set('#x-diff',runs.length===2?'当前 B − A　'+num(runs[1].values[index][k]-runs[0].values[index][k],4)+'　峰值绝对差 '+num(q.peak,4)+' @ '+q.peakTime+' ms　均方根差 '+num(q.rms,4):'范围 '+num(q.min,3)+' ～ '+num(q.max,3))
 }
 pin(){
   const app=this.lab.app,f=app.frame
   if(!app.loaded||app.replay||!f?.tick||app.running)throw Error('请暂停本轮闭环试跑，或在完赛后记录')
   const race=f.race,k=app.controller==='local-native'?app.keilState?.program:null
   const elapsed=((race.stopTick>=0?race.stopTick:f.tick)-Math.max(0,race.startTick??0))*.005
   const {mode,...config}=app.cfg
   this.pinned.unshift({controller:k?.versionHash||app.controller,step:f.tick,seconds:elapsed,score:race.finish==='complete'?elapsed+race.penalty:null,
     gates:race.completed,total:race.total,penalty:race.penalty,contacts:race.gateContacts,finish:race.finish,config:structuredClone(config)})
   this.pinned.length=Math.min(this.pinned.length,6);this.scores()
 }
 scores(){
   const box=$('#x-scores')
   $('#x-save').disabled=$('#x-clear').disabled=!this.pinned.length
   box.innerHTML=this.pinned.map((r,i)=>'<p><b>'+esc(short(r.controller))+'</b>　'+r.gates+'/'+r.total+' 门 · '+num(r.seconds,3)+' s · 罚 '+r.penalty+' s · 触门 '+r.contacts+' 次 · '+(r.score===null?'无完赛成绩':'成绩 '+num(r.score,3)+' s')+
     (i&&JSON.stringify(r.config)!==JSON.stringify(this.pinned[0].config)?' <span class="alert">场地或配置不同</span>':'')+'</p>').join('')||'<p>暂无快照。分别载入 A 和 B 后记录，最多保留 6 轮。</p>'
 }
}
