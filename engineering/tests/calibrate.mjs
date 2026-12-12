import {strict as assert} from 'node:assert'
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {modelCSV,calibrate,parseData} from '../plugin/studio/calibration.js'
const out=new URL('../plugin/sdk/templates/',import.meta.url)
mkdirSync(out,{recursive:true})
for(const mode of ['CCD_LINE','ANALOG_VIDEO']){
 const cfg=JSON.parse(readFileSync(new URL('../plugin/models/NeedleMini/'+mode+'.json',import.meta.url),'utf8'))
 const original=JSON.stringify(cfg),raw=modelCSV(cfg),res=calibrate(raw,cfg)
 writeFileSync(new URL(mode+'-synthetic.csv',out),raw)
 assert.equal(res.changes.length,16)
 for(const z of res.items){
  assert(Math.abs(z.update.gain-1.025)<1e-7)
  const bias=z.channel==='imu'?.4:z.channel.startsWith('rear')?0:3
  assert(Math.abs(z.update.bias-bias)<1e-6)
  assert(z.verify.mae<1e-6&&z.runs.length===3&&z.runs.every(r=>r.usable===32))
 }
 console.log(mode,res.size, 'channels',res.changes.length,'maximum MAE',Math.max(...res.items.map(z=>z.verify.mae)))
 const split=raw.split('\r\n')
 const simple=split.slice(0,3).join('\n')
 const partial=calibrate(simple,cfg)
 assert.equal(partial.changes.length,1)
 assert.deepEqual(partial.next.devices.slice(1),cfg.devices.slice(1))
 assert.equal(JSON.stringify(cfg),original)
 const bad=[
 simple.replace('session','typo'),
 simple.replace('gray8','mm'),
 simple.replace('0.04,eye','0.08,eye').replace('0.005,eye','0.01,eye'),
 simple.replace('0.04,eye','0.09,eye').replace('0.005,eye','0.02,eye'),
 simple.replace(/eye,gray8,[^,]+/,'eye,gray8,NaN'),
 simple.replace('fit','verify')
 ]
 for(const text of bad){
  let s=''
  try{parseData(text,cfg)}catch(e){s=e.message}
  assert(s.includes('行')&&s.includes('列'));console.log(s)
 }
 const whole=calibrate(simple.replaceAll('eye,gray8','physics.mu,1').replaceAll(/,1,\d+(?:\.\d+)?,\d+(?:\.\d+)?,ok,ok/g,',1,1,1.15,ok,ok'),cfg)
 assert.equal(whole.next.physics.mu,1.15)
}

