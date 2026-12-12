import assert from 'node:assert/strict'
import fs from 'node:fs'
import {validateConfig,validateCamera,clockOK} from '../plugin/studio/geometry.js'
import {unpackModel,packModel} from '../plugin/studio/vehicle.js'
const log=['mode,scope,rate_hz,drive_hz,ppm,worst_hz,min_readout_ms,accepted']
for(const mode of ['CCD_LINE','ANALOG_VIDEO']){
  for(const [hz,ppm,expect] of [[29999999,0,true],[30000000,0,true],[30000001,0,false],[30000000,1,false],[29999000,50,false],[29998500,50,true]]){
    assert.equal(clockOK(hz,ppm),expect)
    log.push([mode,'cap',hz,'',ppm,hz*(1+ppm/1e6),'',expect].join(','))
  }
  const input=fs.readFileSync('work/plugin/models/NeedleMini/'+mode+'.nmc')
  const {cfg,binding,glb}=await unpackModel(input.buffer.slice(input.byteOffset,input.byteOffset+input.byteLength))
  const line=mode==='CCD_LINE'
  const cases=line?[[1000000,50,true],[320000,50,false],[320000,0,true],[320017,50,true],[2000000,0,true],[2000000,1,false],[1999900,50,true],[1000000,0,false,2000000.1],[999999,0,false,30000001]]:[[27000000,50,true],[27000000,51,false],[27000001,50,false],[27000000,1,false,30000000],[27000000,0,false,26000000]]
  for(const [rate,ppm,expect,drive=rate*(line?2:1)] of cases.concat([[30000000,0,false],[30000001,0,false],[30000000,1,false]])){
    const candidate=structuredClone(cfg)
    Object.assign(candidate.camera,{clockHz:rate,driveHz:drive,ppm})
    const packed=await (await packModel(candidate,binding,glb)).arrayBuffer()
    const original=JSON.stringify(candidate)
    if(expect){
      validateCamera(candidate.camera)
      validateConfig(JSON.parse(original))
      assert.deepEqual((await unpackModel(packed)).cfg.camera,candidate.camera)
    }else{
      assert.throws(()=>validateCamera(candidate.camera))
      assert.throws(()=>validateConfig(JSON.parse(original)))
      await assert.rejects(unpackModel(packed))
    }
    log.push([mode,'profile+json+nmc',rate,drive,ppm,Math.max(drive,rate)*(1+ppm/1e6),line?1600000/(rate*(1-ppm/1e6)):'',expect].join(','))
  }
  console.log(mode,cases.length+3,'device profiles checked (UI, JSON, portable), 6 ideal upper-bound checks')
}
fs.writeFileSync('work/reports/clock-import.csv',log.join('\n').replace('min_readout_ms','worst_readout_ms')+'\n')
