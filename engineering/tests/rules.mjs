import {strict as assert} from 'node:assert'
import {readFileSync} from 'node:fs'
import {validateConfig,fixCourse} from '../plugin/studio/geometry.js'
import {setCourseRules,parseRoutes,heatData,fieldPractice,preserveDraw} from '../plugin/studio/rules.js'
for(const kind of ['CCD_LINE','ANALOG_VIDEO']){
 const cfg=JSON.parse(readFileSync('work/plugin/models/NeedleMini/'+kind+'.json','utf8'))
 const map=cfg.map
 map.gate_order=['gate-2','gate-1','gate-3']
 cfg.map=fixCourse(map)
 assert.deepEqual(cfg.map.objects.filter(t=>t.type==='gate').map(t=>t.id),map.gate_order)
 setCourseRules(cfg,true)
 validateConfig(cfg)
 assert.equal(cfg.policy.training,false)
 assert.equal(cfg.policy.routeMode,'draw')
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
