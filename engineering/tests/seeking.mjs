import {strict as assert} from 'node:assert'
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {Replay} from '../plugin/studio/playback.js'
const dest='work/reports/review/'
mkdirSync(dest,{recursive:true})
for(const mode of ['CCD_LINE','ANALOG_VIDEO']){
 for(const caseName of ['legacy','current','early-hold','inactive','partial','full','blackout-25','blackout-5','blackout-25-restore','blackout-5-restore']){
  const push=caseName==='current'||caseName==='legacy'
  const name=mode+'-'+caseName
  const stem='work/reports/'+(push?'driving/':'scoring/')+name
  const expected=JSON.parse(readFileSync(stem+'.json','utf8'))
  const matrix=readFileSync(stem+'.csv','utf8').trim().split(/\r?\n/).slice(1)
  const rows=new Map(matrix.map(row=>{const v=row.split(',').map(Number);return [v[0],v]}))
  const record=await Replay.open(new File([readFileSync(stem+'.nmr')],name+'.nmr'))
  assert.deepEqual(record.events,expected.events)
  assert.equal(record.config.car.source,expected.source)
  assert.equal(record.duration,expected.ticks)
  const log=[['tick','sec','car_mm','post_mm','displacement_mm','events','active','penalty_s','total_s']]
  const final=await record.at(record.duration)
  assert.deepEqual(final.race,expected.race)
  let max=0,count=0
  for(let t=0;t<=record.duration;t++){
   const f=await record.at(t),r=rows.get(t)
   assert.equal(f.tick,t);assert(Math.abs(f.t-t*.005)<1e-9)
   const events=record.events.filter(e=>e.tick===t)
   assert.deepEqual(f.events,events,name+' events at '+t)
   if(events.length)count+=events.length
   const previous=expected.events.filter(e=>e.tick<=t)
   assert.equal(f.index,previous.length,name+' event count at '+t)
   for(const op of events){
     if(op.type==='switch'||op.type==='restore')assert.equal(f.race.active,op.id,name+' active gate at '+t)
     if(op.type==='blackout')assert.equal(f.race.active,'')
   }
   assert.equal(f.race.penalty,previous.reduce((s,e)=>s+e.add,0))
   const car=1000*Math.hypot(f.car.x-r[push?1:2],f.car.y-r[push?2:3])
   const cylinder=push?1000*Math.hypot(f.posts[0].x-r[3],f.posts[0].y-r[4]):0
   const move=push?Math.abs(f.posts[0].move*1000-r[5]):0
   assert.equal(f.sensors.length,16)
   max=Math.max(max,car,cylinder,move)
   if(t===record.duration||events.length||!(t%Math.ceil(record.duration/12)))log.push([t,f.t,car,cylinder,move,events.map(e=>e.type+' '+e.id).join(' / '),f.race.active,f.race.penalty,f.t+f.race.penalty])
  }
  assert(max<=1)
  const total=record.duration*.005+final.race.penalty
  assert(Math.abs(total-(expected.time+expected.race.penalty))<1e-8)
  assert.equal(count,expected.events.length)
  for(const t of [0,31,2,7,3,1,9,5,10,4,11,0,record.duration])await record.at(t)
  assert.deepEqual(await record.at(record.duration),final)
  writeFileSync(dest+name+'.csv',log.map(row=>row.join(',')).join('\n')+'\n')
  console.log(name,record.duration+1,'steps,',count,'events, max mm',max,'penalty',final.race.penalty,'total',total)
 }
}
