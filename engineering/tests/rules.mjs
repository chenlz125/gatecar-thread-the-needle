import {strict as assert} from 'node:assert'
import {readFileSync} from 'node:fs'
import {validateConfig,fixCourse} from '../plugin/studio/geometry.js'
import {setCourseRules,parseRoutes,heatData,fieldPractice,preserveDraw} from '../plugin/studio/rules.js'
import {Replay} from '../plugin/studio/playback.js'
const meta={
 config:JSON.parse(readFileSync('work/plugin/models/NeedleMini/ANALOG_VIDEO.json','utf8')),
 blocks:[[0,20,0,0,0]],events:[]
}
const sample=async events=>{
 const payload=new TextEncoder().encode(JSON.stringify({...meta,events}))
 return Replay.open(new Blob([new Uint32Array([0x33524d4e,payload.length,0]),payload]))
}
assert.equal((await sample([])).palWidthAt(0),320)
const widths=await sample([[0,160],[0,80],[4,160],[11,320]].map(([tick,n])=>({tick,type:'pal',id:'',detail:String(n)})))
assert.deepEqual([0,3,4,11,17,3,0].map(t=>widths.palWidthAt(t)),[80,80,160,320,320,80,80])
assert.equal(widths.config.camera.palWidth,320)
console.log('PASS PAL playback, repeated changes at tick zero and backward seeking')
for(const kind of ['CCD_LINE','ANALOG_VIDEO']){
 const cfg=JSON.parse(readFileSync('work/plugin/models/NeedleMini/'+kind+'.json','utf8'))
 const map=cfg.map
 if(kind==='ANALOG_VIDEO'){
  delete cfg.camera.palWidth
  validateConfig(cfg);assert.equal(cfg.camera.palWidth,320)
  for(const w of [80,160,320]){cfg.camera.palWidth=w;validateConfig(cfg)}
  for(const w of [0,120,240,640,'80']){
   cfg.camera.palWidth=w;assert.throws(()=>validateConfig(cfg),/PAL/)
  }
  cfg.camera.palWidth=320
 }
 map.gate_order=['gate-2','gate-1','gate-3']
 cfg.map=fixCourse(map)
 assert.deepEqual(cfg.map.objects.filter(t=>t.type==='gate').map(t=>t.id),map.gate_order)
 setCourseRules(cfg,true)
 validateConfig(cfg)
 assert.equal(cfg.policy.training,false)
 assert.equal(cfg.policy.routeMode,'draw')
 const field=structuredClone(cfg)
 const of=kind=>field.map.objects.find(o=>o.type===kind)
 const gate=of('gate'),post=of('cylinder'),mesh=of('grid'),hill=of('bump')
 for(const [k,v] of [['radius',.099],['height',.201],['leanDeg',15]]){
  const nominal=post[k];post[k]=v
  assert.throws(()=>validateConfig(field),/圆柱/)
  assert.equal(preserveDraw(cfg,field.map),false)
  const training=structuredClone(field);setCourseRules(training,false);validateConfig(training)
  post[k]=nominal
 }
 Object.assign(hill,{x:gate.x-.27,y:gate.y})
 Object.assign(mesh,{x:gate.x+.24,y:gate.y,length:.23,width:.16,angle:27})
 for(const pitch of [.004,.010]){mesh.pitch=pitch;validateConfig(field)}
 for(const pitch of [.003,.011]){mesh.pitch=pitch;assert.throws(()=>validateConfig(field),/孔径/)}
 Object.assign(mesh,{pitch:.008,length:.78,width:.43})
 Object.assign(post,{x:gate.x,y:gate.y+.6})
 validateConfig(field)
 post.y-=.001
 assert.throws(()=>validateConfig(field),/外缘/)
 const routes=parseRoutes('G1 G1 G3 2\n gate-3，G2，1，3',cfg.map)
 assert.deepEqual(routes,[['gate-2','gate-2','gate-3','gate-1'],['gate-3','gate-1','gate-2','gate-3']])
 cfg.policy.routes=routes
 validateConfig(cfg)
 const moved=structuredClone(cfg.map)
 moved.objects[1].x+=.04
 assert.equal(preserveDraw(cfg,moved),true)
 moved.objects[1].id='different'
 assert.equal(preserveDraw(cfg,moved),false)
 assert.throws(()=>parseRoutes('1 1 2\n2 3 4',cfg.map))
 for(const change of [{routes:[routes[0],routes[0]]},{routes:[['absent']]},{routes:[[],[]]},{routes:[['gate-1'],['gate-2','gate-1']]},{visits:121},{seed:1.5},{beamMm:9},{frameTone:'none'},{legacy:true}]){
  const bad=structuredClone(cfg);Object.assign(bad.policy,change)
  assert.throws(()=>validateConfig(bad),JSON.stringify(change))
 }
 for(const mut of [o=>o[1].x=.57,o=>o[2].height=.36,o=>o[2].x=o[1].x,o=>o[4].x=o[1].x,o=>o.pop()&&o.splice(1,1)]){
  const bad=structuredClone(cfg);mut(bad.map.objects);assert.throws(()=>validateConfig(bad))
 }
 const app={cfg,frame:{tick:611,t:3.055,race:{ended:true,finish:'timeout',startTick:0,stopTick:611,penalty:30}},events:[]}
 assert.equal(heatData(app).scoreSeconds,null)
 app.frame.race.finish='complete'
 assert.equal(heatData(app).scoreSeconds,33.055)
 app.frame.drive={speed:.45,steer:0,fan:0}
 assert.deepEqual(heatData(app).inputs,{speed:.45,steer:0,fan:0})
 setCourseRules(cfg,false,true)
 assert.equal(cfg.policy.routes.length,0)
 for(const key of ['routes','routeMode','beamMm','visits','interruptions','frameTone'])delete cfg.policy[key]
 assert.equal(validateConfig(cfg).policy.routeMode,'practice')
 for(const k of ['flat','frontHill','rearHill','frontGrid','rearGrid','both','reverse']){
  const map=fieldPractice(k)
  assert.equal(map.objects.filter(a=>a.type==='gate').length,2)
  assert.equal(map.objects[0].angle,k==='reverse'?180:0)
  validateConfig({...cfg,map})
 }
 console.log(kind,'PASS rules, file numbering, rejection, old projects, scoring and gate exercises')
}
