// Low-speed measurements --> scalar inputs accepted by the ordinary calibration workflow.
import {parse,measured,calibrate} from './calibration.js'
import {csv} from './common.js'
const prefix=['session','source','config','t_s','test']
const fields=['mass_g','distance_m','wheel_turns','angle_deg','command_deg','radius_m','t63_ms','v0_m_s','v1_m_s','normal_N','pull_N','mesh_N','fan_frac','gap_mm','load_off_N','load_solid_N','load_mesh_N','post_mass_g','pull_slow_N','pull_fast_N','duration_s']
const header=prefix.concat(fields)
const G=9.80665
const cases=['mass','roll','center','left','right','servo','fan-speed','coast','grip','vacuum','post','post-roll','post-bounce']
const mean2=(a,b)=>(a+b)*.5
const median=arr=>{let s=[...arr].sort((a,b)=>a-b);return mean2(s[(s.length-1)>>1],s[s.length>>1])}
const format=(kind,sample)=>[...cases].map((test,i)=>{
 const vals=sample?{
   mass:{mass_g:kind==='CCD_LINE'?265:268},
   roll:{distance_m:2*Math.PI*.01575*12,wheel_turns:12},
   center:{angle_deg:.6},left:{command_deg:18,radius_m:.042+.088/Math.tan(19*Math.PI/180)},right:{command_deg:-18,radius_m:.042+.088/Math.tan(16.8*Math.PI/180)},
   servo:{t63_ms:46},'fan-speed':{t63_ms:132},coast:{distance_m:.39,v0_m_s:.56,v1_m_s:.17},
   grip:{normal_N:1.25,pull_N:1.35,mesh_N:.81},vacuum:{fan_frac:.85,gap_mm:9,load_off_N:2.6,load_solid_N:3.54,load_mesh_N:2.75},
   post:{post_mass_g:87,v0_m_s:.08,v1_m_s:.36,pull_slow_N:.32,pull_fast_N:.348},
   'post-roll':{v0_m_s:.45,v1_m_s:.26,duration_s:.5},'post-bounce':{v0_m_s:.75,v1_m_s:.12}
 }[test]:{}
 return [sample?'bench-demo-01':'',''+(sample?'synthetic':'real'),kind,sample?i+1:'',test,...fields.map(k=>vals[k]??'')]
})
export const benchCSV=(cfg,sample=false)=>csv([header,...format(cfg.camera.kind,sample)])
export function identify(raw,cfg){
 const lines=raw.replace(/^\ufeff/,'').trimEnd().split(/\r\n|\r|\n/),keys=parse(lines.shift()||'',1)
 if(new Set(keys).size!==keys.length)throw Error('第 1 行列名重复')
 for(const k of prefix)if(!keys.includes(k))throw Error('第 1 行缺列 '+k)
 const sourceRows=[],out=[['session','source','config','split','t_s','channel','unit','reference','observed','ref_status','status','latency_ms','sim_latency_ms','scenario']]
 const warnings=new Set(),center=[],last=new Map()
 for(const [ix,line] of lines.entries()){
   if(!line.trim())continue
   const row=ix+2,tokens=parse(line,row)
   if(tokens.length!==keys.length)throw Error('第 '+row+' 行列数应为 '+keys.length)
   const values=Object.fromEntries(keys.map((k,i)=>[k,tokens[i]]))
   const fail=(k,s)=>{throw Error('第 '+row+' 行'+(keys.includes(k)?'第 '+(keys.indexOf(k)+1)+' 列 ':'缺列 ')+k+'　'+s)}
   const number=(k,min=-1e6,max=1e6)=>{
     const t=values[k],v=Number(t)
     if(!t||!/^[-+]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(t)||v<min||v>max)fail(k,'请填 '+min+' 到 '+max+' 之间的测量数值')
     return v
   }
   if(!/^[\p{L}\p{N}_][\p{L}\p{N}_.-]{0,79}$/u.test(values.session))fail('session','请填写独立记录编号')
   if(!['synthetic','real'].includes(values.source)||sourceRows.length&&values.source!==sourceRows[0].values.source)fail('source','整表应统一为 real 或 synthetic')
   if(values.config!==cfg.camera.kind)fail('config','当前配置为 '+cfg.camera.kind)
   if(!cases.includes(values.test))fail('test','未知工况 '+values.test)
   const time=number('t_s',0,1e9),key=values.test+'|'+values.session
   if(last.has(key)&&time<=last.get(key))fail('t_s','同工况同场次时间须递增')
   last.set(key,time)
   if(values.test==='center')center.push(number('angle_deg',-6,6))
   sourceRows.push({values,row,number,fail})
 }
 if(!sourceRows.length)throw Error('尚未填写台架数据')
 const trim=center.length?median(center):cfg.physics.zeroDeg
 const estimates=[]
 for(const {values:v,row,number:n,fail} of sourceRows.slice().sort((a,b)=>Number(a.values.test==='post-roll')-Number(b.values.test==='post-roll'))){
   const emit=(channel,x,why)=>{
     const [component,k]=channel.split('.'),[unit,min,max]=measured[channel]
     if(!Number.isFinite(x)||x<min||x>max)fail('test',channel+' 计算值超出 '+min+' 至 '+max+' '+unit+'，请核查单位或工况')
     const initial=cfg[component][k]??(channel==='physics.postRoll'?.018:undefined)
     out.push([v.session,v.source,v.config,'fit',Number(v.t_s),channel,unit,initial,x,'ok','ok','','','bench-'+v.test])
     estimates.push({row,channel,unit,value:x,previous:initial,relation:why})
   }
   switch(v.test){
    case 'mass':emit('car.mass',n('mass_g',40,5000)/1000,'整车称量 g / 1000');break
    case 'roll':emit('physics.rollRadius',n('distance_m',.05)/(2*Math.PI*n('wheel_turns',.5)),'无滑移直行距离 / (2π × 轮转数)');break
    case 'center':emit('physics.zeroDeg',n('angle_deg',-6,6),'回中实测的带符号内轮角');break
    case 'left':case 'right':{
      const sign=v.test==='left'?1:-1,cmd=n('command_deg',-cfg.car.limit,cfg.car.limit)
      if(sign*cmd<=Math.max(.1,cfg.physics.deadDeg)||Math.abs(cmd)>=cfg.car.limit)fail('command_deg','左正右负，避开死区和限位')
      const radius=n('radius_m',cfg.car.k*.5+.001,50)
      const angle=sign*Math.atan2(cfg.car.axle,radius-cfg.car.k*.5)*180/Math.PI
      if(Math.abs(angle)>=cfg.car.limit)fail('radius_m','等效内轮角到达限位，无法辨识比例')
      emit(sign>0?'physics.leftGain':'physics.rightGain',(angle-trim)/cmd,'(带符号理想内轮角 − 零位) / 指令角')
      warnings.add('定圆以低速、后轴中心轨迹和主销距估算。侧滑或推头会改变结果。')
      if(!center.length)warnings.add('本表未测中位，定圆采用当前零位。')
      break
    }
    case 'servo':case 'fan-speed':
      emit(v.test==='servo'?'physics.servoTau':'physics.fanTau',n('t63_ms',5,2000)/1000,'小阶跃达到 63.2% 的净时间')
      warnings.add('阶跃须扣除通讯延迟并避开舵速上限，风机取实测转速响应。')
      break
    case 'coast':{
      const v0=n('v0_m_s',.05,5),v1=n('v1_m_s',0,v0)
      if(v0<=v1)fail('v1_m_s','末速应小于初速')
      emit('physics.rolling',(v0*v0-v1*v1)/(2*G*n('distance_m',.01)),'(初速² − 末速²) / (2g × 滑行长度)')
      warnings.add('滑行估计要求动力传动脱开、风机停转、水平路面，避开近零爬行。')
      break
    }
    case 'grip':{
      const floor=n('pull_N',.001,100),mesh=n('mesh_N',.001,100)
      emit('physics.mu',floor/n('normal_N',.001,100),'平地极限切向力 / 轮荷')
      emit('physics.meshMu',mesh/floor,'同轮荷的网格 / 平地极限切向力')
      break
    }
    case 'vacuum':{
      const ref=cfg.car.revision==='C'?.009:cfg.car.clearance
      const off=n('load_off_N',0,50),solid=n('load_solid_N',off,50)-off,grid=n('load_mesh_N',off,50)-off
      if(solid<=.001||grid>solid)fail('load_solid_N','请核对风机增量、称量方向与测量分辨率')
      const scale=n('fan_frac',.05,1)**2*Math.min(1.2,Math.exp((ref-n('gap_mm',0,40)*.001)*130))
      emit('physics.fanN',solid/scale,'平地增量 / (风机稳态比例² × 间隙因子)')
      emit('physics.meshLeak',1-grid/solid,'1 − 全网覆盖增量 / 同间隙平地增量')
      warnings.add('网格须完整覆盖吸口，风机工况保持相同，间隙曲线系数沿用当前模型。')
      break
    }
    case 'post':{
      const mass=n('post_mass_g',10,2000)/1000,slow=n('v0_m_s',.005,4),fast=n('v1_m_s',slow,4)
      if(fast-slow<.02)fail('v1_m_s','两次匀速拖动速度差应至少 0.02 m/s')
      const a=n('pull_slow_N',0,100),b=n('pull_fast_N',a,100),k=(b-a)/(fast-slow)
      emit('physics.postKg',mass,'柱体称量 g / 1000')
      emit('physics.postMu',(a-k*slow)/(mass*G),'二点拉力截距 / 柱重')
      emit('physics.postDamp',k/mass,'二点拉力斜率 / 柱质量')
      warnings.add('推柱参数取水平匀速拖动的等效阻力。')
      break
    }
    case 'post-roll':{
      const v0=n('v0_m_s',.02,6),v1=n('v1_m_s',.001,v0),dt=n('duration_s',.01,120)
      const ds=estimates.filter(e=>e.channel==='physics.postDamp').map(e=>e.value)
      const d=ds.length?median(ds):cfg.physics.postDamp
      const lost=-Math.expm1(-d*dt/1.5)
      const resistance=d>1e-9?d*((v0-v1)/lost-v0)/G:1.5*(v0-v1)/(dt*G)
      emit('physics.postRoll',resistance,'水平纯滚动，实心圆柱等效惯量 1.5m，扣除线性阻尼')
      warnings.add('滚阻估算只适用于未停止、无打滑、无其他接触的侧躺圆柱。阻尼取'+(ds.length?'本表拖柱估计中位数':'当前配置')+'。')
      break
    }
    case 'post-bounce':{
      const incoming=n('v0_m_s',.01,6)
      emit('physics.bounce',n('v1_m_s',0,incoming)/incoming,'碰撞后 / 前的相对法向速度绝对值')
      warnings.add('恢复系数是全局材质参数。仅用无明显旋转的中心正碰。')
      break
    }
   }
 }
 const converted=csv(out)
 const result=calibrate(converted,cfg)
 result.bench={rows:sourceRows.map(r=>r.values),estimates,warnings:[...warnings],converted}
 return result
}
