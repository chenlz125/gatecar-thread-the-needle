import {$,esc,num,set,saveJson,download} from './common.js'
import {align,alignedCSV,suggest,timing,benchFit,benchExample,benchHeader} from './metrics.js'
import {inspect} from './evidence.js'
const labels={loop_us:'车端循环',isr_us:'中断',host_us:'电脑端控制器'}
const defaults={left:100,right:100,mag_coilQ:100,gz:8,gx:8,gy:8,speed:.1,target:.1,steer:2,servo:2,fan:3,force:.1,tof:15,battery:.15}
const known={left:'左电磁 ADC',right:'右电磁 ADC',mag_coilQ:'正交电磁 ADC',gz:'角速度 Z °/s',speed:'车速 m/s',target:'目标速度 m/s',steer:'转向指令 °',servo:'反馈舵角 °',fan:'风机 %',force:'下压力 N',tof:'ToF mm',diff:'电磁差比'}
const metric=(label,value)=>'<div><small>'+esc(label)+'</small><b>'+esc(value)+'</b></div>'
const note=(message,alert=false)=>{set('#a-note',message);$('#a-note').classList.toggle('alert',alert)}
function summary(t,title){
 if(!t?.n)return '<p>'+title+'无可用采样。</p>'
 let desc=title+' · '+t.n+' 点 · 序号缺 '+t.dropped
 if(t.estimated)desc+=' · 周期按设置推算，不能测抖动'
 else if(t.period!=null)desc+=' · 周期中位 '+num(t.period,3)+' ms · 抖动 P95 '+num(t.jitter95,3)+' ms · 长间隔 '+t.long
 return '<p>'+desc+'</p>'+Object.entries(t.costs).map(([k,s])=>'<div class="a-budget">'+
   '<strong>'+labels[k]+'</strong><span>P50 '+num(s.p50,1)+'　P95 '+num(s.p95,1)+'　P99 '+num(s.p99,1)+'　最大 '+num(s.max,1)+' μs</span>'+
   '<span class="'+(s.over?'alert':'')+'">超预算 '+s.over+' / '+s.count+'　均值占比 '+num(s.meanUtil,1)+'%</span>'+
   (s.first!=null?'<button data-k="'+k+'" data-t="'+s.first+'">首次超时 ›</button>':'')+'</div>').join('')
}
export class Alignment{
 constructor(lab){
   this.lab=lab;this.noClock=this.ownSource=true
   $('#lab-align').innerHTML=
    '<div class="lab-row lab-subhead"><strong>仿真与日志对齐</strong><span id="a-sources"></span><button id="a-reload">刷新数据</button><button id="a-report">导出诊断报告</button></div>'+
    '<div class="lab-row"><select id="a-key" aria-label="同名观测通道"></select>'+
    '<label>时差 ms<input type="number" required id="a-offset" value="0" min="-3600000" max="3600000" step="any"></label>'+
    '<button id="a-auto">估计时差</button><label>容差 ms<input type="number" required id="a-tolerance" min="0" max="500" value="5" step="any"></label></div>'+
    '<div class="lab-row"><label>绝对误差 &gt;<input type="number" required min="0" step="any" value="100" id="a-limit"></label>'+
    '<label>连续点数<input type="number" required min="1" max="1000" value="3" id="a-hold"></label>'+
    '<button class="lab-action" id="a-compare">比较</button><button id="a-export" disabled>配对 CSV</button></div>'+
    '<div id="a-note" class="lab-note" role="status"></div>'+
    '<div id="a-result" hidden><div id="a-cards" class="a-cards"></div>'+
    '<div class="lab-row"><b class="x-a">仿真</b><b class="x-b">日志</b><span id="a-read"></span><button id="a-first">首个持续偏差</button><button id="a-peak">最大偏差</button></div>'+
    '<canvas id="a-plot" width="750" height="165" aria-label="仿真与日志的同量程比较，点击移动游标"></canvas>'+
    '<div class="lab-row"><button id="a-show-sim">看仿真波形</button><button id="a-show-log">看日志波形</button><span id="a-miss"></span></div></div>'+
    '<details open id="a-timing"><summary>采样抖动与运行耗时</summary><div class="lab-row"><label>预算 μs<input type="number" id="a-budget" value="5000" min="1" max="10000000" required></label><button id="a-analyze">重新统计</button></div>'+
    '<div id="a-time"></div><p>周期按时间戳间隔统计。长间隔超过中位周期的 1.5 倍。主机耗时含进程通信，车端耗时需要日志提供 loop_us 或 isr_us。两者分开计算。</p></details>'+
    '<details id="a-bench"><summary>台架拟合 · 舵机、电机与风机</summary><div class="lab-row"><button id="a-template">空白模板</button><button id="a-example">下载合成样例</button>'+
    '<button id="a-fit" class="lab-action">拟合已载入日志</button><button id="a-keil" disabled>打开 Keil 设置</button><button id="a-fit-save" disabled>导出拟合</button></div>'+
    '<div id="a-fit-note" class="lab-note"></div><p>在「实车」页导入各稳态档的记录，每档至少 3 行。servo_us 与 servo_deg 为脉宽和实测舵角，motor_pct 与 speed_m_s 为电机占空比和速度，fan_pct 与 force 为风机占空比与扣除自重后的增量力 N。此处只提供建议，不能用作实测验收。</p></details>'+
    '<details><summary>时间对齐方法与使用限制</summary><p>偏移是日志相对时间减去仿真相对时间。估计会在 ±500 ms 范围搜索最高相关性。优先选有明显变化的相同物理量，周期性信号、符号反向或时钟漂移时请分段手动核对。容差内就近配对且不复用点。比较使用点击当时的缓存，继续运行或接收后请刷新。</p></details>'
   $('#a-reload').onclick=()=>this.open(true)
   $('#a-report').onclick=()=>this.guard(()=>this.report())
   $('#a-key').onchange=()=>{this.clear();this.threshold()}
   for(const k of ['offset','limit','hold','tolerance'])$('#a-'+k).oninput=()=>this.clear()
   $('#a-auto').onclick=()=>this.guard(()=>this.estimate())
   $('#a-compare').onclick=()=>this.guard(()=>this.compare())
   $('#a-export').onclick=()=>download('配对-'+this.result.k+'.csv',alignedCSV(this.result),'text/csv')
   $('#a-first').onclick=()=>this.plot(this.result.stats.first)
   $('#a-peak').onclick=()=>this.plot(this.result.stats.peakAt)
   $('#a-plot').onpointerdown=e=>{
     if(!this.result)return
     const box=e.currentTarget.getBoundingClientRect(),x=Math.max(0,Math.min(1,(e.clientX-box.left-54)/Math.max(1,box.width-65)))
     const p=this.result.pairs,t=p[0].t+x*(p.at(-1).t-p[0].t)
     let i=0
     while(i+1<p.length&&Math.abs(p[i+1].t-t)<Math.abs(p[i].t-t))i++
     this.plot(i)
   }
   $('#a-show-sim').onclick=()=>this.seek('sim')
   $('#a-show-log').onclick=()=>this.seek('file')
   $('#a-analyze').onclick=()=>this.guard(()=>this.stats())
   $('#a-fit').onclick=()=>this.guard(()=>this.bench())
   $('#a-template').onclick=()=>download('稳态台架模板.csv',benchHeader+'\r\n','text/csv')
   $('#a-example').onclick=()=>{
     download('合成样例-稳态台架.csv',benchExample(),'text/csv')
     note('从「实车 → 导入日志」打开下载的合成样例，再回到这里点「拟合已载入日志」。')
   }
   $('#a-keil').onclick=()=>$('#work-project').click()
   $('#a-fit-save').onclick=()=>saveJson('台架拟合建议.json',this.fit)
 }
 guard(fn){try{fn()}catch(e){note(e.message,true)}}
 clear(){this.result=null;$('#a-result').hidden=true;$('#a-export').disabled=true}
 threshold(){$('#a-limit').value=defaults[$('#a-key').value]??1}
 open(refresh=false){
   const {sim,file}=this.lab
   if(!refresh&&this.result&&this.sim===sim&&this.file===file){
     this.plot(this.index)
     return
   }
   this.sim=sim;this.file=file
   this.clear()
   const el=$('#a-key'),old=el.value
   const keys=file?[...sim.keys].filter(k=>file.keys.has(k)&&!['t','ms','tick','seq','host_us'].includes(k)):[]
   el.replaceChildren(...keys.map(k=>new Option(known[k]||k,k)))
   if(keys.includes(old))el.value=old
   else this.threshold()
   for(const k of ['auto','compare','key'])$('#a-'+k).disabled=!keys.length
   set('#a-sources','仿真 '+sim.rows.length+' 点 · '+(file?file.label+' '+file.rows.length+' 点':'未载入日志'))
   note(keys.length?'偏移 = 日志相对时间 − 仿真相对时间。请先核对单位、方向和事件起点。':'先试跑并在「实车」页导入同名通道日志。也可以单独查看采样统计。')
   $('#a-fit').disabled=!file?.rows.length
   if(this.fitSource!==file){this.fit=null;set('#a-fit-note','还没有这份日志的拟合结果。')}
   $('#a-keil').disabled=!this.mapping();$('#a-fit-save').disabled=!this.fit
   this.guard(()=>this.stats())
 }
 options(){
   const num=id=>{const e=$('#a-'+id);if(!e.reportValidity())throw Error('请核对输入的数字');return e.valueAsNumber}
   return {offset:num('offset'),tolerance:num('tolerance'),threshold:num('limit'),hold:num('hold')}
 }
 estimate(){
   this.clear()
   const result=suggest(this.sim,this.file,$('#a-key').value)
   $('#a-offset').value=result.offset
   note('候选时差 '+result.offset+' ms · r = '+num(result.r,3)+' · 步距 '+result.step+' ms'+
     (result.ambiguous?' · 有多个相近峰值，请手动核对':' · 确认后点击比较'),result.ambiguous)
 }
 compare(){
   this.clear()
   const k=$('#a-key').value
   const result=this.result=align(this.sim,this.file,k,this.options())
   const s=result.stats
   this.versions=[this.sim.version,this.file.version]
   $('#a-result').hidden=false;$('#a-export').disabled=false
   $('#a-cards').innerHTML=[['配对',s.n],['平均偏差',num(s.bias,3)],['平均绝对误差',num(s.mae,3)],['均方根误差',num(s.rms,3)],['峰值',num(s.peak,3)]].map(a=>metric(...a)).join('')
   $('#a-first').disabled=s.first===null
   note((known[k]||k)+' · '+(s.first===null?'未发现持续超阈值段':'首次持续偏差位于仿真 '+num(result.pairs[s.first].t,2)+' ms')+' · 误差为日志减仿真')
   set('#a-miss','未配对 '+s.unusedRef+' / '+s.unusedObs+' 点 · 最大时差残差 '+num(s.maxGap,2)+' ms')
   this.plot(s.first??s.peakAt)
 }
 plot(i){
   this.index=i
   const {pairs}=this.result,p=pairs[i]
   set('#a-read','仿真 '+num(p.t,2)+' ms　'+num(p.reference,3)+' / 日志 '+num(p.observedTime,2)+' ms　'+num(p.observed,3)+' · 差 '+num(p.error,3))
   const cv=$('#a-plot'),w=this.width=cv.clientWidth,h=165,d=Math.min(2,devicePixelRatio||1)
   if(!w)return
   cv.width=w*d;cv.height=h*d
   const c=cv.getContext('2d');c.scale(d,d)
   let lo=Infinity,hi=-Infinity
   for(const r of pairs){lo=Math.min(lo,r.reference,r.observed);hi=Math.max(hi,r.reference,r.observed)}
   if(lo===hi){lo-=1;hi+=1}
   const x=t=>54+(w-65)*(t-pairs[0].t)/Math.max(1e-9,pairs.at(-1).t-pairs[0].t)
   const y=v=>13+119*(hi-v)/(hi-lo)
   c.font='11px Consolas,monospace'
   for(let j=0;j<5;j++){
     const v=lo+(hi-lo)*j/4
     c.fillStyle='#324a59';c.fillRect(54,y(v),w-65,1)
     c.fillStyle='#b6cadb';c.fillText(num(v,1),3,y(v)+4)
   }
   c.fillText(num(pairs[0].t/1000,3)+' s',54,155);c.textAlign='right';c.fillText(num(pairs.at(-1).t/1000,3)+' s',w-12,155)
   for(const key of ['reference','observed']){
     c.strokeStyle=key==='reference'?'#68e7c7':'#ffc06b';c.lineWidth=1.8
     if(key==='observed')c.setLineDash([7,3])
     c.beginPath()
     const spacing=(pairs.at(-1).t-pairs[0].t)/Math.max(1,pairs.length-1)
     let previous=null
     for(const r of pairs){
       if(!previous||r.t-previous.t>spacing*2.4)c.moveTo(x(r.t),y(r[key]))
       else c.lineTo(x(r.t),y(r[key]))
       previous=r
     }
     c.stroke()
     c.fillStyle=c.strokeStyle;c.fillRect(x(p.t)-3,y(p[key])-3,6,6)
   }
   c.fillStyle='#fff';c.fillRect(x(p.t),6,1,133)
 }
 jump(source,t,k){
   const trace=source==='sim'?this.sim:this.file
   if(!trace?.rows.length||t<trace.rows[0].t||t>trace.rows.at(-1).t){note('该采样点已不在缓存内',true);return}
   this.lab.select(source);this.lab.diagnostics.goto(t,[...new Set([k,'speed','steer','left','right','gz'])])
 }
 seek(source){
   const r=this.result.pairs[this.index]
   this.jump(source,source==='sim'?r.t:r.observedTime,this.result.k)
 }
 stats(){
   const el=$('#a-budget')
   if(!el.reportValidity())throw Error('请核对预算')
   this.timings={}
   const root=$('#a-time');root.replaceChildren()
   for(const [t,key] of [[this.sim,'sim'],[this.file,'file']]){
     if(!t)continue
     const report=this.timings[key]=timing(t,el.valueAsNumber)
     const div=document.createElement('div')
     div.innerHTML=summary(report,esc(t.label))
     for(const b of div.querySelectorAll('button'))b.onclick=()=>this.jump(key,Number(b.dataset.t),b.dataset.k)
     root.append(div)
   }
 }
 bench(){
   if(!this.file?.rows.length)throw Error('请先载入台架日志')
   this.fitSource=this.file
   const v=this.fit={label:this.file.label,origin:this.file.origin,version:this.file.version,...benchFit(this.file)}
   const lines=[this.file.label+' · 拟合建议，待独立复验']
   if(v.steering)lines.push('舵机中位 '+num(v.steering.center,1)+' μs · 增益 '+num(v.steering.k,4)+' °/μs · RMS '+num(v.steering.rms,3)+'°')
   if(v.motor)lines.push('电机死区 '+num(v.motor.dead,2)+'% · 满占空比车速 '+num(v.motor.top,2)+' m/s · RMS '+num(v.motor.rms,3)+' m/s')
   if(v.fan)lines.push('当前间隙下等效满档力 '+num(v.fan.effective,2)+' N。需结合网格漏气与离地间隙，在调校页独立复验。')
   set('#a-fit-note',[...lines,...v.warnings].join('\n'))
   $('#a-keil').disabled=!this.mapping();$('#a-fit-save').disabled=false
 }
 mapping(){
   if(!this.fit||this.fitSource!==this.lab.file||!Object.keys(this.fit.mapping).length)return null
   return this.fit.mapping
 }
 render(){
   if(this.sim!==this.lab.sim||this.file!==this.lab.file){this.open();return}
   if(this.result&&(this.sim.version!==this.versions[0]||this.file.version!==this.versions[1])){
     set('#a-sources','正在查看比较时的快照 · 数据已更新，点击刷新重新选择')
   }
   if(this.result&&$('#a-plot').clientWidth!==this.width)this.plot(this.index)
 }
 report(){
   this.stats()
   const traces=[this.sim,this.file].filter(Boolean)
   let pair=null
   if(this.result){
     const {pairs,...config}=this.result
     const s=config.stats
     pair={...config,versions:this.versions,first:pairs[s.first]??null,peak:pairs[s.peakAt]}
   }
   saveJson('工作室-联合诊断.json',{schema:'needle.diagnosis.v1',exported:new Date().toISOString(),
     logSource:this.file?.origin??'none',controller:this.lab.app.controller,sourceHash:this.lab.app.keilState?.program?.versionHash,
     timing:this.timings,comparison:pair,bench:this.fit,changes:this.lab.tune.history,
     sources:traces.map(t=>({label:t.label,version:t.version,count:t.rows.length,trimmed:t.trimmed,discardedImages:t.discarded,
       inferred:t.inferred,events:inspect(t,this.lab.diagnostics.rules,Number($('#scope-adc').value))}))})
 }
}
