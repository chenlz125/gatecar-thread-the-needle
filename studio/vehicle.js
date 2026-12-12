import * as T from './vendor/three.module.js'
import {GLTFLoader} from './vendor/GLTFLoader.js'
import {rad,hull,planar,solve,sweep,validateConfig} from './geometry.js'

const decoder=new TextDecoder(),encoder=new TextEncoder()
const V=T.Vector3,M=T.Matrix4
export const wheels=['FrontL','FrontR','RearL','RearR']
export const defaultBinding={unit:'m',forward:'+X',up:'+Y',wheels:[...wheels],ack:true,confirmed:true}
const axes={'+X':[1,0,0],'-X':[-1,0,0],'+Y':[0,1,0],'-Y':[0,-1,0],'+Z':[0,0,1],'-Z':[0,0,-1]}
export const axisNames=Object.keys(axes)
export function axisTransform(binding){
 const col=v=>new V(...axes[v])
 const F=col(binding.forward),U=col(binding.up)
 if(!F.length()||!U.length()||F.dot(U)!==0)throw new Error('车头和向上方向必须垂直')
 const k=({m:1,cm:.01,mm:.001})[binding.unit]
 if(!k)throw new Error('请确认单位')
 return new M().makeBasis(F,U,F.clone().cross(U)).transpose().scale(new V(k,k,k))
}
function checkAsset(json){
 if(json?.asset?.version!=='2.0'||!Array.isArray(json.meshes))throw new Error('需要 glTF 2.0 网格')
 if(json.meshes.length>8192||(json.nodes||[]).length>16000)throw new Error('层级过大，请先简化模型')
 for(const item of [...(json.buffers||[]),...(json.images||[])]){
  if(item.uri&&!/^data:(application\/(octet-stream|gltf-buffer)|image\/(png|jpeg|webp));base64,/i.test(item.uri))throw new Error('资源未嵌入，请同时选择 glTF、bin 和纹理。不会访问外部链接')
 }
 if((json.accessors||[]).some(x=>x.count>6500000))throw new Error('单个网格过大')
 if((json.buffers||[]).reduce((n,v)=>n+v.byteLength,0)>134217728)throw new Error('网格缓存超过 128 MiB')
}
export function infoGLB(data){
 const h=new DataView(data)
 if(data.byteLength<24||data.byteLength>180000000||h.getUint32(0,true)!==0x46546c67||h.getUint32(4,true)!==2||h.getUint32(8,true)!==data.byteLength||h.getUint32(16,true)!==0x4e4f534a)throw new Error('GLB 头或长度异常')
 const json=JSON.parse(decoder.decode(new Uint8Array(data,20,h.getUint32(12,true))))
 checkAsset(json)
 return json
}
export async function joinGLTF(files){
 const main=files.find(f=>/\.gltf$/i.test(f.name))
 const json=JSON.parse(await main.text())
 if(files.reduce((n,f)=>n+f.size,0)>110*1024*1024)throw new Error('资源包太大，请优先导出单文件 GLB')
 for(const item of [...(json.buffers||[]),...(json.images||[])]){
   if(!item.uri||item.uri.startsWith('data:'))continue
   const base=decodeURIComponent(item.uri).split('/').pop()
   const targets=files.filter(x=>x.name===base)
   if(targets.length!==1)throw new Error('缺失或有重名资源 '+base)
   const file=targets[0]
   const url=await new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result);r.onerror=no;r.readAsDataURL(file)})
   item.uri=url.replace(/^data:;base64,/,'data:application/octet-stream;base64,')
 }
 checkAsset(json)
 const bytes=encoder.encode(JSON.stringify(json)),len=Math.ceil(bytes.length/4)*4
 const data=new ArrayBuffer(len+20),h=new DataView(data)
 ;[0x46546c67,2,data.byteLength,len,0x4e4f534a].forEach((v,i)=>h.setUint32(i*4,v,true))
 const arr=new Uint8Array(data,20);arr.fill(32);arr.set(bytes);return data
}
export async function sha256(data){
 const hash=await crypto.subtle.digest('SHA-256',data)
 return Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')
}
export async function packModel(cfg,binding,glb){
 const model={format:'NeedleMini.car.1',cfg,binding,hash:await sha256(glb)}
 const meta=encoder.encode(JSON.stringify(model))
 const h=new ArrayBuffer(8),view=new DataView(h)
 view.setUint32(0,0x31434d4e,true);view.setUint32(4,meta.length,true)
 return new Blob([h,meta,glb],{type:'application/octet-stream'})
}
export async function unpackModel(data){
 const h=new DataView(data)
 const n=h.getUint32(4,true)
 if(h.getUint32(0,true)!==0x31434d4e||n>600000||n+28>data.byteLength)throw new Error('不是有效的车模包')
 const model=JSON.parse(decoder.decode(new Uint8Array(data,8,n)))
 const glb=data.slice(8+n)
 if(model.format!=='NeedleMini.car.1'||await sha256(glb)!==model.hash)throw new Error('车模包网格指纹不一致')
 infoGLB(glb);validateConfig(model.cfg);axisTransform(model.binding)
 if(!Array.isArray(model.binding.wheels)||model.binding.wheels.length!==4)throw new Error('车模包缺少轮组映射')
 return {...model,glb}
}
function role(name,binding){
 const k=binding.wheels.indexOf(name)
 if(k>=0)return k===0?'l':k===1?'r':'fixed'
 if(binding.ack){
  if(['KnuckleL','StudL','StubL'].includes(name))return 'l'
  if(['KnuckleR','StudR','StubR'].includes(name))return 'r'
  if(['Horn','HornStud'].includes(name))return 'horn'
  if(name==='Tie')return 'tie'
  if(name==='Push')return 'rod'
 }
 return binding.roles?.[name]||'fixed'
}
function flatHull(part){
 const pts=[]
 for(const mesh of part.obj.children){
  const p=mesh.geometry.attributes.position
  for(let j=0;j<p.count;j++)pts.push([p.getX(j),-p.getZ(j)])
 }
 return hull(pts)
}
const toCar=v=>[v.x,-v.z,v.y]
export class Vehicle {
 constructor(){this.root=new T.Group();this.parts=[];this.disposed=false;this.extra={};this.phase=0}
 static async create(data,binding,aliases={}){
  const result=new Vehicle()
  result.glb=data
  const json=infoGLB(data)
  result.extra=json.extras||{}
  const manager=new T.LoadingManager()
  manager.setURLModifier(path=>{
    if(/^(data:|blob:)/.test(path))return path
    throw new Error('拒绝加载未嵌入的模型资源')
  })
  const gltf=await new GLTFLoader(manager).parseAsync(data,'')
  const original=gltf.scene
  original.updateMatrixWorld(true)
  result.source=original
  result.compute(binding,aliases)
  return result
 }
 compute(binding,aliases={}){
  for(const p of this.parts)for(const q of p.obj.children)q.geometry.dispose()
  this.root.clear();this.parts=[];this.adjustment=null;this.mountedHeight=null
  this.binding=structuredClone(binding)
  const transform=axisTransform(binding)
  const known=new Map(),names=new Map()
  this.source.traverse(node=>{
    if(!node.isMesh||!node.geometry?.attributes?.position)return
    let a=node
    while(a.parent&&a.parent!==this.source&&!a.userData?.name&&!a.userData?.occurrence)a=a.parent
    if(a.name?.match(/^mesh_\d/) && a.parent.userData?.occurrence)a=a.parent
    if(!known.has(a)){
     const original=a.userData?.name||a.name||'Part'
     const key=Object.hasOwn(aliases,original)?aliases[original]:original
     const id=names.get(key)||0
     names.set(key,id+1)
     const name=id?key+'#'+(id+1):key
     const p={name,obj:new T.Group(),box:new T.Box3(),wheel:-1,role:'fixed'}
     p.obj.name=name;p.obj.matrixAutoUpdate=false
     this.root.add(p.obj);known.set(a,p);this.parts.push(p)
    }
    const p=known.get(a)
    const mat=new M().multiplyMatrices(transform,node.matrixWorld)
    const geo=node.geometry.clone().applyMatrix4(mat)
    geo.computeBoundingBox()
    if(!geo.attributes.normal)geo.computeVertexNormals()
    const mesh=new T.Mesh(geo,node.material)
    mesh.castShadow=false;mesh.receiveShadow=false;mesh.userData.component=p.name
    p.obj.add(mesh);p.box.union(geo.boundingBox)
  })
  if(!this.parts.length)throw new Error('模型没有实体三角面')
  for(const p of this.parts){
    p.mid=p.box.getCenter(new V());p.size=p.box.getSize(new V())
    if(!Number.isFinite(p.size.length()))throw new Error('零件坐标无效')
  }
  this.resetOrigin()
 }
 guess(){
  const list=this.parts.filter(p=>{
    const {x,y,z}=p.size
    return z<Math.min(x,y)*.87&&x>.001&&Math.abs(x-y)<.09*Math.max(x,y)
  }).sort((a,b)=>Number(/wheel|轮|tire|tyre/i.test(b.name))-Number(/wheel|轮|tire|tyre/i.test(a.name))||b.size.y-a.size.y)
  if(list.length<4)return ['','','','']
  const parts=list.slice(0,4).sort((a,b)=>b.mid.x-a.mid.x)
  const order=(a,b)=>a.mid.z-b.mid.z
  return [...parts.slice(0,2).sort(order),...parts.slice(2).sort(order)].map(x=>x.name)
 }
 resetOrigin(){
  const b=this.binding
  const w=b.wheels.map(name=>this.parts.find(p=>p.name===name))
  this.bound=w.length===4&&w.every(Boolean)&&new Set(w).size===4&&this.extra.kind!=='part'
  const box=new T.Box3();for(const p of this.parts)box.union(p.box)
  const offset=box.getCenter(new V())
  offset.y=box.min.y
  this.measured={}
  if(this.bound){
   const [fl,fr,rl,rr]=w
   const ax=(fl.mid.x+fr.mid.x-rl.mid.x-rr.mid.x)/2
   if(ax<=0||fr.mid.z<=fl.mid.z||rr.mid.z<=rl.mid.z)this.bound=false
   else{
     offset.x=(rl.mid.x+rr.mid.x)/2
     offset.z=(rl.mid.z+rr.mid.z)/2
     offset.y=w.reduce((s,p)=>s+p.box.min.y,0)/4
     this.measured={axle:ax,track:(fr.mid.z-fl.mid.z+rr.mid.z-rl.mid.z)/2,r:w.reduce((s,p)=>s+p.size.y+p.size.x,0)/16,
       tread:w.reduce((s,p)=>s+p.size.z,0)/4}
   }
  }
  // SW's nominal rear axle projects onto Y=0. A polygonized tire may miss
  // its true lowest point by a few microns. Keep the design datum for the known rig.
  if(this.bound&&b.ack&&this.parts.some(p=>p.name==='PitchPin')&&b.forward==='+X'&&b.up==='+Y'&&b.unit==='m'&&Math.abs(offset.y)<.00003){
   offset.y=0
   this.measured.r=w.reduce((s,p)=>s+p.mid.y,0)/4
  }
  this.offset=offset;this.size=box.getSize(new V())
  Object.assign(this.measured,{xmin:box.min.x-offset.x,xmax:box.max.x-offset.x,width:this.size.z,height:this.size.y})
  const mass=this.extra.massSI
  if(mass&&mass.length>=12&&b.unit==='m'){
    const m=axisTransform(b)
    const center=toCar(new V(...mass.slice(0,3)).applyMatrix4(m).sub(offset))
    const order=[b.forward,b.up].map(v=>'XYZ'.indexOf(v[1]))
    Object.assign(this.measured,{mass:mass[5],cg:center[0],cgy:center[1],cgz:center[2],ix:mass[6+order[0]],iy:mass[9-order[0]-order[1]],iz:mass[6+order[1]]})
  }
  for(const p of this.parts){
    p.wheel=b.wheels.indexOf(p.name);p.role=role(p.name,b)
    p.center=p.mid.clone().sub(offset)
    for(const q of p.obj.children)q.geometry.translate(-offset.x,-offset.y,-offset.z)
    p.hull=flatHull(p)
    p.direction=p.center.clone().sub(new V(this.size.x*.35,this.size.y*.31,0)).normalize()
  }
 }
 // Compound collision boxes from the *mounted* CAD occurrences, in car coordinates.
 pads(){
   const r=x=>Math.round(x*1e7)/1e7||0
   const candidates=this.parts.filter(p=>p.wheel<0&&p.size.x>.00012&&p.size.y>.00012&&p.size.z>.00012)
     .map(p=>({x:r(p.center.x),y:r(-p.center.z),z:r(p.center.y),l:r(p.size.x),w:r(p.size.z),h:r(p.size.y),pivot:p.role==='l'?1:p.role==='r'?-1:0}))
     .sort((a,b)=>b.l*b.w*b.h-a.l*a.w*a.h)
   const result=[]
   for(const p of candidates){
     if(!(Math.max(Math.abs(p.x),Math.abs(p.y),Math.abs(p.z),p.l,p.w,p.h)<=.5))return []
     if(!result.some(a=>a.pivot===p.pivot&&2*Math.abs(a.x-p.x)+p.l<=a.l+.0001&&2*Math.abs(a.y-p.y)+p.w<=a.w+.0001&&(2*Math.abs(a.z-p.z)+p.h<=a.h+.0001||(a.z-a.h/2<=.026&&p.z+p.h/2<Math.min(.135,this.size.y-.0001)))))result.push(p)
   }
   // A complex third-party assembly uses conservative longitudinal strips.
   if(result.length<=72)return result
   const {xmin,xmax}=this.measured,n=40,width=(xmax-xmin)/n,out=[]
   for(let i=0;i<n;i++){
    const start=xmin+width*i,stop=start+width
    let L=Infinity,R=-Infinity,B=Infinity,T=-Infinity
    for(const p of result){
     if(p.x+p.l/2<start||p.x-p.l/2>stop)continue
     L=Math.min(L,p.y-p.w/2);R=Math.max(R,p.y+p.w/2)
     B=Math.min(B,p.z-p.h/2);T=Math.max(T,p.z+p.h/2)
    }
    if(L<R&&B<T)out.push({x:r((start+stop)/2),y:r((L+R)/2),z:r((B+T)/2),l:r(width),w:r(R-L),h:r(T-B),pivot:0})
   }
   return out
 }
 fitRig(b){
   if(b.revision!=='C')return
   const key=b.rigTilt+'/'+b.clearance
   if(key===this.adjustment)return
   const m=new M().makeTranslation(.089,.059,0)
    .multiply(new M().makeRotationZ(b.rigTilt*rad)).multiply(new M().makeTranslation(-.089,-.059,0))
   const lift=new M().makeTranslation(0,b.clearance-.009,0)
   for(const p of this.parts){
    const intake=p.name==='Intake'
    if(!intake&&!['LineCCD','Analog','Cradle'].includes(p.name))continue
    const box=new T.Box3()
    // Always start from the original mesh. Adjustment and rollback must not accumulate errors.
    for(const mesh of p.obj.children){
     const g=mesh.geometry
     if(!mesh.neutral)mesh.neutral={xyz:g.attributes.position.array.slice(),normal:g.attributes.normal.array.slice()}
     g.attributes.position.array.set(mesh.neutral.xyz);g.attributes.normal.array.set(mesh.neutral.normal)
     g.applyMatrix4(intake?lift:m);g.computeBoundingBox();g.computeBoundingSphere()
     box.union(g.boundingBox)
    }
    p.center=box.getCenter(new V());p.size=box.getSize(new V());p.hull=flatHull(p)
   }
   this.mountedHeight=Math.max(...this.parts.map(p=>p.center.y+.5*p.size.y))
   this.adjustment=key
 }
 inspect(body){this.fitRig(body);return sweep(body,this.parts)}
 pose(b,l,r,theta=[0,0,0,0],explode=0,fan=0){
  const set=planar(b,l,r)
  const m=new M(),k=new M(),rot=new M(),e=new M()
  for(const p of this.parts){
   const [a,x,y,dx,dy]=set[p.role]||set.fixed
   m.makeTranslation(x+dx,0,-y-dy).multiply(rot.makeRotationY(a)).multiply(k.makeTranslation(-x,0,y))
   if(p.wheel>=0){
     const c=p.center
     m.multiply(k.makeTranslation(c.x,c.y,0)).multiply(rot.makeRotationZ(-theta[p.wheel])).multiply(k.makeTranslation(-c.x,-c.y,0))
   }else if(p.name==='Fan'&&this.binding.ack){
     m.multiply(k.makeTranslation(.04,0,0)).multiply(rot.makeRotationY(fan)).multiply(k.makeTranslation(-.04,0,0))
   }
   if(explode){
    const d=p.direction
    m.premultiply(e.makeTranslation(d.x*explode,d.y*explode*1.35,d.z*explode))
   }
   p.obj.matrix.copy(m);p.obj.matrixWorldNeedsUpdate=true
  }
 }
 dispose(){
   if(this.disposed)return;this.disposed=true
   this.root.removeFromParent()
   this.root.traverse(m=>m.geometry?.dispose())
   const textures=new Set(),materials=new Set()
   this.source.traverse(m=>{
    m.geometry?.dispose()
    if(m.material)for(const mat of [].concat(m.material)){
      materials.add(mat);for(const obj of Object.values(mat))if(obj?.isTexture)textures.add(obj)
    }
   })
   textures.forEach(t=>t.dispose());materials.forEach(m=>m.dispose())
 }
}
