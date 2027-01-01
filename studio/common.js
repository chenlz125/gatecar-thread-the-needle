export const $=(id,p=document)=>p.querySelector(id)
export const $$=(id,p=document)=>[...p.querySelectorAll(id)]
export const str=x=>String(x??'')
export const esc=x=>str(x).replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[m])
export const num=(x,d=1)=>Number.isFinite(x)?x.toFixed(d):'—'
export const round=(x,d=5)=>Number(num(x,d))
export function time(t){
 t=Math.round(Math.max(0,t)*1000)
 return String(Math.floor(t/60000)).padStart(2,'0')+':'+String(Math.floor(t/1000)%60).padStart(2,'0')+'.'+String(t%1000).padStart(3,'0')
}
export function set(el,v){
 const target=typeof el==='string'?$(el):el
 if(target&&target.textContent!==str(v))target.textContent=str(v)
}
export const kinds={mag:'电磁',camera:'视觉',photo:'光电',tof:'ToF',imu:'惯性',sonar:'超声',encoder:'编码器'}
export const states={waiting:'等待',ok:'正常',disabled:'关闭',partial:'部分有效',interference:'串扰',blind:'盲区',range:'超量程',mixed:'混合回波',timeout:'超时',oblique:'斜反射',no_echo:'无回波',recovering:'恢复中',offline:'断开',freeze:'冻结',unlock:'失锁',lost_field:'丢场',drop:'丢帧',delay:'延迟',noise:'噪声',bias:'偏置'}
export const quality=['有效','无回波','盲区','超量程','混合目标','超时','斜反射','相邻探头串扰']
export const tag=(text,c='')=>'<span class="tag '+c+'">'+esc(text)+'</span>'
export const kv=(obj)=>'<dl class="kv">'+Object.entries(obj).map(([k,v])=>'<dt>'+esc(k)+'</dt><dd>'+esc(v)+'</dd>').join('')+'</dl>'
export const options=(obj,choice)=>Object.entries(obj).map(([k,v])=>'<option value="'+esc(k)+'"'+(String(choice)===k?' selected':'')+'>'+esc(v)+'</option>').join('')
export const choice=(name,title,obj,current,wide=false)=>'<label class="'+(wide?'wide':'')+'">'+esc(title)+'<select name="'+esc(name)+'">'+options(obj,current)+'</select></label>'
export const value=(name,title,v,scale=1,step='any')=>'<label>'+esc(title)+'<input type="number" name="'+esc(name)+'" required step="'+step+'" data-scale="'+scale+'" value="'+(Number.isFinite(v)?round(v*scale,10):'')+'"></label>'
export const toggle=(name,title,v,disabled=false)=>'<label class="check"><input type="checkbox" name="'+esc(name)+'"'+(v?' checked':'')+(disabled?' disabled':'')+'>'+esc(title)+'</label>'
export const readFields=(p,original)=>{
 const obj=structuredClone(original)
 for(const item of $$('[name]',p)){
   if(item.disabled||!Object.hasOwn(original,item.name))continue
   const key=item.name
   if(item.type==='number'&&(!item.reportValidity()||!Number.isFinite(item.valueAsNumber)))throw Error('请核对 '+item.parentElement.textContent)
   obj[key]=item.type==='checkbox'?item.checked:typeof obj[key]==='number'?Number(item.value)/Number(item.dataset.scale||1):item.value
 }
 return obj
}
const paths={
 map:'m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16m6-14v16',
 game:'M7 6h10q3 0 4 5l1 6q-1 4-4 1l-2-3H8l-2 3q-3 3-4-1l1-6q1-5 4-5 M6 10.5h4m-2-2v4m8-1h.4m1.8-2h.4',
 help:'M22 12A10 10 0 1 1 2 12a10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2.3q-2 1.5-2 2.6m0 3h.01',
 cube:'m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
 play:'M6 4.8Q6 3 7.8 4l12 7Q21 12 19.8 13l-12 7Q6 21 6 19.2Z',
 pause:'M6 4h3v16H6zm9 0h3v16h-3z',
 step:'M5 5v14l10-7ZM19 5v14',
 reset:'M4 11a8.4 8.4 0 1 1 2.3 7.4M4 4v7h7',
 pulse:'M2 12h5l3-9 4 18 3-9h5',
 tune:'M3 5h8m4 0h6M3 12h3m4 0h11M3 19h11m4 0h3M11 3h4v4h-4zM6 10h4v4H6zm8 7h4v4h-4z',
 clock:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0M12 6v6l4 2.5',
 expand:'M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5',
 x:'M5 5l14 14M19 5 5 19',
 save:'M4 15v5h16v-5M12 3v12M7 10l5 5 5-5',
 open:'M4 15v5h16v-5M12 15V3M7 8l5-5 5 5'
}
export const icon=k=>'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true" stroke="currentColor" stroke-width="1.8" fill="'+(['play','pause','step'].includes(k)?'currentColor':'none')+'" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[k]+'"/></svg>'
export function icons(p=document){$$('[data-icon]',p).forEach(x=>x.innerHTML=icon(x.dataset.icon))}
let alertID
export function notify(s,error=false,ms=4200){
 clearTimeout(alertID)
 const t=$('#toast');t.hidden=false;t.classList.toggle('error',error)
 t.textContent=str(s).slice(0,480)
 const hide=()=>t.hidden=true
 t.onclick=hide
 if(ms>0)alertID=setTimeout(hide,ms)
}
export function error(e){
 if($('#detail')?.open){
   const p=$('#detailBody')
   let el=$('#dialog-error',p)
   if(!el){el=document.createElement('div');el.id='dialog-error';el.className='note error';p.append(el)}
   el.textContent=str(e?.message||e);el.scrollIntoView({block:'nearest'})
 }else notify(e?.message||e,true,8000)
}
export const safe=f=>async(...args)=>{try{return await f(...args)}catch(e){error(e)}}
export function dialog(title,body,wide=false){
 const el=$('#detail')
 set('#detailTitle',title)
 el.classList.toggle('wide',wide)
 const p=$('#detailBody');p.innerHTML=body;p.scrollTop=0
 icons(p)
 if(!el.open)el.showModal()
 return p
}
export const closeDialog=()=>$('#detail').close()
export const wait=n=>new Promise(r=>setTimeout(r,n))
export function download(name,data,type){
 const href=URL.createObjectURL(data instanceof Blob?data:new Blob([data],{type:type||'application/octet-stream'}))
 const a=document.createElement('a')
 a.href=href;a.download=name;a.style.display='none'
 document.body.append(a);a.click();a.remove()
 setTimeout(()=>URL.revokeObjectURL(href),30000)
}
export const saveJson=(n,data)=>download(n,JSON.stringify(data,null,2),'application/json')
export function csv(rows){
  const quote=v=>{let s=str(v);if(typeof v==='string'&&/^\s*[=+\-@]/.test(s))s="'"+s;return /[\r\n,"]/.test(s)?'"'+s.replaceAll('"','""')+'"':s}
  return '\ufeff'+rows.map(row=>row.map(quote).join(',')).join('\r\n')+'\r\n'
}
export async function local(path,binary=false){
 const url=new URL(path,import.meta.url)
 let res
 try{res=await fetch(url)}
 catch(e){
  if(!(e instanceof TypeError))throw e
  await new Promise(resolve=>setTimeout(resolve,250))
  res=await fetch(url)
 }
 if(!res.ok)throw Error('未能读取内置资源 '+path)
 return binary?res.arrayBuffer():res.json()
}
export class Local {
 constructor(auth){this.auth=auth}
 async send(name,body={},binary=false){
   const r=await fetch('/api/needle/'+name,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,...this.auth})})
   if(binary&&r.ok&&r.headers.get('Content-Type')?.includes('octet-stream'))return r.arrayBuffer()
   let reply
   try{reply=await r.json()}catch{throw Error('工作室通信中断，请确认插件仍已启用')}
   if(!r.ok||reply.ok===false||reply.error)throw Error(reply.error||'请求失败 '+r.status)
   return reply
 }
 player(op,d={}){return this.send('player',{op,...d})}
 async retrieve(job){
   const {name,length,token}=typeof job==='string'?await this.send('files',{op:job}):job
   const parts=[]
   for(let offset=0;offset<length;){
     const bytes=await this.send('files',{op:'read',token,offset},true)
     if(!bytes.byteLength)throw Error('导出中断，文件不完整')
     parts.push(bytes);offset+=bytes.byteLength
     if(length>12*1024**2)notify('读取 '+name+'　'+Math.round(offset/length*100)+'%',false,1800)
   }
   return new File(parts,name,{type:'application/octet-stream'})
 }
 async export(job){const f=await this.retrieve(job);download(f.name,f)}
 async choose(op,config=''){
  await this.send('choose',{op,config})
  for(;;){
    await wait(350)
    const {busy,result}=await this.send('choose',{op:'status'})
    if(busy)continue
     if(!result?.ok)throw Object.assign(Error(result?.error||'未选择文件'),{issues:result?.issues||[]})
    return result
  }
 }
}

