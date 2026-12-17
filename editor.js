export function mount(ctx) {
  const primary=document.querySelector('.primary-nav');
  const root=document.querySelector('main[data-ui-root]');
  const embedded=!!(primary&&root);
  const button=document.createElement('button');
  button.type='button';button.textContent='场地工作室';
  const tabs=document.createElement('nav');
  tabs.className='secondary-nav needle-tabs';
  tabs.setAttribute('aria-label','穿针引线功能');
  tabs.innerHTML='<button type="button" aria-current="page">场地编辑</button><button type="button" aria-current="false">__NEEDLE_VIEW__</button>';
  const [edit,play]=tabs.querySelectorAll('button');
  const panel=document.createElement('section');
  panel.setAttribute('aria-label','穿针引线场地工作室');
  panel.className='needle-workspace';
  panel.hidden=tabs.hidden=true;
  const style=document.createElement('style');
  style.textContent=`
    body.needle-open{display:flex;flex-direction:column;height:100dvh}
    body.needle-open>main[data-ui-root]{display:flex;flex-direction:column;flex:1 0 min(12rem,40dvh);width:100%;max-width:none;margin:0;padding:0}
    body.needle-open [data-secondary-nav],body.needle-open [data-workbench-status],
    body.needle-open [data-advanced-title],body.needle-open main[data-ui-root]>[data-ui-slot]{display:none!important}
    .needle-workspace:not([hidden]){display:flex;flex-direction:column;flex:1;min-width:0;min-height:0}
    .needle-workspace>iframe:not([hidden]){display:block;flex:1;min-height:0;width:100%;border:0}
    .needle-workspace[hidden],.needle-tabs[hidden],.needle-workspace>iframe[hidden]{display:none!important}
    .needle-tabs button{white-space:nowrap}
    .needle-inline .needle-workspace{height:80dvh}
  `;
  (embedded?primary:ctx.element).append(button);
  if(embedded){
    primary.after(tabs);
    root.append(panel);
    ctx.element.hidden=true;
  }else{
    ctx.element.classList.add('needle-inline');
    ctx.element.append(tabs,panel);
  }
  panel.append(style);
  const frame=document.createElement('iframe');frame.title='场地编辑器';
  frame.setAttribute('sandbox','allow-scripts allow-downloads');
  const studio=document.createElement('iframe');studio.title=play.textContent;studio.hidden=true;
  panel.append(frame,studio);
  let connected=false,started=false,trial=false,previous=null;
  const auth={key:'__NEEDLE_TOKEN__',_ui:{service:ctx.service,generation:ctx.generation}};
  const post=message=>studio.contentWindow?.postMessage(message,location.origin);
  const pause=()=>{if(started)post({type:'needle:leave'})};
  const draft=()=>frame.contentWindow?.postMessage({type:'needle:request-draft'},'*');
  function select(running){
    if(!running)pause();
    edit.setAttribute('aria-current',running?'false':'page');
    play.setAttribute('aria-current',running?'page':'false');
    frame.hidden=running;studio.hidden=!running;
    if(running){
      if(!studio.src)studio.src=new URL('./studio/index.html',import.meta.url).href;
      if(started){post({type:'needle:show'});draft();}
    }
  }
  function leave(){
    if(panel.hidden)return;
    pause();trial=false;
    panel.hidden=tabs.hidden=true;
    button.removeAttribute('aria-current');
    if(embedded){
      document.body.classList.remove('needle-open');
      if(previous?.isConnected&&!primary.querySelector('[aria-current="page"]'))previous.setAttribute('aria-current','page');
      previous=null;
    }
  }
  ctx.cleanup(()=>{leave();button.remove();tabs.remove();panel.remove();});
  ctx.subscribe('workbench.visibility',leave);
  const stopTransfer=embedded?mountTransfer(ctx,root,auth):()=>{};
  ctx.listen(edit,'click',()=>select(false));ctx.listen(play,'click',()=>select(true));
  ctx.listen(button,'click',()=>{
    if(!panel.hidden){if(!embedded)leave();return;}
    stopTransfer();
    if(embedded){
      previous=primary.querySelector('[data-route][aria-current="page"]');
      previous?.setAttribute('aria-current','false');
      document.body.classList.add('needle-open');
      ctx.emit('playback.stop',{});
      void ctx.command('pause').catch(error=>{if(!ctx.signal.aborted)console.warn('暂停仿真失败',error);});
    }
    button.setAttribute('aria-current','page');
    panel.hidden=tabs.hidden=false;
    if(!frame.src||!connected)frame.src=new URL('./map-editor.html',import.meta.url).href;
    if(started&&!studio.hidden){post({type:'needle:show'});draft();}
  });
  ctx.listen(window,'message',async event=>{
    if(!panel.isConnected)return;
    const message=event.data;
    if(event.source===studio.contentWindow&&event.origin===location.origin){
      if(message?.type==='needle:studio'){started=true;post({type:'needle:auth',auth});if(panel.hidden||studio.hidden)pause();else draft();}
      if(message?.type==='needle:edit')select(false);
      if(message?.type==='needle:refresh')draft();
      return;
    }
    if(event.source!==frame.contentWindow)return;
    if(message?.type==='needle:ready'){connected=true;if(started)draft();return;}
    if(message?.type==='needle:failed'){connected=false;return;}
    if(!panel.hidden&&message?.type==='needle:trial'){trial=true;select(true);return;}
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
        if(!panel.hidden)ctx.emit('workbench.navigate',{route:'simulation',section:'run'});
      }else return;
      if(!ctx.signal.aborted)frame.contentWindow.postMessage({type:'needle:response',id:message.id,result},'*');
    }catch(error){if(!ctx.signal.aborted)frame.contentWindow.postMessage({type:'needle:response',id:message.id,error:error.message},'*');}
  });
}

// The market runs on a different port. Leave its controls and review flow intact.
function mountTransfer(ctx,root,auth){
  const row=document.createElement('div');
  row.hidden=true;
  row.innerHTML='<style>.needle-transfer:not([hidden]){display:flex;flex-wrap:wrap;align-items:center;gap:6px 16px;padding:8px 16px;background:#effaf6;color:#125b50;border-bottom:1px solid #b9dcd3;font-size:13px}.needle-transfer progress{accent-color:#087e68;flex:1;min-width:120px;height:12px}</style><strong>穿针引线 · 检查更新包</strong><progress aria-label="插件包下载进度"></progress><span role="status"></span>';
  row.className='needle-transfer';
  root.before(row);
  const label=row.querySelector('span');
  let timer,sequence=0;
  function stop(){
    sequence++;clearTimeout(timer);row.hidden=true;
  }
  async function tick(id){
    try{
      const response=await fetch('/api/needle/transfer',{method:'POST',signal:ctx.signal,
        headers:{'Content-Type':'application/json'},body:JSON.stringify(auth)});
      const data=response.ok?await response.json():null;
      if(sequence!==id)return;
      row.hidden=!data?.active;
      if(!row.hidden)label.textContent='已下载 '+(data.bytes/1048576).toFixed(1)+' MiB · '+data.seconds+' 秒';
    }catch{if(sequence===id)row.hidden=true;}
    if(sequence===id&&!ctx.signal.aborted)timer=setTimeout(()=>tick(id),row.hidden?1000:550);
  }
  function visit({route}){
    stop();
    if(route==='market'||route==='plugins')void tick(sequence);
  }
  ctx.subscribe('workbench.visibility',visit);
  ctx.cleanup(()=>{stop();row.remove();});
  visit({route:location.hash.slice(1).split('/')[0]});
  return stop;
}
