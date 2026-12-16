import {strict as assert} from 'node:assert'
import {readFileSync,writeFileSync,existsSync} from 'node:fs'
import {align,pairExample} from '../plugin/studio/pairing.js'
import {calibrate} from '../plugin/studio/calibration.js'
for(const kind of ['CCD_LINE','ANALOG_VIDEO']){
 const cfg=JSON.parse(readFileSync('work/plugin/models/NeedleMini/'+kind+'.json','utf8'))
 const left=pairExample(cfg,'sim'),right=pairExample(cfg,'obs')
 const dir='work/plugin/sdk/templates/'
 writeFileSync(dir+kind+'-sim.csv',left)
 writeFileSync(dir+kind+'-observed-synthetic.csv',right)
 writeFileSync(dir+'double-log-blank.csv',pairExample(cfg,'sim',true))
 const r=align(left,right,cfg,2,.01)
 assert.equal(r.size,2048);assert.equal(r.changes.length,16)
 assert.equal(r.pairing.unmatched,0)
 assert(r.pairing.maxMs<1e-6)
 assert.deepEqual(calibrate(r.pairing.csv,cfg).changes,r.changes)
 const lines=right.trimEnd().split('\r\n')
 lines.splice(3,1)
 const missing=align(left,lines.join('\n'),cfg,2,.01)
 assert.equal(missing.size,2047);assert.equal(missing.pairing.left,1)
 assert.throws(()=>align(left,right,cfg,10,0),/未匹配/)
 assert.throws(()=>align(left,right.replace(',synthetic,',',real,'),cfg),/source/)
 assert.throws(()=>align(left,right.replace(',fit,',',verify,'),cfg),/轮|验证/)
 assert.throws(()=>align(left,right.replace(',gray8,',',mm,'),cfg),/unit/)
 assert.throws(()=>align(left,right,cfg,0,-1),/容差/)
 cfg.devices[0].gain=1.15;cfg.devices[0].bias=-6
 const adjusted=align(left,right,cfg,2,.01)
 assert(Math.abs(adjusted.changes[0].update.gain-1.15*1.025)<1e-6)
 assert.deepEqual(calibrate(adjusted.pairing.csv,cfg).changes,adjusted.changes)
 const sample='work/reports/topple/'+kind+'-reference.csv'
 if(existsSync(sample)){
  const actual=readFileSync(sample,'utf8')
  const x=align(actual,actual.replaceAll(',sim,',',synthetic,'),cfg,0,.01)
  assert(x.size>1000&&!x.pairing.unmatched)
  console.log(kind,'player exported',x.size,'matches')
 }
 console.log(kind,r.size,'matched, missing, invalid units, split isolation, offset, configured baseline passed')
}
