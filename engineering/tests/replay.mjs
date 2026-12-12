import fs from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'
import {strict as assert} from 'node:assert'
import {Replay} from '../plugin/studio/playback.js'
const [nmr,csv,folder]=process.argv.slice(2)
const replay=await Replay.open(new File([fs.readFileSync(nmr)],nmr))
const lines=fs.readFileSync(csv,'utf8').trim().split(/\r?\n/).slice(1)
const samples=[]
for(const name of fs.readdirSync(folder).filter(n=>n.endsWith('.frames.gz')).sort()){
  const raw=zlib.gunzipSync(fs.readFileSync(path.join(folder,name))).toString().trim()
  if(raw)for(const row of raw.split(/\r?\n/))samples.push(JSON.parse(row))
}
let max=0,n=0
for(const row of lines){
 const [tick,time,x,y,a,s]=row.split(',').map(Number)
 const f=await replay.at(tick)
 assert.equal(f.tick,tick);assert(Math.abs(f.t-time)<1e-6)
 max=Math.max(max,Math.abs(f.car.x-x),Math.abs(f.car.y-y),Math.abs(f.car.yaw-a),Math.abs(f.car.speed-s))
}
assert(max<1e-5)
for(const sample of samples.reverse()){
 const f=await replay.at(sample.tick)
 assert.deepEqual(f.race,sample.race)
 for(const p of sample.posts)for(const k of ['x','y','move','peak'])assert(Math.abs(p[k]-f.posts.find(z=>z.id===p.id)[k])<1e-6)
 for(const z of sample.sensors){
  const o=f.sensors.find(e=>e.id===z.id)
  assert.equal(o.seq,z.seq);assert.equal(o.valid,z.valid)
  assert.deepEqual(o.data,z.data)
  if(z.kind==='camera'&&z.valid){
    assert.equal(Buffer.from(o.image,'base64').length,z.width*z.height)
    assert.equal(o.wave,z.wave)
    n++
  }
 }
}
console.log(replay.config.camera.kind,'ticks',replay.duration, 'anchors',samples.length,'frames',n,'events',replay.events.length,'max(abs)',max)

