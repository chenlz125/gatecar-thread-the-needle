// Visual diagnostics only. No field geometry or target coordinates are read here.
export function analyze({w,h,gray},threshold=148,dark=false){
 if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||gray.length!==w*h||w*h>76800)throw Error('图像尺寸异常')
 const mask=new Uint8Array(gray.length),seen=new Uint8Array(gray.length)
 let count=0
 for(let i=0;i<gray.length;i++){mask[i]=Number((gray[i]>=threshold)!==dark);count+=mask[i]}
 const queue=new Int32Array(gray.length),parts=[]
 for(let i=0;i<mask.length;i++){
   if(!mask[i]||seen[i])continue
   let x0=w,x1=-1,y0=h,y1=-1,end=1
   queue[0]=i;seen[i]=1
   function add(k){if(mask[k]&&!seen[k]){queue[end++]=k;seen[k]=1}}
   for(let q=0;q<end;q++){
     const k=queue[q],x=k%w,y=Math.floor(k/w)
     x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y)
     if(x)add(k-1)
     if(x<w-1)add(k+1)
     if(y)add(k-w)
     if(y<h-1)add(k+w)
   }
   const width=x1-x0+1,height=y1-y0+1
   if(end<Math.max(2,w*h*.0015)||width>w*.92||end>w*h*.88)continue
   const density=end/(width*height)
   const type=h===1?'亮段':width>w*.14&&height>h*.12&&density<.56?'门框候选':
     height>h*.11&&width>=w*.045&&density>.55?'白柱候选':'轮廓'
   parts.push({x0,x1,y0,y1,width,height,type,area:end})
 }
 parts.sort((a,b)=>b.area-a.area)
 const center=(w-1)*.5,path=[]
 const min=Math.max(1,Math.floor(w*.015))
 for(let y=h-1;y>=0;y--){
   const spans=[]
   for(let x=0;x<w;){
     if(!mask[y*w+x]){x++;continue}
     const lo=x
     while(x<w&&mask[y*w+x])x++
     if(x-lo>=min&&x-lo<w*.92)spans.push({lo,hi:x-1,n:x-lo})
   }
   if(!spans.length)continue
   const l=spans.filter(s=>s.hi<center).at(-1),r=spans.find(s=>s.lo>center)
   const big=spans.reduce((a,b)=>a.n>=b.n?a:b)
   const pair=l&&r&&Math.max(l.n,r.n)<3*Math.min(l.n,r.n)&&r.lo-l.hi>=w*.08
   path.push({x:pair?(l.hi+r.lo)/2:(big.lo+big.hi)/2,y})
 }
 let target=null
 if(path.length){
   const y=(h-1)*.57
   const near=path.reduce((a,b)=>Math.abs(a.y-y)<=Math.abs(b.y-y)?a:b)
   const band=path.filter(p=>Math.abs(p.y-near.y)<=h*.06).map(p=>p.x).sort((a,b)=>a-b)
   target={x:band[band.length>>1],y:near.y}
 }
 return {mask,parts:parts.slice(0,12),target,path,ratio:count/gray.length,deviation:target?(center-target.x)/Math.max(center,1):undefined}
}
function marker(c,x,y,r,color){
 c.strokeStyle=color;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.stroke()
 c.fillStyle=color;c.beginPath();c.arc(x,y,r*.28,0,Math.PI*2);c.fill()
}
export function paint(canvas,pic,r,mode,steer,reported){
 const {w,h,gray}=pic
 const line=h===1,W=640,H=line?220:Math.max(120,Math.round(640*h/w))
 canvas.width=W;canvas.height=Math.min(540,H)
 const c=canvas.getContext('2d'),sx=canvas.width/w,sy=canvas.height/h
 const px=x=>(x+.5)*sx,py=y=>(y+.5)*sy
 const src=document.createElement('canvas');src.width=w;src.height=h
 const ctx=src.getContext('2d'),image=ctx.createImageData(w,h)
 for(let i=0;i<gray.length;i++){
   const v=mode===1?r.mask[i]*255:gray[i]
   image.data[4*i]=image.data[4*i+1]=image.data[4*i+2]=v
   image.data[4*i+3]=255
 }
 ctx.putImageData(image,0,0)
 c.imageSmoothingEnabled=false
 c.fillStyle='#0a1925';c.fillRect(0,0,W,canvas.height)
 c.drawImage(src,0,0,W,line?48:canvas.height)
 c.lineWidth=2.5
 if(line){
   c.strokeStyle='#56dcca';c.beginPath()
   const wave=mode===1?r.mask:gray
   wave.forEach((v,i)=>c.lineTo(px(i),H-10-v*(H-70)/(mode===1?1:255)));c.stroke()
 }
 if(mode===2){
   c.font='bold 19px sans-serif'
   r.parts.forEach((p,i)=>{
     const col=p.type==='白柱候选'?'#ffc15b':p.type==='门框候选'?'#5ef5cc':'#65c1ff'
     c.strokeStyle=col;c.strokeRect(p.x0*sx,p.y0*sy,p.width*sx,p.height*sy)
     if(i<5){
       const x=Math.min(p.x0*sx,W-98),y=Math.max(p.y0*sy,26)
       c.fillStyle='#0c1d2ac9';c.fillRect(x,y-24,98,25)
       c.fillStyle=col;c.fillText(p.type,x+2,y-4)
     }
   })
 }
 if(mode===3){
   c.setLineDash([9,9]);c.strokeStyle='#e4eff9';c.beginPath();c.moveTo(W/2,0);c.lineTo(W/2,canvas.height);c.stroke();c.setLineDash([])
   c.strokeStyle='#4af5c0';c.beginPath()
   let prev
   for(const p of r.path){
     if(prev&&Math.abs(p.y-prev.y)<=2)c.lineTo(px(p.x),py(p.y))
     else c.moveTo(px(p.x),py(p.y))
     prev=p
   }
   c.stroke()
   if(r.target)marker(c,px(r.target.x),py(r.target.y),13,'#4af5c0')
   if(Number.isFinite(steer)){
     const dx=-Math.max(-1,Math.min(1,steer/32))*W*.38,x=W/2+dx,y=canvas.height*.55
     c.strokeStyle='#ffb552';c.lineWidth=5;c.beginPath();c.moveTo(W/2,canvas.height)
     c.quadraticCurveTo(W/2,canvas.height*.76,x,y);c.stroke()
     const a=Math.atan2(-canvas.height*.21,dx)
     c.beginPath();c.moveTo(x,y)
     for(const b of [a+.52,a-.52]){c.lineTo(x-18*Math.cos(b),y-18*Math.sin(b));c.moveTo(x,y)}
     c.stroke()
   }
   if(reported&&reported.x>=0&&reported.y>=0&&reported.x<w&&reported.y<h)marker(c,px(reported.x),py(reported.y),15,'#fb78dc')
 }
}
