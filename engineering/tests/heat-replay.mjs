// Run after rulesworld.py. Optionally pass older .nmr files for compatibility checks.
import {strict as assert} from 'node:assert'
import {readFileSync} from 'node:fs'
import {basename} from 'node:path'
import {Replay} from '../plugin/studio/playback.js'
import {heatData} from '../plugin/studio/rules.js'
const open=p=>Replay.open(new File([readFileSync(p)],basename(p)))
for(const name of ['ANALOG_VIDEO-heat','CCD_LINE-heat','return','penalty','timeout','exercise']){
 const file='work/reports/R22/'+name
 const ref=JSON.parse(readFileSync(file+'.json','utf8'))
 const trace=await open(file+'.nmr')
 const cfg=trace.config,events=trace.events
 assert.equal(trace.duration,ref.ticks)
 assert.equal(trace.legacyGates,false)
 const start=await trace.at(0)
 assert.equal(start.race.ended,false)
 assert.equal(start.race.planned.length,0)
 assert.equal(events[0].tick,0)
 for(const t of new Set([0,trace.duration,...events.map(e=>e.tick),...events.map(e=>Math.max(0,e.tick-1))])){
   const frame=await trace.at(t)
   const heat=heatData({cfg,frame,events})
   assert(heat.events.every(e=>e.tick<=t))
   if(t<trace.duration){
    assert.equal(heat.scoreSeconds,null)
    assert.deepEqual(frame.race.planned,[])
   }
   const valid=events.filter(e=>e.tick<=t&&['pass','repeat'].includes(e.type)).map(e=>e.id)
   assert.equal(frame.race.completed,valid.length)
   assert.equal(frame.race.penalty,events.filter(e=>e.tick<=t).reduce((a,e)=>a+e.add,0))
   if(frame.race.routeMode==='draw')assert.deepEqual(frame.race.passed,valid)
 }
 const last=await trace.at(trace.duration)
 assert.deepEqual(last.race,ref.race)
 const score=heatData({cfg,frame:last,events}).scoreSeconds
 assert.equal(score,name==='timeout'?null:(trace.duration+200*ref.race.penalty)/200)
 assert.equal(last.race.active,'')
 console.log('PASS',name,ref.ticks,'steps,',events.length,'events, score',score)
}
for(const file of process.argv.slice(2)){
 const rec=await open(file),cfg=rec.config
 assert.equal(rec.legacyGates,true)
 assert.equal(cfg.policy.routeMode,'practice')
 assert.equal(cfg.physics.driveAxle,'rear')
 for(const t of [rec.duration,0,Math.floor(rec.duration/2),rec.duration]){
   const frame=await rec.at(t)
   assert.equal(t,frame.tick)
   assert(Number.isFinite(frame.car.x))
   assert(Math.abs(heatData({cfg,frame,events:rec.events}).seconds-t/200)<1e-6)
 }
 console.log('PASS historical',cfg.recording?.version,basename(file),rec.duration,'steps')
}
