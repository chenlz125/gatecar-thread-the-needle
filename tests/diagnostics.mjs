import assert from 'node:assert/strict'
import {Trace,Source} from '../studio/signals.js'
import {inspect,compareRuns,outputCSV} from '../studio/evidence.js'
const log=new Source()
await log.feed(['t_ms,left,right,seq','0,80,100,0','CCD1,0,1500,'+Buffer.alloc(1500).toString('base64'),'5,0,0,1'])
const trace=log.finish()
assert.equal(trace.images[0].w,1500)
assert.equal(inspect(trace).counts.dark,1)
const bad=new Source()
await assert.rejects(()=>bad.feed(['CCD1,5,1501,'+Buffer.alloc(1501).toString('base64')]))
const t=new Trace('faults')
for(let i=0;i<90;i++){
  const n=i>=40?i+10:i
  t.add({t:n*5,seq:n,left:i<16?0:1200,right:i<16?0:2,steer:-8,speed:0,target:1,battery:i<15?7.6:6,
       passed:i<30?0:1,penalty:i<44?0:3,contact:i===52?1:0,gz:i>60?2010:0})
}
const r=inspect(t)
for(const code of ['loss','offset','open','reverse','gap','voltage','pass','penalty','contact','stalled','imu'])assert(r.counts[code],code)
assert.equal(r.entries.find(e=>e.code==='gap').t,250)
assert.equal(r.counts.gap,1)
assert.equal(r.counts.loss,1)
const empty=new Trace('empty')
for(let i=0;i<100;i++)empty.add({t:i*5,speed:0})
assert.equal(inspect(empty).total,0)
const a={values:[[0,1,3,2],[5,1,4,2],[10,1,5,2]]}
const b={values:[[0,1,3,2],[5,.5,-4,2],[10,.1,-5,2]]}
const {first,cols}=compareRuns([a,b])
assert.equal(first,1)
assert.equal(cols[1].peak,10)
assert.equal(cols[1].peakTime,10)
assert(Math.abs(cols[1].rms-Math.sqrt(164/3))<1e-6)
assert.equal(compareRuns([a,a]).first,null)
assert.equal(compareRuns([a]).first,null)
assert.throws(()=>compareRuns([a,{values:[[0,1,3,2]]}]))
assert.throws(()=>compareRuns([a,{values:[[3,1,3,2],...a.values.slice(1)]}]))
assert.equal(outputCSV([a,b]).split('\r\n')[2],'5,1,4,2,0.5,-4,2')
console.log('PASS CCD, missing channels, 11 event types, A/B first difference and CSV')
