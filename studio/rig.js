import sw from './rig-data.js'
import {rad,finite} from './geometry.js'

export const hasRig=b=>b.revision==='C'
export function checkRig(tilt,height){
 finite(tilt,-5,5,'支架俯仰角 °')
 if(!Number.isInteger(tilt*2))throw Error('支架俯仰角需取 0.5° 的整数倍')
 finite(height,8.5,10,'吸口离地 mm')
}
export function properties(camera,angle,h){
 checkRig(angle,h)
 const [a,b,c]=sw[camera][10+2*angle]
 // Lagrange basis for the three measured heights 8.5, 9 and 10 mm.
 const t=h-9
 return b.map((v,i)=>v+(a[i]-v)*t*(t-1)/.75+(c[i]-v)*t*(t+.5)/1.5)
}
function pitchPoint(d,angle){
 const x=d.x-.089,z=d.z-.059,co=Math.cos(angle*rad),si=Math.sin(angle*rad)
 d.x=.089+co*x-si*z;d.z=.059+si*x+co*z
 if(!d.yaw){d.pitch+=angle;return}
 // Rotate the calibrated frame about the physical transverse axle as well.
 const yaw=d.yaw*rad,pitch=d.pitch*rad,roll=d.roll*rad
 const u=Math.cos(yaw),v=Math.sin(yaw),w=Math.cos(pitch),r=Math.sin(pitch)
 const s=Math.sin(roll),t=Math.cos(roll)
 const x1=co*u*w-si*r,y1=v*w,z1=si*u*w+co*r
 const z2=si*(-v*t-u*r*s)+co*w*s,z3=si*(v*s-u*r*t)+co*w*t
 d.yaw=Math.atan2(y1,x1)/rad;d.pitch=Math.atan2(z1,Math.hypot(x1,y1))/rad;d.roll=Math.atan2(z2,z3)/rad
}
export function adjust(cfg,angle,height,mounts=null){
 const b=cfg.car,k=cfg.camera.kind
 if(!hasRig(b))throw Error('当前车模没有内置支架参数')
 const old=properties(k,b.rigTilt,b.clearance*1000),next=properties(k,angle,height)
 for(const [i,key] of ['mass','cg','cgy','cgz','ix','iy','iz'].entries())b[key]+=next[i]-old[i]
 const part=k==='CCD_LINE'?'LineCCD':'Analog'
 if(angle!==b.rigTilt)for(const d of cfg.devices){
   if(d.kind==='camera'&&(mounts?mounts[d.id]===part:d.id==='eye'))pitchPoint(d,angle-b.rigTilt)
 }
 b.rigTilt=angle;b.clearance=height*.001
 return cfg
}
