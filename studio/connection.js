import {$,set,safe,download} from './common.js'
import {Source,Seekfree,decode,toCSV} from './signals.js'
import {BenchParameters} from './nt1.js'

export class Connection{
 constructor(lab){
   this.lab=lab;this.chunks=[];this.busy=false;this.generation=0
   this.send=(op,data)=>lab.app.api.send('instruments',{op,...data})
   this.panel=new BenchParameters(this)
   $('#link-list').onclick=safe(()=>this.refresh())
   $('#link-open').onclick=safe(()=>this.connect())
   $('#link-stop').onclick=safe(()=>this.disconnect())
   $('#link-file').onclick=()=>$('#link-pick').click()
   $('#link-pick').onchange=safe(async e=>{
     const file=e.target.files?.[0];e.target.value=''
     if(!file||this.busy||this.connected)return
     this.busy=true;this.controls();set('#link-result','正在读取 '+file.name+'…')
     try{await this.load(file)}
     catch(e){set('#link-result',e.message+'。已保留上一份数据。')}
     finally{this.busy=false;this.controls()}
   })
   $('#link-csv').onclick=()=>download('实车数值.csv',toCSV(lab.file),'text/csv')
   $('#link-raw').onclick=()=>download(this.binary?'示波器原始流.bin':'串口原始流.txt',new Blob(this.chunks))
   for(const [key,mode] of [['wave','scope'],['view','vision']])$('#link-'+key).onclick=()=>{
     lab.select('file');lab.open(mode)
   }
   for(const k of ['format','step','map','baud'])$('#link-'+k).onchange=()=>{
     lab.settings[k]=$('#link-'+k).value;lab.save()
   }
 }
 restore(){
   for(const k of ['format','step','map'])if(this.lab.settings[k]!=null)$('#link-'+k).value=this.lab.settings[k]
   this.controls()
 }
 controls(){
   for(const k of ['open','port','baud','step','map','format','file','list'])$('#link-'+k).disabled=!!(this.busy||this.connected)
   $('#link-stop').disabled=!this.connected
   $('#real-entry').classList.toggle('connected',!!this.connected)
   for(const k of ['wave','view','csv'])$('#link-'+k).disabled=!this.lab.file
   $('#link-raw').disabled=!this.chunks.length
 }
 async refresh(){
   const info=await this.send('ports')
   const el=$('#link-port'),baud=$('#link-baud')
   if(this.connected)return
   el.replaceChildren(new Option('模拟设备 · 无硬件','@demo'),...info.ports.map(p=>new Option(p,p)))
   baud.replaceChildren(...info.rates.map(n=>new Option(n,n)));baud.value=this.lab.settings.baud||'115200'
   set('#live-state',(info.ports.length?info.ports.length+' 个串口可选':'未发现可用串口')+' · 只读')
 }
 options(label,live=false,demo=false){
   return {period:Number($('#link-step').value),mapping:demo?'':$('#link-map').value,label,live}
 }
 publish(p){
   this.source=p
   const trace=p.trace
   this.lab.setFile(trace)
   const group=trace.keys.has('left')&&trace.keys.has('right')?'mag':trace.keys.has('vl')||trace.keys.has('speed')?'motor':trace.keys.has('gz')?'imu':'custom'
   $('#scope-group').value=group
   if(group==='custom'){
     this.lab.scope.custom=[...trace.keys].filter(k=>!['seq','t','ms','tick'].includes(k)).slice(0,8)
     this.lab.scope.signature=null
   }
   this.controls()
 }
 summary(){
   const p=this.source,t=p.trace
   const errors=p.bad+(this.seek?.bad||0)+(this.bad||0)
   const parts=[t.label,t.rows.length+' 条数值',t.images.length+' 幅图像','序号缺 '+t.dropped,'坏帧 '+errors]
   if(this.queueDrops)parts.push('接收队列丢弃 '+this.queueDrops)
   if(t.inferred)parts.push('时间按 '+t.inferred+' ms 间隔推算')
   if(t.trimmed||t.discarded)parts.push('缓存滚动移除 '+t.trimmed+' 行 / '+t.discarded+' 图')
   if(this.rawLost)parts.push('原始流仅保留最近约 24 MiB')
   if(p.lastError)parts.push(p.lastError)
   set('#link-result',parts.join(' · '))
   $('#link-result').classList.toggle('alert',!!(errors||this.queueDrops))
 }
 async load(file){
   if(file.size>48*1024*1024)throw Error('请分段至 48 MiB 以内')
   const p=new Source(this.options(file.name))
   const binary=$('#link-format').value==='seek'||/\.bin$/i.test(file.name)
   const stream=binary?new Seekfree():null
   if(binary){
     const data=new Uint8Array(await file.arrayBuffer())
     for(let i=0;i<data.length;i+=65536)await p.feed(stream.push(data.subarray(i,i+65536)))
     if(stream.rest.length)stream.bad++
   }else{
     const text=await file.text()
     if(text.includes('\0'))throw Error('请检查文本文件格式或改选逐飞二进制')
     const lines=text.split(/\r\n?|\n/)
     for(let i=0;i<lines.length;i+=2000){
       await p.feed(lines.slice(i,i+2000))
       if(i&&i%10000===0)await new Promise(r=>setTimeout(r,0))
     }
   }
   p.finish();p.trace.origin??='import';this.lab.scope.recompute(p.trace)
   if(p.trace.origin==='simulated-bench')p.trace.label='合成样例 · '+file.name
   this.binary=binary;this.seek=stream;this.chunks=[];this.rawLost=this.queueDrops=this.bad=0
   this.publish(p);this.summary()
 }
 async connect(){
   if(this.busy||this.connected)return
   const port=$('#link-port').value,demo=port==='@demo'
   const p=new Source(this.options(demo?'模拟串口':port,true,demo))
   p.trace.origin=demo?'simulated-port':'serial'
   const baud=Number($('#link-baud').value),binary=!demo&&$('#link-format').value==='seek'
   const gen=++this.generation
   this.busy=true;this.controls()
   try{
     const info=await this.send('start',{port,baud,binary})
     if(gen!==this.generation||!this.lab.app.active||!info.readonly){await this.send('stop');return}
     this.panel.reset()
     this.connected=true;this.binary=binary;this.seek=binary?new Seekfree():null
     this.chunks=[];this.rawBytes=this.rawLost=this.queueDrops=this.bad=0
     this.publish(p);this.justStarted=true
     set('#live-state',p.trace.label+' · 只读接收中')
     this.poll(gen)
   }catch(e){set('#live-state',e.message);throw e}
   finally{this.busy=false;this.controls()}
 }
 async push(result){
   const p=this.source,trace=p.trace,last=trace.rows.at(-1)
   this.bad=result.bad;this.queueDrops=result.dropped
   if(result.lines.length){
     const batch=[]
     if(this.binary){
       for(const block of result.lines){
         const bytes=decode(block);this.chunks.push(bytes);this.rawBytes+=bytes.length
         batch.push(...this.seek.push(bytes))
       }
     }else{
       const bytes=new TextEncoder().encode(result.lines.join('\n')+'\n')
       this.chunks.push(bytes);this.rawBytes+=bytes.length
       for(const line of result.lines)batch.push(line)
     }
     while(this.rawBytes>24*1024*1024){this.rawBytes-=this.chunks.shift().length;this.rawLost++}
     await p.feed(batch)
     if(this.source!==p)return
     const first=last?trace.rows.lastIndexOf(last)+1:0
     for(let i=first;i<trace.rows.length;i++)this.lab.scope.derive(trace.rows[i],trace.rows[i-1],trace)
     if(this.justStarted&&trace.rows.length){
       this.justStarted=false;this.publish(p)
     }
     this.summary();this.controls();this.lab.render()
   }
 }
 async poll(gen){
   if(gen!==this.generation||!this.connected)return
   try{
     const r=await this.send('poll')
     if(gen!==this.generation)return
     this.panel.update(r.tuning,r.demo)
     await this.push(r)
     if(gen!==this.generation)return
     if(!r.connected){await this.disconnect(r.error||'设备离线');return}
     this.timer=setTimeout(()=>this.poll(gen),90)
   }catch(e){if(gen===this.generation)await this.disconnect('连接中断 · '+e.message)}
 }
 async disconnect(reason='已断开 · 只读'){
   ++this.generation;clearTimeout(this.timer)
   if(!this.connected)return
   this.connected=false;this.busy=true;this.controls()
   this.panel.disarm()
   $('#nt-form').hidden=true
   let finalState
   try{
     const r=await this.send('stop')
     finalState=r.tuning
     if(r.lines.length)await this.push(r)
     if(!this.source.trace.rows.length&&this.source.trace.images.length)this.source.finish()
   }catch(e){reason='端口停止确认失败 · '+e.message}
   finally{
     this.panel.finish(finalState)
     if(this.panel.lastAudit?.uncertain)reason+=' · 台架写入结果待核对'
     set('#live-state',reason);this.busy=false;this.controls();this.lab.render(true)
   }
 }
}
