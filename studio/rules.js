// R22. Reusable visits are separate from the physical layout's unique gate_order.
const gates=map=>map.objects.filter(o=>o.type==='gate')
const near=(x,y)=>Math.abs(x-y)<1e-8
const integer=(n,l,h,label)=>{
 if(!Number.isInteger(n)||n<l||n>h)throw Error(label+'须为 '+l+' 至 '+h+' 的整数')
}
export function setCourseRules(cfg,draw,ordered=false){
 Object.assign(cfg.policy,{routeMode:draw?'draw':'practice',training:!draw&&ordered,first:ordered&&!draw?0:-1,legacy:false,routes:[],visits:0})
 return cfg
}
export function gateNumbers(map){
 return new Map(gates(map).map((g,i)=>[g.id,'G'+(i+1)]))
}
export function parseRoutes(text,map){
 const list=gates(map),ids=gateNumbers(map)
 return text.split(/\r?\n/).map(l=>l.trim()).filter(Boolean).map((l,i)=>l.split(/[\s,，、→]+/).filter(Boolean).map(word=>{
   const match=word.match(/^g?([1-9]\d*)$/i)
   const id=match?list[Number(match[1])-1]?.id:word
   if(!ids.has(id))throw Error('第 '+(i+1)+' 条路线找不到门 '+word)
   return id
 }))
}
function shape(v){
 const a=v.angle*Math.PI/180,c=Math.cos(a),s=Math.sin(a)
 const x=v.type==='gate'?.08:v.length/2,y=v.width/2+(v.type==='gate'?.027:0)
 return {axes:[[c,s],[-s,c]],span:(u,v)=>Math.abs(u*c+v*s)*x+Math.abs(v*c-u*s)*y}
}
function overlaps(a,b){
 const x=shape(a),y=shape(b)
 return [...x.axes,...y.axes].every(([u,v])=>Math.abs((a.x-b.x)*u+(a.y-b.y)*v)<=x.span(u,v)+y.span(u,v)+1e-8)
}
function checkField(map){
 const gs=gates(map),posts=map.objects.filter(t=>t.type==='cylinder')
 integer(gs.length,3,10,'规则赛实体门数')
 for(const item of map.objects){
  if(item.type==='start')continue
  const {x,y,type,id}=item
  const g=type==='gate',s=g||type==='grid'?shape(item):null
  const gap=Math.min(Math.min(x,map.width-x)-(s?s.span(1,0):item.radius),Math.min(y,map.height-y)-(s?s.span(0,1):item.radius))
  if(g&&(!near(item.height,item.width)||![.27,.36].some(w=>near(w,item.width))))throw Error(id+' 请用 270 或 360 mm 方形净空')
  if(g&&gap<.5-1e-8)throw Error(id+' 门体外缘离场边不足 50 cm')
  if(gap< -1e-8)throw Error(id+' 超出场地')
  if(type==='cylinder'&&(!near(item.radius,.10)||!near(item.height,.20)||!near(item.leanDeg??0,0)))throw Error(id+' 规则赛请直立放置直径 20 cm、高 20 cm 的白色圆柱。调整初倾或尺寸请切换到训练。')
  if(type==='bump'&&(!near(item.radius,.125)||!near(item.height,.015)))throw Error(id+' 请用标称直径 250 mm、高 15 mm 的矮丘')
  if(type==='grid'&&!(item.pitch>=.004&&item.pitch<=.01))throw Error(id+' 栅格孔径应为 4–10 mm')
 }
 for(const [i,g] of gs.entries()){
   if(gs.slice(i+1).some(t=>overlaps(g,t)))throw Error(g.id+' 与另一门体重叠')
   if(posts.some(p=>Math.hypot(g.x-p.x,g.y-p.y)-p.radius<.5-1e-8))throw Error(g.id+' 门中心距圆柱外缘不足 50 cm')
 }
 for(const [i,p] of posts.entries()){
   if(posts.slice(i+1).some(t=>Math.hypot(p.x-t.x,p.y-t.y)<p.radius+t.radius-1e-8))throw Error(p.id+' 与另一圆柱重叠')
 }
}
export function checkRules(cfg){
 const p=cfg.policy
 for(const [key,value] of Object.entries({routeMode:'practice',routes:[],visits:0,beamMm:10,frameTone:'white',interruptions:true})){
   if(p[key]===undefined)p[key]=value
 }
 if(!['practice','draw'].includes(p.routeMode)||typeof p.interruptions!=='boolean'||!['white','gray','sand'].includes(p.frameTone))throw Error('规则或门框设置无效')
 integer(p.seed,-2147483648,2147483647,'种子')
 integer(p.visits,0,120,'穿门次数')
 if(!Array.isArray(p.routes)||p.routes.length>60)throw Error('预排路线最多 60 条')
 if(!Number.isFinite(p.beamMm))throw Error('计时光束高度无效')
 if(p.routeMode!=='draw')return
 if(p.legacy)throw Error('规则赛不能启用旧版推柱罚时')
 checkField(cfg.map)
 if(p.beamMm<10||p.beamMm>Math.min(...gates(cfg.map).map(g=>g.height*1000)))throw Error('光束距坡顶至少 10 mm，且不能高于门洞')
 const ids=gateNumbers(cfg.map),seen=new Set()
 for(const [i,row] of p.routes.entries()){
   const label='路线 '+(i+1)
   if(!Array.isArray(row)||!row.length||row.length>120)throw Error(label+' 需含 1–120 次穿门')
   if(row.length!==p.routes[0].length)throw Error('各条路线的穿门次数须相同')
   if(!row.every(id=>ids.has(id)))throw Error(label+' 含不存在的门')
   const k=JSON.stringify(row)
   if(seen.has(k))throw Error(label+' 与前一条路线重复')
   seen.add(k)
 }
}
export function eligible(map){
 try{checkField(map);return true}catch{return false}
}
export function preserveDraw(cfg,map){
 if(cfg.policy.routeMode!=='draw'||!eligible(map))return false
 const ids=gateNumbers(cfg.map),next=gateNumbers(map)
 return ids.size===next.size&&[...ids.keys()].every(id=>next.has(id))
   &&cfg.policy.beamMm<=Math.min(...gates(map).map(g=>g.height*1000))
}
export function freshSeed(seed){
 let n
 do{n=crypto.getRandomValues(new Uint32Array(1))[0]&0x7fffffff}while(n===Math.abs(seed))
 return n
}
export function heatData(app){
 const {cfg,frame:f}=app,r=f.race,p=cfg.policy
 const from=r.startTick??0,to=r.stopTick>=0?r.stopTick:f.tick
 const seconds=(to-from)/200,done=r.finish==='complete'&&r.ended
 return {schema:'needle.heat.v1',course:cfg.map.name,source:cfg.car.source,camera:cfg.camera.kind,drive:cfg.physics.driveAxle,
  routeMode:p.routeMode,seed:p.seed,routeSource:p.routeMode!=='draw'?'practice':p.routes?.length?'provided':'generated',
  beamMm:p.routeMode==='draw'?p.beamMm:null,frameTone:p.frameTone,interruptions:p.interruptions,sensorPreset:p.competition,
  gates:gates(cfg.map).map(({id,width,height})=>({id,width,height})),tickHz:200,seconds,inputs:structuredClone(f.drive||{}),
  scoreSeconds:done?((to-from)+r.penalty*200)/200:null,race:structuredClone(r),events:app.events.filter(e=>e.tick<=f.tick)}
}
// A second gate lets training continue after clearing the first, including the exit terrain.
export const exerciseNames={flat:'平地基线',frontHill:'门前矮丘',rearHill:'门后矮丘',frontGrid:'门前栅格',rearGrid:'门后栅格',both:'前丘后栅格',reverse:'反向穿门'}
export function fieldPractice(kind){
 if(!Object.hasOwn(exerciseNames,kind))throw Error('门区工况无效')
 const flip=kind==='reverse',x=v=>flip?4-v:v
 const objects=[{type:'start',id:'start',x:x(.40),y:1.5,angle:flip?180:0},
 ...[1.55,3.18].map((v,i)=>({type:'gate',id:'gate-'+(i+1),x:x(v),y:1.5,angle:0,width:.27,height:.27}))]
 if(['frontHill','rearHill','both'].includes(kind))objects.push({id:'hill',type:'bump',x:kind==='rearHill'?1.755:1.345,y:1.5,angle:0,radius:.125,height:.015})
 if(['frontGrid','rearGrid','both'].includes(kind))objects.push({id:'grid',type:'grid',x:kind==='frontGrid'?1.22:1.88,y:1.5,angle:0,length:.5,width:.33,pitch:.008})
 return {environment:'open_field',width:4,height:3,name:'门区试验 · '+exerciseNames[kind],objects}
}
