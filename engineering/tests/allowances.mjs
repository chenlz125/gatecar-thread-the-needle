import {budget,design} from '../plugin/studio/allowance.js'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const file=n=>readFileSync('work/reports/geometry/'+n,'utf8')
const data=JSON.parse(file('allowances.json'))
const table=file('allowances.csv').trim().split('\n').slice(1).map(line=>line.split(',').slice(1,3).map(Number))
assert.deepEqual(table,design.map(r=>r.slice(1,3)))
for(const [key,ref] of Object.entries(data)){
 const {left,total,status}=budget(...ref.nominal_mm.slice(0,2),table)
 for(let i=0;i<2;i++)assert(Math.abs(total[i]-ref.allocated_mm[i])<1e-5&&Math.abs(left[i]-ref.remaining_mm[i])<1e-5)
 assert.equal(status,'范围内')
 console.log('PASS',key,'nominal',ref.nominal_mm,'allocated',total,'left',left)
}
for(const [x,s] of [[0,'范围内'],[1,'临界'],[2,'超限']]){
 assert.equal(budget(148,100,[[x,1]]).status,s)
 assert.equal(budget(100,148,[[1,x]]).status,s)
}
for(const t of [-.1,NaN,Infinity,151])assert.throws(()=>budget(100,100,[[0,t]]))
console.log('PASS 8 allocation lines, 3 x 2 boundaries, 4 invalid cases')
