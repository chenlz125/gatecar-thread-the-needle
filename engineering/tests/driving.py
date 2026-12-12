"""P1, M06 and P3. Test the release binary. Only scripts/event timing use diagnostic commands."""
from rig import *
out=report/'driving'
out.mkdir(exist_ok=True)
def normals(w,kind,n=1):
    summary=[]
    tests=['straight','left','right','reverse','bump','diagonal']
    for case in tests:
        for r in range(n):
            turn={'left':1,'right':-1}.get(case,0)
            origin=(.5,1.5,0);speed=.34072
            gate=(1.28,1.5+.126*turn,17*turn)
            obstacles=[]
            if case=='reverse':origin=(2.04,1.5,0);speed=-speed
            if case in ('bump','diagonal'):
                if case=='diagonal':
                    origin=(.5,1.08,23)
                    gate=(1.64,1.08+math.tan(math.radians(23))*1.14,23)
                    obstacles=[bump(1.13,1.08+math.tan(math.radians(23))*.63+.034)]
                else:obstacles=[bump(1.15,1.5)];gate=(1.71,1.5,0)
            cfg=scene(preset(kind),obstacles,origin,[gate],case)
            cfg['policy']['seed']=[11,336,735][r]
            w.load(cfg,True)
            steady=w.ticks(167,speed,0,.5)
            if turn:w.ticks(96,speed,turn*12,.5)
            final=w.ticks(1300,speed,0,.5)
            frames=list(poses(w,cfg))
            assert len(frames)==final['tick']+1
            minimum=min(t.gap for t in frames)*1000
            floor=min(t.floor for t in frames)*1000
            skid=max(t.skid for t in frames)*1000
            roof,side=1000,1000
            for f in frames:
                g=gapGate(f,cfg['car'],gate)
                if g:
                    roof=min(roof,g[1]*1000);side=min(side,g[0]*1000)
            angles=[(abs(math.degrees(t.wheels[0][3])),abs(math.degrees(t.wheels[1][3]))) for t in frames]
            l,r0=map(max,zip(*angles))
            high=math.degrees(max(t.pitch for t in frames))
            low=math.degrees(min(t.pitch for t in frames))
            roll=math.degrees(max(abs(t.roll) for t in frames))
            info=dict(camera=kind,test=case,rep=r+1,seed=cfg['policy']['seed'],initial_mps=round(steady['car']['speed'],6),
                steps=final['tick'],passed=final['race']['completed'],contacts=sum(t.contact!=0 for t in frames),peakL_deg=round(l,5),peakR_deg=round(r0,5),
                gap_mm=round(minimum,4),underbody_mm=round(floor,4),interference_mm=round(skid,4),door_side_mm=round(side,4),lintel_mm=round(roof,4),
                up_deg=round(high,3),down_deg=round(low,3),roll_deg=round(roll,3),end_x=round(final['car']['x'],6),end_y=round(final['car']['y'],6))
            print(kind,case,r+1,'speed',info['initial_mps'],'pass',info['passed'],'contact',info['contacts'],'gap',info['gap_mm'],'floor',info['underbody_mm'],'side',info['door_side_mm'],'pitch',info['up_deg'],info['down_deg'],'roll',info['roll_deg'],flush=True)
            summary.append(info)
            if r==0:
                label=out/(kind+'-'+case)
                snapshot(label,w,cfg,final)
                csv_file(label.with_suffix('.csv'),w.telemetry())
            csv_file(out/(kind+'-mechanical-'+str(n)+'.csv'),summary)
            if n==3:
                assert info['passed']==1 and not info['contacts'] and minimum>0 and floor>0 and skid==0
                assert abs(abs(steady['car']['speed'])-.3)<.001 and 0<side<200 and 0<roof<360
                if turn:assert turn*(l-r0)>0
                if obstacles:assert high>.6 and low<-.6
    return summary
def collision(w,kind):
    rows=[]
    for label,s in [('direct',0),('right',-.062),('left',.062)]:
        origin=(.5,1.5,0)
        g=(.99,1.5+s+.1865,0)
        cfg=scene(preset(kind),[],origin,[g])
        w.load(cfg,True)
        at=w.ticks(326,.45,0,.5)
        finish=w.ticks(335,-.37,0,.5)
        data=list(poses(w,cfg))
        times=[q for q in data if q.contact]
        hit=min((pole(q,cfg['car'],g[0],1.5+s),q.tick) for q in data)
        delta=at['car']['x']-finish['car']['x']
        active=not at['race']['ended']
        item=dict(camera=kind,case=label,advance_m=at['car']['x']-.5,first_touch=times[0].tick if times else None,touch_steps=len(times),
            min_clearance_mm=round(hit[0]*1000,4),closest=hit[1],active=active,backed_out_m=round(delta,6),passes=finish['race']['completed'],penalty=finish['race']['penalty'],release_step=times[-1].tick if times else None)
        rows.append(item)
        print(item,flush=True)
        label=out/(kind+'-gate-'+label)
        snapshot(label,w,cfg,finish)
        csv_file(label.with_suffix('.csv'),w.telemetry())
        csv_file(out/(kind+'-collision.csv'),rows)
    return rows
def push(w,kind):
    rows=[]
    for legacy in [False,True]:
        cfg=scene(preset(kind),[column()]);cfg['policy']['legacy']=legacy
        w.load(cfg,True)
        at=w.ticks(600,.45,0,.5);finish=w.ticks(320,-.38,0,.5)
        data=list(poses(w,cfg))
        crossed=next(q.tick for q in data if hypot(q.posts[0][0]-.98,q.posts[0][1]-1.5)>.100)
        charges=[e for e in finish['events'] if e['type']=='pushed']
        item=dict(camera=kind,legacy=legacy,first_crossing=crossed,charged=charges[0]['tick'],charges=len(charges),penalty=finish['race']['penalty'],peak_mm=round(max(q.posts[0][6] for q in data)*1000,4),
            contact=sum(q.contact==2 for q in data),freedom_mm=round(1000*(at['car']['x']-finish['car']['x']),3))
        print(item,flush=True)
        assert abs(item['charged']-crossed)<=1 and item['charges']==1
        assert item['penalty']==30*int(legacy) and item['peak_mm']>100 and item['freedom_mm']>100
        rows.append(item)
        label=out/(kind+('-legacy' if legacy else '-current'))
        snapshot(label,w,cfg,finish)
        csv_file(label.with_suffix('.csv'),(dict(tick=q.tick,car_x=q.x,car_y=q.y,post_x=q.posts[0][0],post_y=q.posts[0][1],move_mm=q.posts[0][7]*1000,speed=q.speed,charged=q.posts[0][8],hit_bits=q.contact) for q in data))
    csv_file(out/(kind+'-push.csv'),rows)
def run():
    with Client(root/'testout'/'unity-driving') as w:
        for kind in (configurations if '--all' in sys.argv else configurations[:1]):
            if '--only-mech' not in sys.argv:
                contacts=collision(w,kind)
                if '--all' in sys.argv:
                    assert all(a['touch_steps']>0 and a['active'] and a['backed_out_m']>.20 and a['passes']==0 and a['penalty']==0 and a['min_clearance_mm']>-.25 for a in contacts)
                push(w,kind)
            if '--no-mech' not in sys.argv:normals(w,kind,3 if '--all' in sys.argv else 1)
if __name__=='__main__':run()
