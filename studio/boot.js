// Keep the initial local HTTP request burst small, even on a cold browser cache.
// ESM retains each dependency by URL, so main.js can reuse the loaded modules.
async function boot(){
  const batches=[
    ['common','rules'],
    ['geometry'],
    ['vendor/three.core','rig-data'],
    ['vendor/three.module','validation'],
    ['vendor/BufferGeometryUtils','vendor/OrbitControls'],
    ['vendor/GLTFLoader','calibration'],
    ['vehicle','view'],
    ['allowance','rig'],
    ['bench','telemetry'],
    ['gc1','keil'],
    ['pairing','heats'],
    ['workspace','signals'],
    ['vision','oscilloscope'],
    ['connection','evidence'],
    ['diagnostics','experiments'],
    ['tuning','nt1'],
    ['metrics','alignment'],
    ['lab'],
    ['garage','sensors'],
    ['playback','record'],
    ['main']
  ]
  for(const group of batches){
    await Promise.all(group.map(file=>import('./'+file+'.js')))
  }
}
const key='needle.studio.boot.retry'
try{
  await boot()
  try{sessionStorage.removeItem(key)}catch{}
}catch(e){
  // A failed module URL stays failed for this document. A new document can fetch it again.
  let retry=false
  try{
    retry=!sessionStorage.getItem(key)
    sessionStorage.setItem(key,'1')
  }catch{}
  const panel=document.querySelector('#empty')
  panel.replaceChildren()
  const label=document.createElement('span')
  label.textContent=retry?'本地资源连接中断，正在重新加载…':'未能加载工作室。请确认 GateCar 仍在运行。'
  const button=document.createElement('button')
  button.textContent='重新加载'
  button.className='strong'
  button.onclick=()=>location.reload()
  panel.append(label,button)
  if(retry)setTimeout(()=>location.reload(),600)
  else console.error('NeedleMini',e)
}
