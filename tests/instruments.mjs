import assert from 'node:assert/strict'
import {Trace,Source,Seekfree,magnetic,diagnose,simulation,toCSV,decode} from '../studio/signals.js'
import {analyze} from '../studio/vision.js'
import {Oscilloscope} from '../studio/oscilloscope.js'

const parse=async (s,opts)=>{const p=new Source(opts);await p.feed(s.split('\n'));return p.finish()}
// 12 observed and 8 tunable Keil variables may push a complete export past 48 columns.
const wide=new Trace('controller')
const name='dbg_'+'n'.repeat(31)
wide.add({t:0,...Object.fromEntries(Array.from({length:68},(_,i)=>['v'+i,i])),[name]:905})
assert.equal((await parse(toCSV(wide))).rows[0][name],905)
await assert.rejects(parse(Array.from({length:105},(_,i)=>i).join(',')))
const reported=await parse('t_ms,left,right,diff,filterL\n0,200,100,-.9,47\n5,250,100,-.75,29')
const apply=Oscilloscope.prototype.derive
apply(reported.rows[0],null,reported,.7)
apply(reported.rows[1],reported.rows[0],reported,.7)
assert.equal(reported.rows[1].diff,-.75)
assert.equal(reported.rows[0].filterL,47)
assert.equal(reported.rows[1].filterR,100)
const image='GV1,4,2,2,gray8,AAD//w=='
const gc=await parse('GC1,4,4294967280,1,2,3,4,5,6\nGC1,6,4,1,2,4,4,7,8\n'+image)
assert.equal(gc.dropped,1)
assert.equal(gc.rows[1].t,20)
assert.equal(gc.rows[1].gz,4)
assert.equal(gc.rows[1].left,undefined)
assert.equal(gc.images[0].t,20)
assert.deepEqual(Array.from(gc.images[0].gray),[0,0,255,255])
assert.equal((await parse(image)).rows.length,1)
await assert.rejects(parse('GV1,2,2,2,gray8,AAAA'))
await assert.rejects(parse('GV1,2,2,2,jpeg,AAAA'))
await assert.rejects(parse('t_ms,left_adc,right_adc\n10,2,4\n5,2,3'))
const text='t_ms,coilL,coilR,steer_deg,yaw_deg_s,custom\n10,1000,3000,5,8,1\n15,2000,2000,-2,9,3'
const rows=await parse(text)
assert.equal(rows.rows[0].left,1000)
assert.equal(rows.rows[1].t,5)
assert.equal(rows.rows[1].custom,3)
assert.equal((await parse(toCSV(rows))).rows[0].right,3000)
assert.deepEqual(magnetic(rows.rows[0],null,1).diff,-.5)
assert.equal(magnetic({left:0,right:0}).diff,undefined)
assert.equal(magnetic({left:2000,right:2000},rows.rows[0],.2).filterL,1200)
assert.ok(diagnose([{left:4095,right:0}]).join(' ').includes('饱和'))
assert.ok(diagnose(Array.from({length:24},()=>({left:1100,right:0}))).join(' ').includes('断线'))
assert.deepEqual(diagnose(gc.rows),[])
assert.equal((await parse('120,3\n200,5',{mapping:'left,right',period:4})).rows[1].t,4)
assert.equal((await parse('left:12,right:23\nleft:3,right:7')).rows[0].left,12)
await assert.rejects(parse('1,3\n4,5',{mapping:'left,left'}))
const buf=new Uint8Array(12),view=new DataView(buf.buffer)
buf.set([0xaa,0x12,0,12]);view.setFloat32(4,123.25,true);view.setFloat32(8,-.5,true)
buf[2]=buf.reduce((a,b)=>a+b)&255
const seek=new Seekfree()
assert.deepEqual(seek.push(buf.slice(0,7)),[])
assert.deepEqual(seek.push(buf.slice(7)),['123.25,-0.5'])
const bad=buf.slice();bad[2]^=1
assert.deepEqual(seek.push(new Uint8Array([...bad,...buf])),['123.25,-0.5'])
assert.ok(seek.bad)
const trace=new Trace('test',3,16)
for(let j=0;j<8;j++){trace.add({t:j});trace.picture({t:j,gray:new Uint8Array(8)})}
assert.equal(trace.rows.length,3);assert.equal(trace.images.length,2)
const gray=new Uint8Array(80*60)
for(let y=0;y<60;y++)gray.fill(190,y*80+14,y*80+28)
const r=analyze({w:80,h:60,gray},100)
assert.ok(r.target.x<40&&r.deviation>0)
assert.equal(analyze({w:80,h:60,gray},220).target,null)
assert.equal(analyze({w:4,h:1,gray:decode('AP//AA==')},128).target.x,1.5)
const sim=simulation({t:.12,tick:24,sensors:[{kind:'mag',id:'coilR',valid:true,data:[321]},{kind:'mag',id:'coilL',valid:true,data:[123]}],drive:{steer:7},car:{wheels:[]},race:{}},{magIDs:['coilL','coilR']})
assert.equal(sim.left,123);assert.equal(sim.right,321);assert.equal(sim.t,120)
console.log('PASS host / custom / Seekfree / GV1, time wrap, missing channels, motion history, CCD and PAL')
