// Convert the embedded importer's world-coordinate triangles to a portable GLB.
// Preserve the source assembly hierarchy and aggregate the solids of each occurrence.
import {designs} from './step-data.js'
import {paint} from './step-paint.js'
const utf8=new TextEncoder()
const label=v=>String(v||'').replace(/[\u0000-\u001f]/g,' ').trim().slice(0,180)
export function checkHeader(buf){
 if(!buf.byteLength||buf.byteLength>70*1024*1024)throw Error('STEP 请控制在 70 MiB 内，过大的模型建议简化后再导出。')
 const head=new TextDecoder().decode(buf.slice(0,4096))
 const tail=new TextDecoder().decode(buf.slice(-4096))
 if(!/^\s*ISO-10303-21\s*;/i.test(head)||!/END-ISO-10303-21\s*;/i.test(tail))throw Error('STEP 交换文件标志不完整，请检查导出格式及文件长度')
 if(/(?:^|;)\s*REFERENCE\s*;/i.test(head))throw Error('请将 STEP 装配导出为一个包含所有零件的文件')
}
export const meshing={linearUnit:'millimeter',linearDeflectionType:'absolute_value',linearDeflection:.035,angularDeflection:.22}
export function buildGLB(step,name,source){
 if(!step?.success||!step.root||!step.meshes?.length)throw Error('STEP 中未找到可用实体，请用 SW 导出包含所有几何的单一 STEP 文件')
 if(step.meshes.length>8192)throw Error('STEP 实体数量超过限制，请简化装配')
 const buf=[],colors=new Map(),parts=new Set()
 const doc={asset:{version:'2.0',generator:'NeedleMini / STEP'},scene:0,scenes:[{nodes:[0]}],nodes:[],meshes:[],materials:[],buffers:[],bufferViews:[],accessors:[]}
 let total=0,triangles=0
 function put(a,item,n,componentType,target,limits){
    const idx=doc.bufferViews.length
    if(total+a.byteLength>128*1024*1024)throw Error('三角网格缓存超过 128 MiB，请简化几何')
    doc.bufferViews.push({buffer:0,byteOffset:total,byteLength:a.byteLength,target})
    const accessor=doc.accessors.length
    doc.accessors.push({bufferView:idx,componentType,count:n,type:item,...limits})
    buf.push(a);total+=a.byteLength
    return accessor
 }
 function mat(color){
   let rgb=[.20,.33,.44]
   if(color?.length===3&&color.every(Number.isFinite))rgb=color.map(x=>Math.round(Math.min(1,Math.max(0,x))*1024)/1024)
   const id=rgb.join()
   if(!colors.has(id)){
     if(colors.size>=4096)return 0
     colors.set(id,doc.materials.length)
     doc.materials.push({doubleSided:true,pbrMetallicRoughness:{baseColorFactor:[...rgb,1],metallicFactor:.17,roughnessFactor:.62}})
   }
   return colors.get(id)
 }
 function prim(m){
   const a=m.attributes?.position?.array,t=m.index?.array
   if(!a?.length||a.length%3||!t?.length||t.length%3)throw Error('STEP 中有未三角化的面，请修复后导出')
   const p=new Float32Array(a.length),n=p.length/3,min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity]
   if((triangles+=t.length/3)>2800000||n>6500000)throw Error('三角面过多，请先简化细节')
   for(let i=0;i<p.length;i++){
     const x=p[i]=a[i]*.001,k=i%3
     if(!Number.isFinite(x)||Math.abs(x)>1e4)throw Error('STEP 中出现异常坐标，请核实零件单位')
     min[k]=Math.min(min[k],x);max[k]=Math.max(max[k],x)
   }
   if(t.some(v=>!Number.isInteger(v)||v<0||v>=n))throw Error('STEP 网格索引异常')
   const attributes={POSITION:put(p,'VEC3',n,5126,34962,{min,max})}
   const normals=m.attributes.normal?.array
   if(normals?.length===p.length&&normals.every(Number.isFinite))attributes.NORMAL=put(new Float32Array(normals),'VEC3',n,5126,34962)
   const indices=put(new Uint32Array(t),'SCALAR',t.length,5125,34963)
   return {mode:4,attributes,indices,material:mat(m.color||m.brep_faces?.find(f=>f.color)?.color)}
 }
 function visit(node,level,path){
   if(level>110||doc.nodes.length>=16000)throw Error('STEP 层级过深或组件过多')
   const idx=doc.nodes.length
   const keys=node.meshes||[],children=node.children||[]
   const title=label(node.name||step.meshes[keys[0]]?.name)||'Part '+(idx+1)
   const next={name:title}
   doc.nodes.push(next)
   if(keys.length){
     const primitives=keys.map(i=>{
       if(!step.meshes[i])throw Error('STEP 缺少装配几何')
       parts.add(i);return prim(step.meshes[i])
     })
     next.mesh=doc.meshes.length
     next.extras={name:title,occurrence:idx+1,assemblyPath:path.slice(-10)}
     doc.meshes.push({name:title,primitives})
   }
   if(children.length)next.children=children.map(child=>visit(child,level+1,[...path,title]))
   if(!keys.length&&!children.length)throw Error('未读取到组件 '+title+'，请将所有零件一并导出')
   return idx
 }
 visit(step.root,0,[])
 if(parts.size!==step.meshes.length)throw Error('STEP 装配有未关联的网格，请检查导出层级')
 doc.buffers=[{byteLength:total}]
 doc.extras={kind:doc.meshes.length===1?'part':'assembly',file:label(name),source,units:'m',triangles,importer:'occt-import-js 0.0.23',bodies:parts.size}
 const design=Object.hasOwn(designs,source)?designs[source]:null
 if(design){
   const nodes=doc.nodes.filter(n=>Number.isInteger(n.mesh))
   if(nodes.length!==design.order.length||nodes.some((n,i)=>design.order[i][0]!==n.name))throw Error('随包 STEP 的装配树与内置绑定不符，请用原生车模包打开')
   for(const [i,n] of nodes.entries()){
     n.extras.part=n.name
     n.name=n.extras.name=design.order[i][1]
   }
   const order=paint.solids[source]
   const surfaces=doc.meshes.flatMap(m=>m.primitives)
   if(order?.length===surfaces.length){
     doc.materials=paint.palette
     surfaces.forEach((p,i)=>p.material=order[i])
   }
   const {source:assembly,configuration,massSI}=design
   Object.assign(doc.extras,{source:assembly,stepSha256:source,configuration,massSI,massStatus:0})
 }
 const json=utf8.encode(JSON.stringify(doc))
 const length=4*Math.ceil(json.length/4),data=new ArrayBuffer(28+length+total)
 if(data.byteLength>180000000)throw Error('导入后模型超过容量限制')
 const v=new DataView(data)
 ;[0x46546c67,2,data.byteLength,length,0x4e4f534a].forEach((x,i)=>v.setUint32(i*4,x,true))
 const dst=new Uint8Array(data,20,length);dst.fill(32);dst.set(json)
 v.setUint32(20+length,total,true);v.setUint32(24+length,0x004e4942,true)
 let j=28+length
 for(const a of buf){new Uint8Array(data,j,a.byteLength).set(new Uint8Array(a.buffer));j+=a.byteLength}
 return data
}
