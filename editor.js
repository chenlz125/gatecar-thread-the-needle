export function mount(ctx) {
  const button=document.createElement('button');
  button.type='button';button.textContent='场地工作室';
  (document.querySelector('.primary-nav')||ctx.element).append(button);
  const dialog=document.createElement('dialog');
  dialog.setAttribute('aria-label','穿针引线场地工作室');
  dialog.className='needle-standalone';
  dialog.innerHTML='<style>'+
    '.needle-standalone{width:97vw;max-width:1820px;height:94vh;max-height:98vh;padding:0;border:1px solid #415462;border-radius:14px;overflow:hidden;background:#e9eef0;color:white;box-shadow:0 28px 90px #020f2180;font-family:"Microsoft YaHei UI",sans-serif}'+
    '.needle-standalone::backdrop{background:#07141f9e;backdrop-filter:blur(5px)}'+
    '.needle-standalone>header{display:flex;align-items:center;gap:20px;padding:0 15px 0 19px;background:#10222f;color:#f3f8fa;height:50px;box-sizing:border-box;border-bottom:1px solid #30434f}'+
    '.needle-standalone>header strong{font-size:14px;font-weight:650;white-space:nowrap;display:flex;gap:9px;align-items:center}'+
    '.needle-standalone>header>nav{display:flex;height:100%;gap:2px}.needle-standalone>header button{position:static;flex:none;cursor:pointer;border:0;border-radius:0;color:#bed0d9;background:transparent;min-height:0;height:100%;font-size:13px;font-weight:600;line-height:1;padding:0 16px;transition:color .15s}'+
    '.needle-standalone>header button[aria-pressed="true"]{color:#6ee5c7;background:#193843;box-shadow:inset 0 -2px #51d0b1}.needle-standalone>header button:hover{color:white;background:#254351}'+
    '.needle-standalone>header button[data-close]{margin-left:auto;height:30px;min-width:32px;border:1px solid #3d5462;border-radius:6px;font-size:12px}'+
    '.needle-standalone>iframe{display:block;width:100%;height:calc(100% - 50px);border:0}.needle-standalone>iframe[hidden]{display:none}'+
    '@media(max-width:680px){.needle-standalone>header{gap:4px;padding:0 7px}.needle-standalone>header strong span{display:none}.needle-standalone>header button{padding:0 10px}}'+
    '</style><header><strong><svg width="27" height="24" fill="none" viewBox="0 0 30 26" aria-hidden="true"><path d="M5 22V8a3 3 0 013-3h14a3 3 0 013 3v14" stroke="#6ee5c7" stroke-width="2.4"/><path d="M0 18H10c6 0 3-8 9-8h11" stroke="#fff" stroke-width="2.4"/><circle cx="15" cy="14" r="2.6" fill="#f2ab52"/></svg><span>穿针引线 · 场地工作室</span></strong>'+
    '<nav><button type="button" aria-pressed="true">场地编辑</button><button type="button" aria-pressed="false">__NEEDLE_VIEW__</button></nav><button type="button" data-close>关闭</button></header>';
  const [edit,play,close]=dialog.querySelectorAll('button');
  const frame=document.createElement('iframe');frame.title='场地编辑器';
  frame.setAttribute('sandbox','allow-scripts allow-downloads');
  const studio=document.createElement('iframe');studio.title=play.textContent;studio.hidden=true;
  dialog.append(frame,studio);document.body.append(dialog);
  let connected=false,started=false,trial=false;
  const auth={key:'__NEEDLE_TOKEN__',_ui:{service:ctx.service,generation:ctx.generation}};
  const post=(message)=>studio.contentWindow?.postMessage(message,location.origin);
  const pause=()=>{if(started)post({type:'needle:leave'})};
  const draft=()=>frame.contentWindow?.postMessage({type:'needle:request-draft'},'*');
  const select=running=>{
    if(!running)pause();
    edit.setAttribute('aria-pressed',String(!running));play.setAttribute('aria-pressed',String(running));
    frame.hidden=running;studio.hidden=!running;
    if(running){
      if(!studio.src)studio.src=new URL('./studio/index.html',import.meta.url).href;
      if(started){post({type:'needle:show'});draft();}
    }
  };
  ctx.cleanup(()=>{button.remove();dialog.remove();});
  ctx.listen(edit,'click',()=>select(false));ctx.listen(play,'click',()=>select(true));
  ctx.listen(button,'click',()=>{
    if(!frame.src||!connected)frame.src=new URL('./map-editor.html',import.meta.url).href;
    if(!dialog.open)dialog.showModal();
    if(started&&!studio.hidden){post({type:'needle:show'});draft();}
  });
  ctx.listen(close,'click',()=>dialog.close());
  ctx.listen(dialog,'close',pause);
  ctx.listen(window,'message',async event=>{
    if(!dialog.isConnected)return;
    const message=event.data;
    if(event.source===studio.contentWindow&&event.origin===location.origin){
      if(message?.type==='needle:studio'){started=true;post({type:'needle:auth',auth});draft();}
      if(message?.type==='needle:edit')select(false);
      if(message?.type==='needle:refresh')draft();
      return;
    }
    if(event.source!==frame.contentWindow)return;
    if(message?.type==='needle:ready'){connected=true;if(started)draft();return;}
    if(message?.type==='needle:failed'){connected=false;return;}
    if(message?.type==='needle:trial'){trial=true;select(true);return;}
    if(message?.type==='needle:draft'){if(started){post({type:'needle:draft',map:message.map,trial});trial=false;}return;}
    if(message?.type!=='needle:request'||!Number.isSafeInteger(message.id))return;
    try {
      let result;
      if(message.action==='scene')result=await ctx.get('/api/needle/scene');
      else if(message.action==='apply'){
        const response=await fetch('/api/needle/apply',{method:'POST',signal:ctx.signal,
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...message.data,_ui:auth._ui})});
        result=await response.json();if(!response.ok)throw Error(result.error||'应用失败');
        const scene=await ctx.get('/api/track');
        ctx.emit('scene.changed',scene);
        ctx.emit('workbench.navigate',{route:'simulation',section:'run'});
      }else return;
      if(!ctx.signal.aborted)frame.contentWindow.postMessage({type:'needle:response',id:message.id,result},'*');
    }catch(error){if(!ctx.signal.aborted)frame.contentWindow.postMessage({type:'needle:response',id:message.id,error:error.message},'*');}
  });
}
