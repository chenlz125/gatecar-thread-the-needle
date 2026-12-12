// Dedicated worker, no external assets or user-installed CAD software required.
self.onmessage=async({data})=>{
 try{
  const {checkHeader,meshing,buildGLB}=await import('./step-binary.js')
  checkHeader(data.bytes)
  const path=new URL('vendor/step/',self.location)
  importScripts(new URL('occt-import-js.js',path).href)
  const reader=await occtimportjs({locateFile:name=>new URL(name,path).href,print:()=>{},printErr:()=>{}})
  const result=reader.ReadStepFile(new Uint8Array(data.bytes),meshing)
  const file=buildGLB(result,data.name,data.hash)
  self.postMessage({file},[file])
 }catch(e){self.postMessage({error:(e?.message||'STEP 转换失败，请检查零件是否齐全').slice(0,260)})}
}
