// Positive and negative fixtures for comparison logic. Generated logs are all synthetic.
import {strict as assert} from 'node:assert'
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {tasks} from '../plugin/studio/validation.js'
import {calibrate,parseData,logHeader,acceptanceCSV,scoresCSV} from '../plugin/studio/calibration.js'
import {csv} from '../plugin/studio/common.js'
const dir=new URL('../plugin/sdk/templates/',import.meta.url)
const data=new URL('../reports/verification/',import.meta.url)
mkdirSync(dir,{recursive:true});mkdirSync(data,{recursive:true})
const cols=logHeader().trim().split(',')
writeFileSync(new URL('blank.csv',dir),logHeader())
const render=v=>csv([cols,...v.map(row=>cols.map(k=>row[k]??''))])
function sample(t,config,r,i){
 const scenario=t.scenario
 let status='ok',x=i,y=i
 if(t.category==='mag'){status=scenario.split('-')[0];x=y=500+i}
 if(t.category==='photo'){status=scenario.startsWith('white')?'high':'low';x=y=(status==='high'?3100:20)+i}
 const result={session:'synth-'+scenario+'-'+r,source:'synthetic',config,split:'verify',t_s:(i+1)/20,channel:t.channel,unit:t.unit,latency_ms:10,sim_latency_ms:10,scenario}
 if(t.method==='range')result.span=3200
 if(t.method==='direction'){x=y=scenario==='fan'?.67:-.53;result.resolution=.01}
 if(t.category==='motion'&&x===0)x=y=scenario==='push'?126:.35
 if(t.method==='tilt')x=y=scenario==='topple'?93:8
 if(t.method==='tipTime')x=y=800
 if(t.method==='feature'){result.reference_y=i+3;result.observed_y=i+4}
 if(t.method==='pulse'){status=scenario;x=y=i*(scenario==='still'?0:scenario==='forward'?300:-300)}
 if(t.method==='echo'){status=scenario;x=y=''}
 if(scenario.startsWith('flat-'))x=y=Number(scenario.slice(5))
 return {...result,status,ref_status:status,reference:x,observed:y}
}
for(const mode of ['CCD_LINE','ANALOG_VIDEO']){
 const cfg=JSON.parse(readFileSync(new URL('../plugin/models/NeedleMini/'+mode+'.json',import.meta.url),'utf8'))
 const plan=tasks(cfg)
 writeFileSync(new URL(mode+'-conditions.csv',dir),acceptanceCSV(cfg))
 const all=[],small=[]
 for(const t of plan){
    for(let j=0;j<3;j++)for(let i=0;i<(t.category==='motion'?1:30);i++)all.push(sample(t,mode,j,i))
    if(!t.channel.includes('.zone')||t.channel.endsWith('.zone0'))small.push(sample(t,mode,0,0))
 }
 const raw=render(all)
 const a=calibrate(raw,cfg)
 writeFileSync(new URL(mode+'-verify-demo.csv',dir),render(small))
 assert.equal(a.changes.length,0)
 assert.equal(a.assessment.unclassified,0)
 assert.equal(a.assessment.results.filter(z=>z.state==='ok').length,plan.length,
  JSON.stringify(a.assessment.results.filter(z=>z.state!=='ok').slice(0,2)))
 console.log(mode,plan.length,'cases',a.size,'synthetic rows')
 writeFileSync(new URL(mode+'-positive.csv',data),scoresCSV(a.assessment))
 const missing=calibrate(render(small),cfg)
 assert(missing.assessment.results.every(r=>r.state==='missing'))
 for(const r of all){
   if(r.channel==='vehicle.tilt')r.observed+=10
   if(r.channel==='vehicle.tip_time')r.observed+=51
   if(r.channel==='vehicle.speed')r.observed=1.1
   if(r.channel==='vehicle.fan_diff')r.observed=.0005
   if(r.channel==='vehicle.grid_diff')r.observed=.56
   if(r.channel==='imu.az')r.observed+=.11
   if(r.channel==='eye.feature')r.observed_y+=2
   if(r.channel==='eye.edge')r.latency_ms=16
   if(r.channel==='rearL'&&r.scenario==='still')r.observed=20*r.t_s
   if(r.channel==='rearR'&&r.scenario==='forward')r.observed=-r.reference
   if(r.channel==='echoR'&&r.scenario==='blind')r.status='timeout'
   if(r.channel==='coilR'&&r.scenario==='left-250')r.status='right'
   if(r.channel==='ir1'&&r.scenario==='white-dim')r.observed+=325
   if(r.channel==='tof.zone0'&&r.scenario==='flat-250'&&r.t_s<.15)r.status='timeout'
 }
 const b=calibrate(render(all),cfg)
 const issues=b.assessment.results.filter(z=>z.state==='fail')
 for(const k of ['vehicle.tilt','vehicle.tip_time','vehicle.speed','vehicle.grid_diff','imu.az',mode==='CCD_LINE'?'eye.edge':'eye.feature','rearL','rearR','echoR','coilR','ir1','tof.zone0'])assert(issues.some(z=>z.channel===k),k)
 assert(b.assessment.results.some(z=>z.channel==='vehicle.fan_diff'&&z.state==='missing'))
 assert(b.assessment.results.filter(z=>z.channel==='tof.zone1').every(z=>z.state==='ok'))
 writeFileSync(new URL(mode+'-negative.csv',data),scoresCSV(b.assessment))
 console.log(mode,'detected',issues.length,'excess errors, insufficient resolution, retained invalid samples')
 const tof=all.find(r=>r.channel==='tof.zone1')
 for(const channel of ['tof.zone64','tof.zone1.zz','tof.','tof.zone-1','tof.zone01','eye.x'])assert.throws(()=>parseData(render([{...tof,channel}]),cfg),/channel/)
 for(const z of [1,4,8]){
   const c=structuredClone(cfg)
   c.devices.find(d=>d.id==='tof').zones=z
   assert.equal(tasks(c).filter(t=>t.category==='tof').length,4*z*z)
 }
 const reuse=structuredClone(cfg);reuse.calibration={fitSessions:[tof.session]}
 assert.throws(()=>parseData(render([tof]),reuse),/session/)
}

