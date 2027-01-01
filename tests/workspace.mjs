// node tests/workspace.mjs • GateCar GC1 and the legacy dual-log format
import {strict as assert} from 'node:assert'
import {readFileSync} from 'node:fs'
import {align,pairExample} from '../studio/pairing.js'
import {parseHost} from '../studio/gc1.js'
const head='elapsed_ms,seq,t_ms,left_m_s,right_m_s,yaw_deg_s,battery_v,left_pwm,right_pwm\n'
const raw='GC1,0,4294967290,0,0,21,9,1,-1\nGC1,2,44,1,1,22,10,2,-2'
const a=parseHost(raw)
assert.equal(a.dropped,1)
assert.equal(a.rows[1].t,50)
assert.throws(()=>parseHost(raw.replace('GC1,2','GC1,0')),/序号/)
assert.throws(()=>parseHost(raw.replace('21,9','21,NaN')),/GC1/)
assert.throws(()=>parseHost(head),/有效行/)
for(const kind of ['ANALOG_VIDEO','CCD_LINE']){
 const cfg=JSON.parse(readFileSync(new URL('../models/NeedleMini/'+kind+'.json',import.meta.url)))
 const sim=pairExample(cfg,'sim')
 assert.equal(align(sim,pairExample(cfg,'obs'),cfg,2,.1).size,2048)
 let actual=head,ref='session,source,config,split,t_s,channel,unit,value,status,latency_ms,scenario\n'
 for(let i=0;i<50;i++){
   ref+='a,sim,'+kind+',fit,'+i/20+',imu,deg/s,'+i+',ok,1,turn\n'
   actual+=[i*50,i,i*50+3000,.2,.21,i+.1,10,1024,-600].join(',')+'\n'
 }
 const paired=align(ref,actual,cfg)
 assert.equal(paired.source,'synthetic')
 assert.equal(paired.pairing.gc1.frames,50)
 assert.equal(paired.pairing.unmatched,0)
 assert.equal(align(ref,actual,cfg,0,1,true).source,'real')
 assert.throws(()=>align(ref.replaceAll('imu,deg/s','eye,gray8'),actual,cfg),/IMU/)
 console.log(kind,'PASS GC1 parse, wrap, gaps, source separation and 50 paired observations')
}
