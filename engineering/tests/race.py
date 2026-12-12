"""Real rigid-body crossing histories. The test API can schedule transmitter changes but cannot move the vehicle."""
from rig import *
out=report/'scoring'
out.mkdir(exist_ok=True)
def case(cfg,code):
    cfg['map']['name']=code
    return cfg
def test(w,kind):
    tests=[]
    def observe(code,f,save=True):
        rows=[dict(t=e['tick'],type=e['type'],gate=e['id'],add=e['add'],detail=e['detail']) for e in f['events']]
        x=f['race']
        point=dict(case=code,steps=f['tick'],doors=x['passed'],completed=x['completed'],penalty=x['penalty'],raw_s=round(f['tick']*.005,4),score_s=round(f['tick']*.005+x['penalty'],4),events=rows)
        tests.append(point)
        label=out/(kind+'-'+code)
        if save:
            snapshot(label,w,cfg,f)
            csv_file(label.with_suffix('.csv'),w.telemetry())
        (out/(kind+'-index.json')).write_text(json.dumps(tests,indent=2,ensure_ascii=False),'utf8')
        print(kind,code,f['tick'],round(f['car']['x'],3),x['completed'],x['penalty'],[(e['t'],e['type'],e['add']) for e in rows],flush=True)
        return point
    def preset1(name,gates=(1,1.6,2.2)):
        cfg=scene(preset(kind),[],gates=[(x,1.5,0) for x in gates])
        cfg['policy'].update(training=True,first=0)
        for d in cfg['devices']:d['noise']=0
        return case(cfg,name)
    cfg=preset1('partial')
    w.load(cfg,True)
    tip=w.ticks(331,.34072,0,.5)
    assert tip['car']['x']+cfg['car']['xmax']-cfg['car']['cg']>1 and tip['car']['x']<1.03
    f=w.ticks(198,-.34072,0,.5)
    observe('partial',f)
    assert f['race']['completed']==0 and f['car']['x']<.81 and not f['race']['penalty']
    cfg=preset1('full')
    w.load(cfg,True)
    f=w.ticks(500,.34072,0,.5)
    observe('full',f)
    assert f['race']['completed']==1 and f['race']['penalty']==0
    at=next(e['tick'] for e in f['events'] if e['type']=='pass')
    states=list(poses(w,cfg));b=cfg['car']
    # The ramp pitches the entire rear face. Project all 8 corners of
    # each of the 19 moving volumes instead of using the flat-road X min.
    def projection(q):
        d=cos(q.a);e=sin(q.a);p=cos(q.pitch);u=sin(q.pitch);r=cos(q.roll);v=sin(q.roll)
        tip=[]
        for x,y,z,a,l,w,h in shapes(b,q):
            for i in (-l,l):
                for j in (-w,w):
                    for k in (-h,h):
                        X=x+i*cos(a)-j*sin(a)
                        Y=y+i*sin(a)+j*cos(a)
                        Z=z+k
                        tip.append(q.x+d*(p*X-u*(v*Y+r*Z))-e*(r*Y-v*Z))
        return dict(tick=q.tick,low_m=min(tip),high_m=max(tip),pitch_deg=math.degrees(q.pitch),vertices=len(tip))
    bounds=[projection(q) for q in states]
    csv_file(out/(kind+'-full-bounds.csv'),bounds)
    assert 0<at<len(bounds) and bounds[at-1]['low_m']<=1<bounds[at]['low_m'],bounds[at-1:at+1]
    assert all(s['low_m']<=1 for s in bounds[:at])
    # Pass 1, leave 4 transmitting while crossing 2 and 3, then finish 4, return across 3.
    cfg=preset1('inactive',(1,1.6,2.2,2.8))
    w.load(cfg,True)
    f=w.ticks(500,.34072,0,.5)
    assert f['race']['completed']==1
    w.frame('switch',n=3)
    f=w.ticks(1300,.34072,0,.5)
    assert f['race']['completed']==2 and f['race']['streak']==0 and f['race']['penalty']==30
    f=w.ticks(800,-.34072,0,.5)
    point=observe('inactive',f)
    adds=[e['add'] for e in point['events'] if e['type']=='inactive']
    assert adds==[0,30,0,30] and f['race']['penalty']==60,adds
    for duration in [.5,2.5]:
        code='blackout-'+str(int(duration*10))
        cfg=preset1(code)
        w.load(cfg,True)
        begin=at-66
        w.ticks(begin,.34072,0,.5)
        w.frame('cut',level=duration)
        f=w.ticks(55,.34072,0,.5)
        z=[p['data'][0] for p in f['sensors'] if p['kind']=='mag']
        assert f['race']['blackout'] and max(z)<=1 and not f['race']['active'],(f['race'],z)
        f=w.ticks(21,.34072,0,.5)
        assert f['race']['completed']==1 and not f['race']['penalty']
        hit=next(e for e in f['events'] if e['type']=='pass')
        assert hit['detail']=='allowed during interruption' and hit['tick']==at
        observe(code,f)
        # No crossing. Measure the exact recovery tick without switching target mid-interval.
        w.load(cfg,True);w.ticks(80,0);w.frame('cut',level=duration)
        pre=w.ticks(int(duration*200)-1,0);restored=w.ticks(1,0)
        assert pre['race']['blackout'] and not restored['race']['blackout'] and restored['race']['active']=='gate-1'
        observe(code+'-restore',restored)
    cfg=preset1('early-hold')
    cfg['policy'].update(training=False,minSwitch=45,maxSwitch=45,blackout=0,hold=1)
    w.load(cfg,True)
    w.ticks(120,.34072,0,.5);w.frame('switch',n=1)
    # First crossing now inactive and free. Switch back, cross the gate twice with a deliberate hold.
    f=w.ticks(395,.34072,0,.5)
    assert f['race']['completed']==0 and f['race']['penalty']==0
    w.frame('switch',n=0)
    f=w.ticks(322,-.34072,0,.5)
    assert f['race']['completed']==1 and f['race']['active']=='gate-1'
    f=w.ticks(361,.34072,0,.5)
    assert f['race']['completed']==1 and any(e['type']=='repeat' for e in f['events'])
    w.frame('switch',n=1)
    f=w.ticks(400,.34072,0,.5)
    assert f['race']['completed']==2
    w.frame('switch',n=2)
    f=w.ticks(520,.34072,0,.5)
    score=observe('early-hold',f)
    assert f['race']['ended'] and f['race']['finish']=='complete' and f['race']['completed']==3
    assert f['race']['passed']==['gate-1','gate-2','gate-3']
    assert abs(f['t']+sum(e['add'] for e in f['events'])-score['score_s'])<1e-8
    cfg=preset1('outside')
    w.load(cfg,True)
    f=w.ticks(660,-.34072,0,.5)
    assert f['car']['x']<-.1 and f['race']['penalty']==0
    observe('outside',f)
if __name__=='__main__':
    with Client(root/'testout'/'unity-scoring') as w:
        for k in configurations:test(w,k)

