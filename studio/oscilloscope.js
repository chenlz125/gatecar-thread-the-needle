import {$,$$,set,num,esc,download} from './common.js'
import {magnetic,diagnose,nearest,toCSV} from './signals.js'

const definitions={
 pidP:'比例项 °',pidI:'积分项 °',pidD:'微分项 °',host_us:'主机计算 μs',loop_us:'车端循环 μs',isr_us:'中断耗时 μs',
 left:'左 ADC',right:'右 ADC',filterL:'滤波 L',filterR:'滤波 R',diff:'电磁差比',magAngle:'参考角 °',steer:'目标转向 °',servo:'舵角 °',
 speed:'车速 m/s',target:'目标 m/s',fan:'风机 %',force:'下压力 N',vl:'左轮 m/s',vr:'右轮 m/s',gz:'角速度 Z °/s',gx:'角速度 X °/s',gy:'角速度 Y °/s',
 battery:'电压 V',pwmL:'左 PWM',pwmR:'右 PWM',encL:'左脉冲',encR:'右脉冲',ax:'加速度 X g',ay:'加速度 Y g',az:'加速度 Z g',tof:'ToF mm'
}
const groups={
 mag:['left','right','filterL','filterR','diff','magAngle','steer','servo'],
 motor:['target','speed','vl','vr','pwmL','pwmR','battery','fan','force','steer','servo'],
 imu:['gx','gy','gz','ax','ay','az','encL','encR','tof']
}
const colors=['#56e4c2','#ffb25c','#95c5ff','#ed94f6','#e7e172','#ff858b','#b4a0ff','#b4ec90']
const finite=Number.isFinite
export function autoscale(rows,k){
 let lo=Infinity,hi=-Infinity
 for(const row of rows)if(finite(row[k])){lo=Math.min(lo,row[k]);hi=Math.max(hi,row[k])}
 return finite(lo)?[lo,hi]:null
}
export class Oscilloscope{
 constructor(lab){
   this.lab=lab
   this.custom=[]
   $('#scope-group').onchange=$('#scope-span').onchange=$('#scope-adc').onchange=()=>{this.save();lab.render(true)}
   $('#scope-alpha').onchange=()=>{
     const el=$('#scope-alpha')
     el.value=Math.min(1,Math.max(.01,Number(el.value)||.3))
     this.save();this.recompute(lab.sim);if(lab.file)this.recompute(lab.file)
     lab.render(true)
   }
   $('#scope-export').onclick=()=>download('穿针引线波形.csv',toCSV(lab.trace),'text/csv')
   const canvas=$('#lab-plot')
   const scrub=e=>{
     if(!this.view||!lab.trace?.rows.length)return
     const {start,end,width}=this.view
     const x=(e.clientX-canvas.getBoundingClientRect().left)*width/canvas.clientWidth
     const t=start+(end-start)*Math.max(0,Math.min(1,(x-12)/(width-24)))
     lab.seek(t)
   }
   canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);scrub(e)}
   canvas.onpointermove=e=>{if(canvas.hasPointerCapture(e.pointerId))scrub(e)}
 }
 restore(data){
   for(const name of ['group','span','adc','alpha']){
     const el=$('#scope-'+name)
     if(data[name]!==undefined)el.value=data[name]
   }
   this.custom=(data.channels||[]).filter(k=>typeof k==='string').slice(0,8)
 }
 save(){
   const data=this.lab.settings
   for(const name of ['group','span','adc','alpha'])data[name]=$('#scope-'+name).value
   data.channels=this.custom
   this.lab.save()
 }
 derive(row,prev,trace,alpha=Number($('#scope-alpha').value)){
   const values=magnetic(row,prev,alpha)
   for(const [k,v] of Object.entries(values)){
     if(trace?.supplied?.has(k))continue
     if(trace)trace.keys.add(k)
     row[k]=v
   }
 }
 recompute(trace){
   const alpha=Number($('#scope-alpha').value)
   trace.rows.forEach((row,i)=>this.derive(row,trace.rows[i-1],trace,alpha))
   trace.version++
 }
 channels(trace){
   const keys=[...trace.keys].filter(k=>!['t','ms','seq','tick'].includes(k))
   const group=$('#scope-group').value||'mag',el=$('#scope-options')
   el.hidden=group!=='custom'
   if(!el.hidden){
     const signature=keys.join('/')
     if(signature!==this.signature){
       this.signature=signature
       el.replaceChildren()
       for(const k of keys){
         const checkbox=document.createElement('input'),label=document.createElement('label')
         checkbox.type='checkbox';checkbox.checked=this.custom.includes(k)
         checkbox.onchange=()=>{
           const selected=$$('input',el).map((v,i)=>v.checked?keys[i]:null).filter(Boolean)
           if(selected.length>8){checkbox.checked=false;this.lab.message('最多同时查看 8 个通道。');return}
           this.custom=selected;this.save();this.lab.render(true)
         }
         label.append(checkbox,definitions[k]||k)
         el.append(label)
       }
     }
     return this.custom.filter(k=>keys.includes(k)).slice(0,8)
   }
   return (group==='mag'?groups.mag:groups[group].filter(k=>trace.keys.has(k))).slice(0,8)
 }
 render(trace,row,vision){
   const keys=this.channels(trace),rows=trace.rows
   const isMag=$('#scope-group').value==='mag',missing=isMag&&(!finite(row?.left)||!finite(row?.right))
   const span=Number($('#scope-span').value)
   const end=span?Math.min(rows.at(-1)?.t||0,Math.max((rows[0]?.t||0)+span,(row?.t||0)+span*.18)):rows.at(-1)?.t||0
   const start=span?Math.max(rows[0]?.t||0,end-span):rows[0]?.t||0
   const visible=rows.slice(Math.max(0,nearest(rows,start)),nearest(rows,end)+1)
   const ranges=keys.map(k=>autoscale(visible,k))
   const cards=$('#scope-cards')
   if(cards.dataset.list!==keys.join('/')){
     cards.dataset.list=keys.join('/')
     cards.innerHTML=keys.map((k,i)=>'<div style="--key-color:'+colors[i]+'"><span>'+esc(definitions[k]||k)+'</span><b></b></div>').join('')
   }
   keys.forEach((k,i)=>{
     const v=row?.[k],el=cards.children[i]
     set($('b',el),finite(v)&&Math.abs(v)>999999?v.toExponential(2):num(v,['left','right','encL','encR','pwmL','pwmR'].includes(k)?0:k==='diff'?3:2))
     el.title=k+' · '+(ranges[i]?ranges[i].map(n=>num(n,3)).join(' 至 '):'未采集')
   })
   this.draw(visible,keys,ranges,start,end,row)
   const i=nearest(rows,row?.t??0)
   const alerts=isMag?diagnose(rows.slice(Math.max(0,i-15),i+1),vision,Number($('#scope-adc').value)):[]
   const info=!row?'开始试跑，或从「实车」载入数据。':missing?'没有成对的电磁读数。GC1 可选择「运动与驱动」和「惯性与距离」。':
     !keys.length?'此分组没有数据，请在「自选通道」勾选要看的列。':'横轴为时间，各通道独立缩放。点击波形冻结并定位，悬停数值查看量程。'
   set('#scope-alert',alerts.length?alerts.join(' · '):info)
   $('#scope-alert').classList.toggle('alert',!!alerts.length)
   $('#scope-export').disabled=!row
 }
 draw(rows,keys,ranges,start,end,row){
   const cv=$('#lab-plot'),c=cv.getContext('2d'),w=cv.clientWidth,h=cv.clientHeight
   if(w<30||h<30)return
   const dpr=Math.min(2,window.devicePixelRatio||1)
   cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr)
   c.scale(dpr,dpr);c.fillStyle='#0b1a24';c.fillRect(0,0,w,h)
   c.lineWidth=1;c.strokeStyle='#263e50';c.beginPath()
   const X=t=>12+(t-start)*(w-24)/Math.max(.001,end-start)
   c.font='11px Consolas';c.fillStyle='#9cb6c6'
   for(let i=0;i<=8;i++){
     const x=12+i*(w-24)/8
     c.moveTo(x,9);c.lineTo(x,h-22)
     if(i%(w<510?4:2)===0){
       c.textAlign=i===0?'left':i===8?'right':'center'
       c.fillText(((start+(end-start)*i/8)/1000).toFixed(3)+' s',x,h-5)
     }
   }
   for(let i=0;i<=4;i++){const y=9+(h-31)*i/4;c.moveTo(12,y);c.lineTo(w-12,y)}
   c.stroke()
   this.view={start,end,width:w}
   if(!row)return
   const steps=rows.slice(1,101).map((v,i)=>v.t-rows[i].t).sort((a,b)=>a-b)
   const gap=Math.max(1,steps[Math.floor(steps.length/2)]||1)*3
   keys.forEach((k,j)=>{
     if(!ranges[j])return
     const [lo,hi]=ranges[j]
     const Y=v=>hi===lo?(h-12)/2:12+(hi-v)*(h-37)/(hi-lo)
     c.lineWidth=1.6;c.strokeStyle=c.fillStyle=colors[j];c.beginPath()
     let last=null
     // Retain the vertical extent of every pixel column, including narrow peaks.
     let px,low,high,stop
     function flush(){
       if(px!=null&&low!==high){c.lineTo(px,low);c.lineTo(px,high);c.lineTo(px,stop)}
       px=null
     }
     for(const v of rows){
       if(!finite(v[k])){flush();last=null;continue}
       const x=Math.round(X(v.t)),y=Y(v[k])
       const jump=!last||v.t-last.t>gap||(finite(last.seq)&&finite(v.seq)&&((v.seq-last.seq)>>>0)>1)
       if(px!==x||jump){flush();if(jump)c.moveTo(x,y);else c.lineTo(x,y);low=high=y;px=x}
       else{low=Math.min(low,y);high=Math.max(high,y)}
       stop=y;last=v
     }
     flush();c.stroke()
     if(finite(row[k])){c.beginPath();c.arc(X(row.t),Y(row[k]),3,0,7);c.fill()}
   })
   c.strokeStyle='#e1edf6';c.setLineDash([3,4]);c.beginPath();c.moveTo(X(row.t),7);c.lineTo(X(row.t),h-22);c.stroke()
 }
}
