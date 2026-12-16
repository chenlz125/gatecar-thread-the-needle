import {readFileSync,writeFileSync} from 'node:fs'
import {strict as assert} from 'node:assert'
import {benchCSV,identify} from '../plugin/studio/bench.js'
import {calibrate} from '../plugin/studio/calibration.js'
const compare=(n,m)=>assert(Math.abs(n-m)<1e-9,[n,m])
const path='work/plugin/sdk/templates/'
for(const kind of ['CCD_LINE','ANALOG_VIDEO']){
 const cfg=JSON.parse(readFileSync('work/plugin/models/NeedleMini/'+kind+'.json','utf8'))
 const raw=benchCSV(cfg,true),blank=benchCSV(cfg)
 writeFileSync(path+kind+'-bench.csv',blank)
 writeFileSync(path+kind+'-bench-synthetic.csv',raw)
 const orig=JSON.stringify(cfg),res=identify(raw,cfg)
 assert.equal(res.changes.length,17)
 assert.equal(orig,JSON.stringify(cfg))
 const p=res.next.physics
 compare(p.rollRadius,.01575)
 compare(res.next.car.r,.016);compare(res.next.car.mass,kind==='CCD_LINE'?.265:.268)
 compare(p.leftGain,(19-.6)/18);compare(p.rightGain,(16.8+.6)/18)
 compare(p.zeroDeg,.6);compare(p.postDamp,.028/(.28*.087));compare(p.postMu,(.32-.08*.1)/(.087*9.80665))
 compare(p.bounce,.16);assert(p.postRoll>0&&p.postRoll<.1)
 compare(p.meshMu,.6);compare(p.mu,1.08)
 compare(p.fanN,.94/.85**2);compare(p.meshLeak,1-.15/.94)
 compare(p.servoTau,.046);compare(p.fanTau,.132)
 assert.equal(res.next.calibration.source,'synthetic')
 assert.deepEqual(calibrate(res.bench.converted,cfg).next,res.next)
 let lines=raw.trim().split('\r\n')
 const sub=identify([lines[0],lines[2]].join('\n'),cfg)
 assert.equal(sub.changes.length,1)
 assert.equal(sub.next.physics.zeroDeg,cfg.physics.zeroDeg)
 let failures=0
 for(const corrupt of [blank,raw.replace('mass_g','wrong'),raw.replace('1.35','-10'),raw.replace(',.56,',',-1,').replace(',0.56,',',-1,'),raw.replace('0.08,0.36','0.08,0.08'),raw.replace(',18,',',-18,'),raw.replace(',synthetic,',',real,'),raw.replace('roll,','nosuch,'),lines.concat(lines[2]).join('\r\n')]){
  assert.throws(()=>identify(corrupt,cfg),/行/)
  failures++
 }
 console.log(kind,'bench',res.bench.rows.length,'observations',res.changes.length,'estimates',failures,'invalid inputs stopped')
 writeFileSync('work/reports/'+kind+'-bench-check.json',JSON.stringify({tested:'synthetic only',kind,failures,estimates:res.bench.estimates}))
}
