"""Check free rolling, coefficient response, second-body impact and tilt bearings on Jolt."""
from rig import *
out=report/'topple'
out.mkdir(exist_ok=True,parents=True)
home=root/'testout'/'roll'
home.mkdir(exist_ok=True,parents=True)
results=[]
with Client(home) as w:
 for name,angle,roll,start in [('free',90,0,90),('low',90,.018,90),('resist',90,.12,90),('transfer',0,.018,28),('north',90,.018,28),('west',180,.018,28),('south',-90,.018,28)]:
  a=dict(column(x=1.2,r=.04),height=.26,leanDeg=start,angle=angle)
  parts=[a]
  if name=='transfer':parts.append(dict(column(x=1.418,r=.028),height=.29,id='second'))
  cfg=scene(preset('CCD_LINE','manual',True),parts)
  cfg['physics'].update(postRoll=roll,postDamp=.2)
  w.load(cfg,True)
  w.ticks(210,1 if start==90 else 0,0,.6)
  f=w.ticks(440,-.5 if start==90 else 0,0,.6)
  hist=list(poses(w,cfg))
  p=f['posts'][0]
  rec=dict(case=name,postRoll=roll,x=p['x'],y=p['y'],tilt=p['tilt'],massHeight=p['z'],peak=p['peak'],peakAngularVelocity=max(math.hypot(s.posts[0][17],s.posts[0][18],s.posts[0][4]) for s in hist),contactFrames=sum(s.contact>0 for s in hist))
  if len(parts)>1:rec.update(secondPeak=f['posts'][1]['peak'],secondTilt=f['posts'][1]['tilt'])
  results.append(rec)
  print(rec,flush=True)
(out/'rolling.json').write_text(json.dumps(results,indent=2),encoding='utf8')

free,low,high,collision,north,west,south=results
assert all(abs(r['tilt']-90)<1 and abs(r['massHeight']-.04)<.001 for r in results)
assert all(r['contactFrames']>0 and r['peakAngularVelocity']>5 for r in results[:3])
assert free['peak']>low['peak']+.02 and low['peak']>high['peak']+.1
assert collision['contactFrames']==0 and abs(collision['secondTilt']-90)<1 and collision['secondPeak']>.1
assert north['y']>1.55 and west['x']<1.15 and south['y']<1.45
assert max(abs(north['peak']-r['peak']) for r in (south,west))<.002
print('PASS rolling resistance, domino collision, three mirrored release bearings')
