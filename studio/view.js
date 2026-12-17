import * as T from './vendor/three.module.js'
import {OrbitControls} from './vendor/OrbitControls.js'
import {rad,solve,clamp} from './geometry.js'

const V=T.Vector3
const box=(x,y,z)=>new T.BoxGeometry(x,y,z)
const cyl=(r,h,n=36)=>new T.CylinderGeometry(r,r,h,n)
const mat=(color,opts)=>new T.MeshStandardMaterial({color,metalness:.1,roughness:.72,...opts})
const flat=(color,opts)=>new T.MeshBasicMaterial({color,...opts})
function place(group,geometry,material,x,y,z,rot=0){
 const mesh=new T.Mesh(geometry,material)
 mesh.position.set(x,y,z);mesh.rotation.z=rot;group.add(mesh);return mesh
}
function canvasMap(w,h,painter){
 const cvs=document.createElement('canvas');cvs.width=w;cvs.height=h
 painter(cvs.getContext('2d'),w,h)
 const tx=new T.CanvasTexture(cvs);tx.colorSpace=T.SRGBColorSpace;tx.anisotropy=4
 return tx
}
function plane(group,x,z,y,w,h,material){
 const m=place(group,new T.PlaneGeometry(w,h),material,x,y,z)
 m.rotation.x=-Math.PI/2
 return m
}
function clear(group){
 const materials=new Set(),geos=new Set()
 group.traverse(a=>{
   if(a.geometry)geos.add(a.geometry)
   if(a.material)for(const m of [].concat(a.material))materials.add(m)
 })
 for(const m of materials){m.map?.dispose();m.dispose()}
 for(const g of geos)g.dispose()
 group.clear()
}
function paintFloor(ctx,w,h){
 const img=ctx.createImageData(w,h)
 let seed=354214
 for(let i=0;i<img.data.length;i+=4){
  seed=(1664525*seed+1013904223)>>>0
  const v=(seed>>>28)-7
  img.data[i]=41+v*.6;img.data[i+1]=50+v*.6;img.data[i+2]=59+v*.6;img.data[i+3]=255
 }
 ctx.putImageData(img,0,0)
 ctx.strokeStyle='#b6c8d310';ctx.lineWidth=1
 for(let i=0;i<=w;i+=128){
   ctx.beginPath();ctx.moveTo(i,0);ctx.lineTo(i,h);ctx.moveTo(0,i);ctx.lineTo(w,i);ctx.stroke()
   for(let j=0;j<=h;j+=128){
     ctx.fillStyle='#bdd5dd20';ctx.fillRect(i-4,j-.5,8,1);ctx.fillRect(i-.5,j-4,1,8)
   }
 }
}
function shadowMap(){
 return canvasMap(128,128,(ctx,w,h)=>{
  const g=ctx.createRadialGradient(64,64,8,64,64,64)
  g.addColorStop(0,'#000e');g.addColorStop(.48,'#0009');g.addColorStop(.86,'#0002');g.addColorStop(1,'#0000')
  ctx.fillStyle=g;ctx.fillRect(0,0,w,h)
 })
}
function curveHill(radius,h){
 const g=new T.PlaneGeometry(2*radius,2*radius,48,48)
 const p=g.attributes.position
 for(let i=0;i<p.count;i++){
  const d=(p.getX(i)**2+p.getY(i)**2)/(radius*radius)
  p.setZ(i,d<1?h*(1-d)**2:-.00025)
 }
 g.computeVertexNormals()
 return g
}
function label(text,color='#d7e4ed'){
 const tx=canvasMap(256,112,(ctx,w,h)=>{
  ctx.fillStyle=color;ctx.font='bold 66px Arial';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(text,w/2,h/2+3)
 })
 return flat(0xffffff,{map:tx,transparent:true,opacity:.88,depthWrite:false})
}
function field(group,map,oldGate=false,tone="white"){
 const W=map.width,H=map.height
 const tx=canvasMap(512,512,paintFloor)
 tx.wrapS=tx.wrapT=T.RepeatWrapping
 tx.repeat.set(W,H)
 const deck=mat(0xffffff,{map:tx,roughness:.89,metalness:.01})
 place(group,box(W+.008,.052,H+.008),mat('#151e28'),W*.5,-.0265,-H*.5)
 plane(group,W*.5,-H*.5,0,W,H,deck)
 const line=mat('#647784'),tape=mat('#9cabb2')
 for(const s of [0,1]){
   plane(group,W*.5,-s*H,.0003,W,.012,line)
   plane(group,s*W,-H*.5,.0003,.012,H,line)
 }
 for(let i=0;i<W;i+=.25)plane(group,i,-.018,.0004,.004,i%1===0?.044:.024,tape)
 for(let i=0;i<H;i+=.25)plane(group,.018,-i,.0004,i%1===0?.044:.024,.004,tape)
 const shadowMat=flat(0xffffff,{map:shadowMap(),transparent:true,opacity:.8,depthWrite:false})
 const feet=mat('#14202b',{metalness:.4}),pvc=mat(({white:'#e4e4e4',gray:'#868e96',sand:'#e9d09c'})[tone]||'#e4e4e4',{roughness:.69,metalness:.01})
 const shoe=mat('#9fbaff'),corner=mat('#ffdb5d'),foil=mat('#b9c6cd',{metalness:.7,roughness:.28})
 const white=mat('#edf0ee',{roughness:.51,metalness:.01})
 const posts=new Map(),gates=new Map()
 for(const item of map.objects){
   const holder=new T.Group();group.add(holder)
   holder.position.set(item.x,0,-item.y);holder.rotation.y=(item.angle||0)*rad
   const {width:w,height:h,radius:r}=item
   if(item.type==='start'){
     const startMap=canvasMap(512,384,(ctx,W,H)=>{
       ctx.strokeStyle='#91aba7aa';ctx.lineWidth=8
       for(const x of [10,W-10])for(const y of [10,H-10]){
        ctx.beginPath();ctx.moveTo(x+(x<W/2?1:-1)*67,y);ctx.lineTo(x,y);ctx.lineTo(x,y+(y<H/2?1:-1)*67);ctx.stroke()
       }
       ctx.fillStyle='#bbccc9ac'
       for(let j=0;j<6;j++)for(let i=0;i<2;i++)if((j+i)%2)ctx.fillRect(446+i*30,102+j*30,30,30)
     })
     plane(holder,0,0,.0002,.244,.183,flat(0xffffff,{map:startMap,transparent:true,depthWrite:false}))
   }
   if(item.type==='gate'){
     const strip=mat('#f6ad54',{emissive:'#4a2413',emissiveIntensity:.42})
     // Nominal opening is measured above the threshold. The observer-only
     // number plate and emissive status strips never enter sensor captures.
     const [run,crown,sill,edge,tube,depth]=oldGate?[.07049,.02291,.006,.001,.013,.0243]:[.080,.020,.004,0,.014,.024]
     const shoulder=h+sill
     const foot=new T.Shape()
     foot.moveTo(-run,0);if(edge)foot.lineTo(-run,edge)
     foot.lineTo(-crown,sill);foot.lineTo(crown,sill)
     if(edge)foot.lineTo(run,edge)
     foot.lineTo(run,0);foot.closePath()
     place(holder,new T.ExtrudeGeometry(foot,{depth:w+.054,bevelEnabled:false,steps:1}),shoe,0,0,-w/2-.027)
     for(const s of [-1,1]){
      const z=s*(w/2+tube/2)
      plane(holder,.016,z+.004,.0004,.142,.105,shadowMat)
      place(holder,box(depth,shoulder-.081,tube),pvc,0,(shoulder+.021)*.5,z)
      for(const [dx,lo,hi] of [[.064,0,.012],[.048,.012,.025],[.036,.025,.051]]){
        place(holder,box(dx,hi-lo,.019),shoe,0,(lo+hi)*.5,oldGate?z:s*(w/2+.0095))
      }
      place(holder,box(.0286,oldGate?.0454:.0478,.0178),corner,0,shoulder-(oldGate?.0073:.0061),oldGate?z:s*(w/2+.0089))
      place(holder,box(.0286,.0178,.030),corner,0,shoulder+(oldGate?.0065:.0089),s*(w/2-.015))
      for(const side of [-1,1])place(holder,box(.00035,.018,.010),strip,side*.01225,h*.70,z)
     }
     place(holder,box(depth,tube,w-.060),pvc,0,shoulder+tube*.5,0)
     place(holder,box(.025,.0135,.087),strip,0,shoulder+tube*.5,0)
     const outer=new T.Group();holder.add(outer);outer.rotation.y=Math.PI/2
     const plate=place(outer,box(.081,.042,.009),feet,0,h+.047,0)
     const badge=label(String(gates.size+1).padStart(2,'0'))
     for(const side of [-1,1]){
        const legend=place(outer,new T.PlaneGeometry(.073,.036),badge,0,h+.047,.0047*side)
        legend.rotation.y=side===1?0:Math.PI
     }
     gates.set(item.id,{strip,holder,plate})
   }
   if(item.type==='cylinder'){
    const shadow=plane(group,item.x,-item.y,.0004,r*3.45,r*2.92,shadowMat)
    place(holder,cyl(r,h,52),white,0,h/2,0)
    place(holder,cyl(r+.0003,.006,52),mat('#ccd5d8'),0,.007,0)
    place(holder,cyl(r+.0003,.003,52),foil,0,h-.008,0)
    place(holder,cyl(r*.965,.0008,52),mat('#f8f9f8'),0,h,0)
    const ring=place(holder,new T.RingGeometry(r*.88,r*.895,48),flat('#d2dbdf'),0,h+.00052,0)
    ring.rotation.x=-Math.PI/2
    for(const mesh of holder.children)mesh.position.y-=h*.5
    holder.position.y=h*.5
    posts.set(item.id,{holder,shadow,h,r})
   }
   if(item.type==='grid'){
    // Centre a clear opening on the patch origin, matching Optics.Cast.
    const period=item.pitch*64/51
    const g=canvasMap(128,128,(ctx,w,h)=>{
      ctx.fillStyle='#687c85';ctx.fillRect(0,0,w,h)
      ctx.fillStyle='#92a6aa';ctx.fillRect(9,9,w-18,h-18)
      ctx.fillStyle='#101b21';ctx.fillRect(13,13,w-26,h-26)
    })
    g.wrapS=g.wrapT=T.RepeatWrapping;g.repeat.set(item.length/period,w/period)
    g.offset.set((1-g.repeat.x)/2,(1-g.repeat.y)/2)
    plane(holder,0,0,.00045,item.length,w,mat(0xffffff,{map:g,metalness:.22}))
    for(const s of [-1,1]){
     plane(holder,0,s*w/2,.0006,item.length,.005,tape)
     plane(holder,s*item.length/2,0,.0006,.005,w,tape)
    }
   }
   if(item.type==='bump'){
     const hill=place(holder,curveHill(r,h),mat('#657681',{roughness:.98}),0,0,0)
     hill.rotation.x=-Math.PI/2
   }
 }
 return {posts,gates}
}
export class Stage {
 constructor(el,mini){
   this.container=el;this.mini=mini;this.active=true;this.mode='follow';this.garage=false
   this.dirty=true;this.frames=0;this.skipped=0
   this.world=new T.Scene()
   this.camera=new T.PerspectiveCamera(47,1,.003,30)
   this.world.background=new T.Color('#142331')
   this.world.fog=new T.FogExp2('#1d3040',.102)
   const hemi=new T.HemisphereLight(0xf0f7ff,0xb6babe,1.83)
   const sun=new T.DirectionalLight(0xfff2dd,2.24);sun.position.set(-3,7,2.5)
   const rim=new T.DirectionalLight(0xb5e3ff,1.72);rim.position.set(3,2,-3)
   this.world.add(hemi,sun,rim)
   this.group=new T.Group();this.rig=new T.Group();this.body=new T.Group();this.detail=new T.Group()
   this.world.add(this.group,this.rig,this.detail);this.rig.add(this.body)
   const g=canvasMap(512,512,(ctx,w,h)=>{
    const r=ctx.createRadialGradient(256,256,27,256,256,255);r.addColorStop(0,'#435569');r.addColorStop(.75,'#273c4d');r.addColorStop(1,'#142331')
    ctx.fillStyle=r;ctx.fillRect(0,0,w,h)
    ctx.strokeStyle='#64839452';ctx.lineWidth=1
    for(const d of [103,114,170,216]){ctx.beginPath();ctx.arc(256,256,d,0,Math.PI*2);ctx.stroke()}
    for(let i=0;i<144;i++){ctx.save();ctx.translate(256,256);ctx.rotate(i/72*Math.PI);ctx.fillStyle='#94b1c57d';ctx.fillRect(116,0,i%6===0?9:4,1);ctx.restore()}
   })
   plane(this.detail,0,0,-.0004,.58,.58,flat(0xffffff,{map:g}));this.detail.visible=false
   this.blob=plane(this.world,0,0,.0008,.219,.196,flat(0xffffff,{map:shadowMap(),transparent:true,depthWrite:false}))
   this.selector=new T.Box3Helper(new T.Box3(),0x72ffdd);this.selector.visible=false;this.world.add(this.selector)
   this.forceClear=true
   this.activateRenderer()
   new ResizeObserver(()=>this.resize()).observe(el)
 }
 activateRenderer(){
   try{
    this.renderer=new T.WebGLRenderer({antialias:true,powerPreference:'high-performance',alpha:false})
    this.renderer.setPixelRatio(Math.min(devicePixelRatio,1.5))
    this.renderer.outputColorSpace=T.SRGBColorSpace
    this.canvas=this.renderer.domElement
    this.controls=new OrbitControls(this.camera,this.canvas)
    this.controls.enableDamping=false;this.controls.minDistance=.074;this.controls.maxDistance=7
    this.controls.maxPolarAngle=Math.PI*.488
    this.controls.addEventListener('change',()=>this.dirty=true)
    this.controls.addEventListener('start',()=>{if(!this.garage&&this.mode!=='orbit'){this.mode='orbit';this.onMode?.('orbit')}})
    let start
    this.canvas.addEventListener('pointerdown',e=>start=[e.clientX,e.clientY])
    this.canvas.addEventListener('pointerup',e=>{
     if(!this.garage||!start||Math.hypot(start[0]-e.clientX,start[1]-e.clientY)>4||!this.model)return
     const rect=this.canvas.getBoundingClientRect(),ray=new T.Raycaster()
     ray.setFromCamera({x:2*(e.clientX-rect.left)/rect.width-1,y:1-2*(e.clientY-rect.top)/rect.height},this.camera)
     const hit=ray.intersectObject(this.model.root,true)[0]
     if(hit)this.onPick?.(hit.object.userData.component)
    })
   }catch(error){
    console.warn('WebGL unavailable, plan view enabled',error.message)
    this.canvas=document.createElement('canvas');this.ctx=this.canvas.getContext('2d')
   }
   this.container.prepend(this.canvas);this.canvas.className='stage-view';this.resize()
 }
 resize(){
   const {clientWidth:w,clientHeight:h}=this.container
   if(w<2||h<2)return
   if(this.renderer)this.renderer.setSize(w,h,false)
   else{this.canvas.width=w;this.canvas.height=h}
   this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.dirty=true
   if(this.model)this.draw()
 }
 load(map,model,cfg,legacyGates=false){
   clear(this.group)
   this.map=map;this.cfg=cfg
   const scene=field(this.group,map,legacyGates,cfg.policy.frameTone);this.posts=scene.posts;this.gates=scene.gates
   if(this.model&&this.model!==model)this.model.dispose()
   this.model=model;this.body.add(model.root);this.selector.visible=false
   this.last=null;this.dirty=true
   this.resetView()
 }
 resetView(){
  if(!this.controls||!this.map)return
  const W=this.map.width,H=this.map.height,x=W/2,z=-H/2,m=Math.max(H,W/this.camera.aspect)
  if(this.garage){
    const s=Math.max(.08,this.model.size.length())
    this.controls.target.set(0,this.model.size.y*.43,0)
    this.camera.position.set(.94*s,.85*s,.88*s);this.controls.maxDistance=Math.max(1,s*4)
    this.controls.minDistance=Math.min(s*.35,.072)
  }else{
    this.controls.maxDistance=10;this.controls.minDistance=.08
    if(this.mode==='top'){this.controls.target.set(x,0,z);this.camera.position.set(x,m*1.39,z+.001)}
    else if(this.mode==='orbit'){this.controls.target.set(x,0,z);this.camera.position.set(x-.64*m,m*.99,z+.99*m)}
    else if(this.last)this.follow(this.last.car)
  }
  this.controls.update();this.dirty=true
 }
 follow(c){
   if(!this.controls)return
   const a=c.yaw,s=Math.sin(a),k=Math.cos(a),y=c.z||0
   const off=this.camera.aspect<1?1.35:1
   this.camera.position.set(c.x-.363*k*off+.161*s,.243*off+y,-c.y+.363*s*off+.161*k)
   this.controls.target.set(c.x+.206*k-.037*s,.061+y,-c.y-.206*s-.037*k)
   this.controls.update()
 }
 viewpoint(mode){this.mode=mode;this.resetView();this.onMode?.(mode)}
 workshop(open){
   this.garage=open;this.detail.visible=open;this.group.visible=!open
   this.mini.hidden=open;this.selector.visible=false
   this.resetView()
   if(this.last)this.sync(this.last)
 }
 highlight(key){
   if(!this.garage)return
   const part=this.model.parts.find(p=>p.name===key)
   this.selector.visible=!!part
   this.selected=key
   if(part)this.selector.box.setFromObject(part.obj)
   this.dirty=true
 }
 sync(frame){
   this.last=frame
   if(!frame||!this.model)return
   const c=frame.car,b=this.cfg.car
   const l=c.wheels[0].angle,r=c.wheels[1].angle
   if(this.garage){
    const [a,z]=solve(b,this.steering||0)
    this.rig.position.set(-this.model.size.x*.5-this.model.measured.xmin,0,0)
    this.rig.rotation.set(0,0,0);this.body.position.set(0,0,0)
    this.model.pose(b,a,z,undefined,this.explode||0)
    this.blob.position.set(0,.0002,0)
    if(this.selected)this.highlight(this.selected)
   }else{
    this.model.pose(b,l,r,c.wheels.map(k=>k.theta),0,c.fan*frame.t*180)
    this.rig.position.set(c.x,b.cgz+c.z,-c.y)
    this.rig.rotation.set(c.roll,c.yaw,c.pitch,'YZX')
    this.body.position.set(-b.cg,-b.cgz,b.cgy)
    this.blob.position.set(c.x,.0008+c.z*.92,-c.y);this.blob.rotation.set(-Math.PI/2,c.yaw,0,'YXZ')
    for(const p of frame.posts||[]){
      const body=this.posts.get(p.id)
      if(!body)continue
      const {holder,shadow,h,r}=body
      holder.position.set(p.x,p.z??h/2,-p.y)
      if(p.qw!=null)holder.quaternion.set(p.qx,p.qy,p.qz,p.qw).normalize()
      else holder.rotation.set(0,p.phase||0,0)
      const axis=new V(0,1,0).applyQuaternion(holder.quaternion)
      const projection=Math.hypot(axis.x,axis.z)
      shadow.position.set(p.x,.0004,-p.y)
      shadow.rotation.set(-Math.PI/2,0,Math.atan2(-axis.z,axis.x))
      shadow.scale.x=1+projection*h/(3.45*r)
      shadow.visible=holder.position.y<h*.5*Math.abs(axis.y)+projection*r+.06
    }
    for(const [id,g] of this.gates){
      const live=id===frame.race.active
      g.strip.color.set(live?'#58e1bb':'#bdb3a5')
      g.strip.emissive.set(live?'#37a489':'#24130c')
      g.strip.emissiveIntensity=live?.87:.15
    }
    if(this.mode==='follow')this.follow(c)
   }
   this.dirty=true
 }
 plan(canvas,big=false){
   if(!this.map||!this.last)return
   const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height
   const{width:W,height:H}=this.map
   const s=Math.min((w-26)/W,(h-22)/H)
   ctx.fillStyle=big?'#213342':'#0b1727f2';ctx.fillRect(0,0,w,h)
   ctx.save();ctx.translate((w-s*W)/2,(h+s*H)/2);ctx.scale(s,-s)
   ctx.lineWidth=1.5/s;ctx.strokeStyle='#5c727f';ctx.strokeRect(0,0,W,H)
   const c=this.last.car
   for(const a of this.map.objects){
    const v=a.type==='cylinder'?this.last.posts.find(p=>p.id===a.id)||a:a
    ctx.save();ctx.translate(v.x,v.y);ctx.rotate((a.angle||0)*rad)
    if(a.type==='gate'){
      ctx.fillStyle=a.id===this.last.race.active?'#65e7c0':'#ff945c'
      ctx.fillRect(-.015,-a.width/2,Math.max(.03,3/s),a.width)
      for(const u of [-1,1])ctx.fillRect(-.04,u*a.width*.5-.022,.08,.046)
    }else if(a.radius){
      ctx.fillStyle=a.type==='cylinder'?(v.fallen?'#ffc579':'#eee'):'#5e7684'
      if(v.qw!=null&&v.tilt>1){
        const axis=new V(0,1,0).applyQuaternion(new T.Quaternion(v.qx,v.qy,v.qz,v.qw).normalize())
        const l=Math.hypot(axis.x,axis.z)*a.height
        ctx.rotate(Math.atan2(-axis.z,axis.x)-(a.angle||0)*rad)
        ctx.fillRect(-l*.5,-a.radius,l,2*a.radius)
        for(const sign of [-1,1]){ctx.beginPath();ctx.ellipse(sign*l/2,0,Math.max(.00001,Math.abs(axis.y)*a.radius),a.radius,0,0,Math.PI*2);ctx.fill()}
      }else{ctx.beginPath();ctx.arc(0,0,a.radius,0,Math.PI*2);ctx.fill()}
    }else if(a.type==='grid'){ctx.fillStyle='#617d88';ctx.fillRect(-a.length/2,-a.width/2,a.length,a.width)}
    ctx.restore()
   }
   ctx.translate(c.x,c.y);ctx.rotate(c.yaw);ctx.fillStyle='#6ef2d1'
   const R=Math.max(7/s,.069);ctx.beginPath();ctx.moveTo(R*1.55,0);ctx.lineTo(-R,-R);ctx.lineTo(-R*.6,0);ctx.lineTo(-R,R);ctx.closePath();ctx.fill()
   ctx.restore()
 }
 draw(){
  if(!this.dirty||!this.active||!this.last)return
  if(this.renderer)this.renderer.render(this.world,this.camera)
  else this.plan(this.canvas,true)
  if(!this.garage)this.plan(this.mini)
  this.dirty=false;this.frames++
 }
}
