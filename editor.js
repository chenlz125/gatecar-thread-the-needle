export function mount(ctx) {
  const button=document.createElement('button');
  button.type='button';button.textContent='场地工作室';
  const target=document.querySelector('.primary-nav')||ctx.element;
  target.append(button);
  const dialog=document.createElement('dialog');
  dialog.setAttribute('aria-label','穿针引线场地工作室');
  dialog.style.cssText='width:96vw;max-width:1600px;height:92vh;max-height:100vh;padding:0;border:1px solid #b8cbd5;border-radius:10px;overflow:hidden;background:#edf3f6';
  const bar=document.createElement('header');
  bar.style.cssText='display:flex;align-items:center;justify-content:space-between;padding:8px 16px;background:#183344;color:white;height:42px;box-sizing:border-box';
  const title=document.createElement('strong');title.textContent='穿针引线 · 场地工作室';
  const close=document.createElement('button');close.type='button';close.textContent='关闭';close.style.cssText='position:static;min-height:28px;height:28px;line-height:20px;padding:2px 12px;color:#183344;background:white;border:1px solid #b8cbd5;border-radius:4px;font-size:14px;flex:none';
  bar.append(title,close);
  const frame=document.createElement('iframe');frame.title='场地编辑器';
  frame.setAttribute('sandbox','allow-scripts allow-downloads');
  frame.style.cssText='display:block;width:100%;height:calc(100% - 42px);border:0';
  dialog.append(bar,frame);document.body.append(dialog);
  ctx.cleanup(()=>{button.remove();dialog.remove();});
  let connected=false;
  ctx.listen(button,'click',()=>{
    if(!frame.src||!connected)frame.src=new URL('./map-editor.html',import.meta.url).href;
    if(!dialog.open)dialog.showModal();
  });
  ctx.listen(close,'click',()=>dialog.close());
  ctx.listen(window,'message',async event=>{
    if(event.source!==frame.contentWindow||!dialog.isConnected)return;
    const message=event.data;
    if(message?.type==='needle:ready'){connected=true;return;}
    if(message?.type==='needle:failed'){connected=false;return;}
    if(message?.type!=='needle:request'||!Number.isSafeInteger(message.id))return;
    try {
      let result;
      if(message.action==='scene')result=await ctx.get('/api/needle/scene');
      else if(message.action==='apply'){
        const response=await fetch('/api/needle/apply',{method:'POST',signal:ctx.signal,
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...message.data,_ui:{service:ctx.service,generation:ctx.generation}})});
        result=await response.json();if(!response.ok)throw Error(result.error||'应用失败');
        const [scene,state]=await Promise.all([ctx.get('/api/track'),ctx.get('/api/state')]);
        ctx.emit('scene.changed',scene);
        const model=state.engine?.drive_model;
        if(model==='differential'||model==='front_steer')ctx.emit('workbench.vehicle',{model});
        ctx.emit('workbench.navigate',{route:'simulation',section:'run'});
      }else return;
      if(!ctx.signal.aborted)frame.contentWindow.postMessage({type:'needle:response',id:message.id,result},'*');
    }catch(error){if(!ctx.signal.aborted)frame.contentWindow.postMessage({type:'needle:response',id:message.id,error:error.message},'*');}
  });
}
