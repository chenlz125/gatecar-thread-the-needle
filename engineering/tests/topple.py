"""End-to-end rigid body, event, streamed reference and binary replay checks."""
from rig import *
out=report/'topple'
out.mkdir(exist_ok=True,parents=True)
home=root/'testout'/'topple'
home.mkdir(parents=True,exist_ok=True)
stats=[]
with Client(home) as w:
 for kind in configurations:
  for name,r,h,angle,speed,x in [('rest',.10,.20,0,0,1),('recover',.04,.26,6,0,1),('tip',.04,.26,28,0,1),('lying',.045,.27,90,0,1),('push',.10,.20,0,.45,1),('impact',.025,.29,0,1,1.17)]:
   cfg=scene(preset(kind,'manual',name!='impact'),[dict(column(x=x,r=r),height=h,leanDeg=angle)])
   w.load(cfg,True)
   # Stop driving under the test post once struck. Allow the heavier rolling
   # load at 65% fan enough time to move the 200 mm cylinder past 100 mm.
   forward={"push":550, "impact":180}.get(name,325)
   w.ticks(forward,speed,0,.65)
   f=w.ticks(max(275,600-forward),-.25 if speed else 0,0,.65)
   path=list(poses(w,cfg))
   p=f['posts'][0]
   events=[(e['type'],e['tick']) for e in f['events']]
   tips=[k for t,k in events if t=='tipped']
   fall=name in ('tip','lying','impact')
   assert len(path)>=600 and bool(p['fallen'])==fall,(name,len(path),p)
   assert abs(p['tilt']-(90 if fall else 0))<3 and abs(p['z']-(r if fall else h/2))<.004,(name,p)
   assert max(abs(math.hypot(*s.posts[0][11:15])-1) for s in path)<.0001
   assert all(math.isfinite(a) for s in path for a in s.posts[0])
   assert len(tips)<=1 and (bool(tips)==fall or name=='lying'),events
   if name=='impact':
    assert 0<min(s.tick for s in path if s.contact)<tips[0],events
    assert any(25<s.posts[0][15]<65 for s in path)
    assert sum(t=='pushed' for t,k in events)==1
    w.archive(out/(kind+'-impact.nmr'))
    for op in ('posts','reference'):
     csvfile=Studio._measurement_csv(w,dict(op=op,session='run-1',scenario='topple',split='verify'))
     shutil.copyfile(csvfile,out/(kind+'-'+op+'.csv'))
     with csvfile.open(encoding='utf-8-sig') as file:
      rows=list(csv.DictReader(file))
     if op=='posts':
      assert len(rows)==len(path) and int(rows[-1]['fallen'])==1
      assert abs(float(rows[-1]['tilt_deg'])-p['tilt'])<.001
     else:
      assert len(rows)>1000 and all(row['source']=='sim' for row in rows)
   if name=='push':assert p['peak']>.10
   stats.append(dict(config=kind,case=name,tilt=p['tilt'],peakTilt=p['peakTilt'],z=p['z'],peak_m=p['peak'],events=events))
   print('PASS',kind,name,'tilt',round(p['tilt'],2),'max',round(p['peakTilt'],2),events,flush=True)
(out/'summary.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf8')
