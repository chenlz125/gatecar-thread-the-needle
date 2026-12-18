import {$,$$,set,num,states,kinds,quality,esc,dialog,kv,download,csv,choice} from './common.js'
import {clamp,palSize} from './geometry.js'

function coilChart(z){
 const cv=$('#coil-wave'),btn=$('#coil-save')
 if(!cv||!btn)return
 const c=cv.getContext('2d'),a=z?.aux
 c.fillStyle='#0c1a2d';c.fillRect(0,0,cv.width,cv.height)
 btn.onclick=null;btn.disabled=true
 if(!a||a.length!==72||!z.valid){
    set($('#coil-stats'),'当前没有有效采样')
    return
 }
 const [carrier,rate,start,dc,I,Q,phase,sat,...y]=a
 const x=i=>84+i*13.05,max=Math.min(2048,Math.max(16,Math.ceil(Math.max(...y.map(t=>Math.abs(t-2048)))/16)*16))
 const py=t=>108-(t-2048)/max*84
 c.textAlign='right';c.font='18px Consolas,monospace'
 for(const v of [Math.min(4095,2048+max),2048,2048-max]){
    c.fillStyle='#98b1cd';c.fillText(String(v),72,py(v)+6)
    c.beginPath();c.moveTo(x(0),py(v));c.lineTo(x(63),py(v));c.strokeStyle='#28435a';c.stroke()
 }
 c.textAlign='center'
 for(const i of [0,16,32,48,63])c.fillText(String(i),x(i),220)
 c.beginPath();c.strokeStyle='#51d0ac';c.lineWidth=2.5
 y.forEach((v,i)=>c.lineTo(x(i),py(v)));c.stroke()
 y.forEach((v,i)=>{c.beginPath();c.arc(x(i),py(v),3.2,0,Math.PI*2);c.fillStyle=v===0||v===4095?'#ffb151':'#84ead3';c.fill()})
 set($('#coil-stats'),'相位 '+(z.quality[1]?'无效':num(phase,1)+'°')+' · 削顶 '+sat+' 点')
 btn.disabled=false
 btn.onclick=()=>download(z.id+'-'+z.seq+'.csv',csv([['seq','n','sample_s','adc12','carrier_Hz','rate_Hz','dc','I','Q','phase_deg','phase_valid','clipped_count'],
   ...y.map((v,i)=>[z.seq,i,start+i/rate,v,carrier,rate,dc,I,Q,phase,Number(!z.quality[1]),sat])]),'text/csv')
}
const read=s=>s?Uint8Array.fromBase64?Uint8Array.fromBase64(s):Uint8Array.from(atob(s),x=>x.charCodeAt(0)):null
const chart=(w,h)=>{const a=document.createElement('canvas');a.width=w;a.height=h;return a}
const color=(d,max)=>{
  const rgb=[[255,187,94],[75,210,172],[40,132,149],[25,56,89]]
  const t=Math.sqrt(clamp(d/Math.max(max,1),0,1))*2.999,i=Math.floor(t),f=t-i
  return 'rgb('+rgb[i].map((v,j)=>Math.round(v+(rgb[i+1][j]-v)*f)).join(',')+')'
}
function trace(ctx,signal,y,h,fill=false){
 const w=ctx.canvas.width
 ctx.fillStyle='#102433';ctx.fillRect(0,y,w,h)
 ctx.strokeStyle='#284553';ctx.lineWidth=1
 ctx.beginPath()
 for(let j=1;j<10;j++){ctx.moveTo(w*j/10,y);ctx.lineTo(w*j/10,y+h)}
 for(let j=1;j<4;j++){ctx.moveTo(0,y+h*j/4);ctx.lineTo(w,y+h*j/4)}
 ctx.stroke()
 if(!signal)return
 const length=signal.length
 ctx.lineWidth=1.8;ctx.strokeStyle='#68e5c1'
 ctx.beginPath()
 for(let j=0;j<length;j++){
   const yy=y+h-6-signal[j]*(h-12)/255
   const x=w*j/(length-1)
   if(!j)ctx.moveTo(x,yy);else ctx.lineTo(x,yy)
 }
 ctx.stroke()
 if(fill){ctx.lineTo(w,y+h);ctx.lineTo(0,y+h);ctx.fillStyle='#42d1ad23';ctx.fill()}
}
function setupGroups(){
 const ids=['camera','range','mag','motion','channels']
 $$('#live>.section').forEach((section,i)=>{
   const name=ids[i],head=section.querySelector('.heading'),title=head.querySelector('h2')
   const toggle=document.createElement('button'),body=document.createElement('div')
   body.id='panel-'+name
   while(head.nextSibling)body.append(head.nextSibling)
   section.append(body)
   toggle.type='button';toggle.className='fold-toggle'
   toggle.setAttribute('aria-controls',body.id)
   title.replaceWith(toggle);toggle.append(title)
   const summary=document.createElement('span')
   summary.id='summary-'+name;summary.className='fold-hint'
   head.append(summary)
   function expand(open){
     body.hidden=!open
     toggle.setAttribute('aria-expanded',String(open))
     section.classList.toggle('folded',!open)
   }
   let open=true
   try{open=localStorage.getItem('needle.fold.'+name)!=='1'}catch{}
   expand(open)
   toggle.onclick=()=>{
     expand(body.hidden)
     try{localStorage.setItem('needle.fold.'+name,body.hidden?'1':'0')}catch{}
   }
 })
}
export class Telemetry {
 constructor(app){
   this.app=app
   setupGroups()
   this.magnify=1
   const scales=$$('#pal-zoom button')
   scales.forEach((el,i)=>el.onclick=()=>{
     this.magnify=2**i
     scales.forEach(b=>b.setAttribute('aria-pressed',String(b===el)))
     this.redraw()
   })
   this.row=chart(1500,96);this.pic=chart(320,240)
   this.current=null
   $('#eye-zoom').onclick=$('#scope').onclick=()=>this.enlarge()
   $('#tof-map').onpointermove=e=>this.probe(e)
   $('#tof-map').onpointerleave=()=>$('#tof-map').title=''
 }
 clear(cfg){
  this.cfg=cfg
  this.mode=cfg.camera.kind
  this.short=!!cfg.camera.shortLine;this.row.width=this.short?128:1500
  this.line=this.mode==='CCD_LINE';this.seq=0;this.rows=0
  this.current=null;this.wave=null;this.pixels=null;this.tof=null
  this.row.getContext('2d').clearRect(0,0,1500,96)
  this.pic.getContext('2d').clearRect(0,0,320,240)
  this.prev=-1;this.frame=null
  const sensors=cfg.devices
  for(const key of ['mag','photo','tof','sonar','encoder','camera','imu'])this[key+'IDs']=sensors.filter(d=>d.kind===key).map(d=>d.id)
  this.eyeID=this.cameraIDs.find(id=>sensors.find(d=>d.id===id).enabled)||this.cameraIDs[0]
  this.readouts=Object.create(null)
  set('#policy-hint',cfg.policy.competition?'竞赛预设 · 编码器关闭':(cfg.policy.legacy?'旧版训练判罚':'训练预设')+' · 编码器 '+sensors.filter(s=>s.kind==='encoder'&&s.enabled).length+' 路')
  // Only change the display selection. Never alter the sampling order or controller input.
  const picker=(name,list,step=1)=>{
    const el=$('#'+name+'-select')
    el.replaceChildren()
    for(let i=0;i<list.length;i+=step)el.add(new Option(list.slice(i,i+step).join(' / '),i))
    const assign=()=>{
      const ids=list.slice(Number(el.value),Number(el.value)+step)
      if(name==='sonar'){
       this.echoIDs=ids
       set('#echoL-name',ids[0]==='echoL'?'超声 左':ids[0]||'超声 1')
       set('#echoR-name',ids[1]==='echoR'?'超声 右':ids[1]||'超声 2')
      }else this[name+'ID']=ids[0]
    }
    assign()
    el.hidden=list.length<=step
    el.onchange=()=>{assign();if(this.frame)this.update(this.frame,true);else if(name==='tof')this.heat(null)}
  }
  const layer=$('#return-select')
  layer.value='0'
  layer.onchange=()=>this.heat(this.tof)
  picker('tof',this.tofIDs);picker('sonar',this.sonarIDs,2);picker('imu',this.imuIDs)
  set('#eye-name',this.line?(this.short?'TSL1401 线阵':'线阵 CCD'):'模拟视频 · PAL')
  set('#cam-clock',num(cfg.camera.clockHz*1e-6,4).replace(/\.?0+$/,'')+' MHz')
  set('[data-camera="CCD_LINE"]',this.short?'128 点线阵':'线阵 CCD')
  set('#eye-shape',this.line?(this.short?'128':'1,500')+' 像元 · 200 行/s':palSize(cfg.camera.palWidth??320)+' · 25 帧/s')
  $('#scope-box').classList.toggle('pal',!this.line)
  $('#pal-zoom').hidden=this.line
  $('#coils').innerHTML=this.magIDs.map(id=>'<div class="meter"><span>'+esc(id)+'</span><div class="bar"><i></i></div><b>—</b></div>').join('')||'<small>未设置电磁通道</small>'
  this.coils=$$('.meter',$('#coils')).map(x=>[$('i',x),$('b',x)])
  $('#ir').innerHTML=this.photoIDs.map(id=>'<span title="'+esc(id)+'">—</span>').join('')
  this.ir=$$('span',$('#ir'))
  $('#imu').innerHTML=['角速度 · °/s','加速度 · g','磁场 · µT'].map((title,j)=>'<div class="trio">'+['X','Y','Z'].map(x=>'<div><small>'+x+' '+title+'</small><b>—</b></div>').join('')+'</div>').join('')+
    this.encoderIDs.map(id=>'<div class="twins"><span>'+esc(id)+' · 累计脉冲</span><b>—</b></div>').join('')
  this.imu=$$('b',$('#imu'));this.flux=$$('#imu .trio')[2];this.flux.hidden=true
  set('#device-count',sensors.filter(x=>x.enabled).length+' / '+sensors.length)
  $('#port-list').innerHTML=sensors.map(d=>'<button class="port" data-port="'+esc(d.id)+'"><span>'+esc(d.id)+' · '+kinds[d.kind]+'</span><span class="muted">'+d.hz+' Hz</span><span>—</span></button>').join('')
  for(const el of $$('.port')){
    this.readouts[el.dataset.port]=el.lastElementChild
    el.onclick=()=>this.app.port(el.dataset.port)
  }
  this.redraw();this.heat(null)
 }
 heat(o){
   this.tof=o
   const canvas=$('#tof-map'),ctx=canvas.getContext('2d')
   const d=this.cfg.devices.find(z=>z.id===this.tofID)
   canvas.title=''
   const n=d?.zones||8,w=canvas.width/n
   const layer=$('#return-select')
   layer.hidden=!d?.dualReturn
   if(layer.hidden)layer.value='0'
   this.tofOffset=Number(layer.value)*n*n
   set('#tof-caption',this.tofOffset?'第二回波最小值':'ToF 最近回波')
   let min=Infinity
   ctx.fillStyle='#f0f4f6';ctx.fillRect(0,0,canvas.width,canvas.height)
   for(let j=0;j<n*n;j++){
     const i=j+this.tofOffset
     const ok=o?.valid&&o.quality[i]===0&&o.data[i]>0
     ctx.fillStyle=ok?color(o.data[i],d.range*1000):'#d1dee3'
     if(ok)min=Math.min(min,o.data[i])
     const x=j%n*w,y=Math.floor(j/n)*w
     ctx.beginPath();ctx.roundRect(x+1.8,y+1.8,w-3.6,w-3.6,4);ctx.fill()
     if(ok&&n<=4){
       ctx.fillStyle='#fff';ctx.textAlign='center';ctx.font='bold '+(n===1?44:19)+'px Consolas'
       ctx.fillText(Math.round(o.data[i]),x+w*.5,y+w*.55)
     }
   }
   set('#zones',d?n+' × '+n:'无探头');set('#min-range',num(min,0))
 }
 probe(e){
   const o=this.tof
   if(!o?.width)return
   const c=e.currentTarget,box=c.getBoundingClientRect(),n=o.width
   const x=clamp(Math.floor((e.clientX-box.x)*n/box.width),0,n-1),y=clamp(Math.floor((e.clientY-box.y)*n/box.height),0,n-1),i=y*n+x+this.tofOffset
   c.title='第 '+(y+1)+' 行，第 '+(x+1)+' 列　'+(o.valid&&o.quality[i]===0?o.data[i]+' mm · 相对强度 '+o.aux[i]:quality[o.quality[i]]||states[o.status])
 }
 renderEye(canvas){
   if(!canvas)return
   const zoom=canvas.id==='scope'?this.magnify:1
   const pw0=this.line?(canvas.id==='scope'?720:1500):this.pic.width
   const ph0=this.line?(canvas.id==='scope'?328:690):this.pic.height
   if(canvas.width!==pw0||canvas.height!==ph0){canvas.width=pw0;canvas.height=ph0}
   canvas.classList.toggle('pal-pixels',!this.line)
   const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height
   ctx.fillStyle='#102433';ctx.fillRect(0,0,w,h)
   if(this.line){
     const split=Math.round(h*.53)
     trace(ctx,this.pixels,0,split,true)
     ctx.imageSmoothingEnabled=true
     if(this.rows){
      ctx.drawImage(this.row,0,0,this.row.width,96,0,split+2,w,h-split-2)
      ctx.fillStyle='#8be1c8';ctx.fillRect(0,h-3,w,3)
     }
   }else if(this.pixels){
     const scale=zoom*Math.min(w/this.pic.width,h/this.pic.height)
     const pw=this.pic.width*scale,ph=this.pic.height*scale
     ctx.imageSmoothingEnabled=false
     ctx.drawImage(this.pic,(w-pw)/2,(h-ph)/2,pw,ph)
   }
 }
 redraw(){
  const o=this.current
  this.renderEye($('#scope'))
  $('#eye-empty').hidden=!!o?.valid
  set('#eye-empty',o&&o.status!=='waiting'?'画面无效 · '+(states[o.status]||o.status):'等待采样')
  set('#eye-age',o?.seq?'#'+o.seq+' · '+o.age+' ms':'等待交付')
  if($('#detail').open&&$('#large-eye')){
   this.renderEye($('#large-eye'))
   trace($('#signal').getContext('2d'),this.wave,0,$('#signal').height)
   set('#wave-caption',this.wave?'采集序号 '+o.seq+'　'+num(o.time*1000,2)+' ms → '+num(o.delivered*1000,2)+' ms　'+(states[o.status]||o.status):'当前采样没有原始波形')
   $('#save-sample').disabled=!this.wave
  }
 }
 update(frame,force=false){
   this.frame=frame
   const all=new Map(frame.sensors.map(o=>[o.id,o]))
   const o=all.get(this.eyeID)
   this.current=o
   let changed=force
   if(o?.valid&&o.seq&&(o.seq!==this.seq||this.prev>frame.tick||force)){
     if(this.prev>frame.tick){this.rows=0;this.row.getContext('2d').clearRect(0,0,1500,96)}
     const bytes=read(o.image||o.tiny)
     if(bytes){
      this.wave=read(o.wave);this.pixels=bytes
      if(this.line){
       if(o.seq!==this.seq||!this.rows){
        const c=this.row.getContext('2d'),a=c.createImageData(this.row.width,1)
        for(let j=0;j<this.row.width;j++){const v=bytes[j];a.data[4*j]=a.data[4*j+1]=a.data[4*j+2]=v;a.data[4*j+3]=255}
        c.drawImage(this.row,0,-1);c.putImageData(a,0,95);this.rows++
       }
      }else{
       // Indexed replay frames keep the legacy thumbnail, regardless of capture size.
       const w=bytes.length===4800?80:bytes.length===19200?160:320,h=w*3/4
       set('#eye-shape',o.image?palSize(w)+' · 25 帧/s':'回放缩略图 · 80 × 60')
       if(this.pic.width!==w)this.pic=chart(w,h)
       const c=this.pic.getContext('2d'),img=c.createImageData(w,h),rgb=read(o.rgb)
       for(let j=0;j<bytes.length;j++){
        const p=j*4
        if(rgb?.length===bytes.length*3){img.data[p]=rgb[3*j];img.data[p+1]=rgb[3*j+1];img.data[p+2]=rgb[3*j+2]}
        else img.data[p]=img.data[p+1]=img.data[p+2]=bytes[j]
        img.data[p+3]=255
       }
       c.putImageData(img,0,0)
      }
      this.seq=o.seq;changed=true
     }
   }
   this.prev=frame.tick
   if(changed||!o?.valid)this.redraw()
   else set('#eye-age','#'+o.seq+' · '+o.age+' ms')
   const now=performance.now()
   if(!force&&now-this.lastText<60)return
   this.lastText=now
   const tof=all.get(this.tofID)
   if(force||tof?.seq!==this.tof?.seq||tof?.status!==this.tof?.status)this.heat(tof)
   for(const i of [0,1]){
     const z=all.get(this.echoIDs[i]);set(i?'#echoR':'#echoL',z?.valid?num(z.data[0],0):states[z?.status]||'—')
   }
   for(const [i,id] of this.magIDs.entries()){
    const v=all.get(id),adc=v?.valid?v.data[0]:undefined
    this.coils[i][0].style.width=clamp((adc||0)*100/4095,0,100)+'%'
    set(this.coils[i][1],num(adc,0))
   }
   for(const [i,id] of this.photoIDs.entries()){
    const v=all.get(id),val=v?.valid?v.data[0]:undefined
    this.ir[i].style.background=v?.valid?(v.data[1]?'#62d7ba':'#dce8ee'):'#f1f4f6'
    set(this.ir[i],num(val,0))
   }
   const imu=all.get(this.imuID)
   this.flux.hidden=imu?.data?.length!==9
   const accel=imu?.aux?.[0]===2
   for(let j=0;j<9;j++)set(this.imu[j],num(imu?.valid?imu.data[j-(accel?3:0)]:undefined,j<3?1:3))
   for(const [i,id] of this.encoderIDs.entries()){
    const z=all.get(id)
    set(this.imu[i+9],z?.valid?num(z.data[0],0)+' · '+num(z.data[3],1)+' rad/s':states[z?.status]||'—')
   }
   set('#summary-camera',$('#eye-shape').textContent.split(' · ')[0])
   set('#summary-range',$('#min-range').textContent)
   set('#summary-mag',this.coils.slice(0,2).map(pair=>pair[1].textContent).join(' / '))
   set('#summary-motion',imu?.valid&&!accel?num(imu.data[2],1)+' °/s':'—')
   for(const z of frame.sensors){
    const el=this.readouts[z.id]
    if(!el)continue
    set(el,states[z.status]||z.status)
    el.classList.toggle('alert',!z.valid)
    el.title='序号 '+z.seq+' · 数据年龄 '+z.age+' ms'
   }
   const details=$('#device-values')
   if(details&&$('#detail').open){
    const z=all.get(details.dataset.id)
    if(z)set(details,'#'+z.seq+'　'+(states[z.status]||z.status)+'　'+(z.valid?'有效':'无效')+(z.fresh?' · 新采样':'')+
      '\n采样 '+num(z.time,5)+' s　交付 '+num(z.delivered,5)+' s　年龄 '+z.age+' ms\n'+z.encoding+'\n'+z.data.map(v=>num(v,4)).join(' · ')+'\n质量码　'+z.quality.join(' ')+($('#coil-wave')&&z.aux.length===72?'\n150 kHz · 600 kS/s　DC '+num(z.aux[3],1)+'　I '+num(z.aux[4],2)+'　Q '+num(z.aux[5],2):'\n附加量　'+z.aux.join(' ')))
    coilChart(z)
   }
 }
 enlarge(){
   const d=this.cfg.camera,L=this.line
   const body=dialog(L?(this.short?'TSL1401CL 读出':'CCD 线阵读出'):'PAL 模拟采集',choice('probe','视觉通道',Object.fromEntries(this.cameraIDs.map(id=>[id,id])),this.eyeID)+'<div id="large-scope"><canvas id="large-eye" width="1500" height="690"></canvas></div><div id="signal-box"><canvas id="signal" width="1600" height="242"></canvas></div><p id="wave-caption"></p>'+
     '<p>'+(this.short?'上方为 128 点阵列及最近 96 次刷新，下方为 128 个有效采样。第 129 拍输出转为高阻，不作为像元。':L?'上方为 1,500 点灰度和最近 96 次屏幕刷新的行堆叠。下方为 32 个前导、1,500 个有效和 14 个尾随采样。屏幕会抽行，全量样本保存在记录中。':'上方显示两场配对后的输出。下方为降采样前第 120 行的亮度与同步波形。彩色选项提供单独的 RGB 数据。模型不解调真实色副载波。')+'</p><hr>'+
     kv({'车端采样时钟':d.clockHz/1e6+' MHz','正公差上界':num(Math.max(d.driveHz,d.clockHz)*(1+d.ppm*1e-6)/1e6,6)+' MHz','数据格式':this.short?'TSL_Y8 / 128 × 1':L?'CCD_Y8 / 1500 × 1':'PAL_Y8 / '+palSize(d.palWidth??320)+' · 兼容输出 80 × 60','积分取样窗口':num((this.short?5-18000/d.clockHz:d.exposure)*d.blur,3)+' ms','单次读出':L?num((this.short?129:1546)/d.clockHz*1000,3)+' ms':'625 行 · 50 场/s'})+
     '<div class="actions"><button id="save-sample">保存当前波形 CSV</button></div>',true)
   $('select',body).onchange=e=>{this.eyeID=e.target.value;this.rows=0;this.seq=0;this.pixels=null;this.wave=null;this.row.getContext('2d').clearRect(0,0,1500,96);if(this.frame)this.update(this.frame,true)}
   $('#save-sample').onclick=()=>download(this.eyeID+'-wave.csv',csv([['clock_index','time_us','level_u8'],...Array.from(this.wave,(x,i)=>[i,i*1e6/d.clockHz,x])]),'text/csv')
   this.redraw()
 }
}

