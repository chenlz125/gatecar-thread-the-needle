"""Independent P3 plots/readings obtained at 200 Hz from Unity journal pose blocks."""
from rig import *
out=report/'terrain'
out.mkdir(exist_ok=True)
def log(w,c,name):
    seq=list(poses(w,c));assert [i.tick for i in seq]==list(range(len(seq)))
    rows=[]
    for t in seq:
        vals=dict(tick=t.tick,sec=t.tick*.005,x_m=t.x,y_m=t.y,speed=t.speed,fan=t.fan,coverage=t.cover,
                  downforce_N=t.suction,intake_mm=1000*t.gap,floor_mm=1000*t.floor,pitch_deg=math.degrees(t.pitch),roll_deg=math.degrees(t.roll),
                  skid_mm=1000*t.skid,throttle=t.target)
        for key,wheel in zip(('frontL','frontR','rearL','rearR'),t.wheels):
            for j,idx in enumerate(('rolling_mps','spin_rad_s','angle_rad','steer_rad','slip','N','mu','Fx','Fy','grid')):
                vals[key+'_'+idx]=wheel[j]
        rows.append(vals)
    csv_file(out/(name+'.csv'),rows)
    return seq
def steady(w,kind):
    summary={}
    # Compare near constant speed with and without suction. The mesh occupies x=1.1 to 1.7 m.
    for fan,cmd in [(0,.3361),(.7,.3453)]:
        g=grid(1.4,1.5,.6,.4);c=scene(preset(kind),[g])
        name=kind+('-fan' if fan else '-off')
        w.load(c,True);f=w.ticks(170,cmd,0,fan)
        # Identical 0.300 m/s setpoint. Slow feedback compensates rolling resistance.
        for j in range(83):
            cmd+=.36*(.3-f['car']['speed'])
            f=w.ticks(10,cmd,0,fan)
        seq=log(w,c,name)
        x0=min((t for t in seq if t.x>1.05 and t.x<1.15),key=lambda t:abs(t.cover-.5))
        points=[min(seq,key=lambda t:abs(t.x-x)) for x in (.96,x0.x,1.38,1.84)]
        print(name,[(t.tick,round(t.speed,5),round(t.suction,4),round(t.cover,3)) for t in points])
        assert abs(x0.cover-.5)<.07 and max(abs(t.speed-.3) for t in points)<.002
        assert max(abs(t.gap-.009) for t in seq)<1e-6
        if not fan:assert all(t.suction==0 for t in seq)
        else:
            a,b,d,e=[t.suction for t in points]
            assert a>b>d>0 and abs(e/a-1)<.05
            for t in points:
                expected=c['physics']['fanN']*t.fan**2*(1-c['physics']['meshLeak']*t.cover)
                assert abs(t.suction-expected)<.0001
                assert abs(sum(v[5] for v in t.wheels)-c['car']['mass']*9.80665-t.suction)<.01
        summary[name]=[dict(tick=t.tick,speed=t.speed,down_N=t.suction,coverage=t.cover) for t in points]
    # Place the inlet exactly on the boundary and let fan transients settle.
    exact=[]
    for delta in [-.6,-.3,0,.6]:
        cfg=scene(preset(kind,slow=True),[g],origin=(g['x']+delta-.04+c['car']['cg'],1.5,0))
        w.load(cfg);car=w.ticks(330,0,0,.7)['car']
        exact.append(dict(cover=car['mesh'],fan=car['fan'],down_N=car['suction'],gap_mm=car['gap']*1000))
    assert abs(exact[1]['cover']-.5)<.0001 and abs(exact[0]['down_N']-exact[-1]['down_N'])<1e-6
    summary['steady']=exact
    c=scene(preset(kind,slow=True),[grid(1.4,1.7,1.2,.4)])
    w.load(c,True);w.ticks(730,.34,0,0)
    q=log(w,c,kind+'-split')
    part=[t for t in q if 1.05<t.x<1.45]
    assert part and all([i[9] for i in t.wheels]==[1,0,1,0] for t in part)
    for t in part:
        for j,v in enumerate(t.wheels):
            assert abs(v[6]-c['physics']['mu']*(1 if j%2 else c['physics']['meshMu']))<1e-5
    summary['split']=[v[6] for v in part[len(part)//2].wheels]
    return summary
def brake(w,kind):
    brake=[]
    for mu in (1.,.25):
        c=scene(preset(kind,slow=True),[grid(2.3,1.5,1.8,.8)])
        c['physics']['meshMu']=mu
        w.load(c,True);initial=w.ticks(275,1.12,0,0)
        w.ticks(320,0,0,0)
        q=log(w,c,kind+('-high-mu' if mu==1 else '-low-mu'))
        start=q[275];stop=next(t for t in q[276:] if t.speed<=.02)
        used=[math.hypot(*wheel[7:9])/(prev[5]*prev[6]) for t in q[276:stop.tick] for wheel,prev in zip(t.wheels[2:],q[t.tick-1].wheels[2:])]
        result=dict(mu_factor=mu,actual_mu=start.wheels[2][6],v0=start.speed,x_start=start.x,tick_start=275,tick_stop=stop.tick,
                    brake_mm=1000*(stop.x-start.x),max_friction_utilization=max(used))
        print('brake',kind,result)
        assert all(v[9] for v in start.wheels) and max(used)<=1.000001
        brake.append(result)
    assert brake[1]['max_friction_utilization']>.999 and brake[1]['brake_mm']>brake[0]['brake_mm']
    assert abs(brake[0]['v0']-brake[1]['v0'])<.0001
    return brake
def elevation(w,kind):
    c=scene(preset(kind),[bump()]);w.load(c,True)
    w.ticks(720,.34072,0,.6)
    q=log(w,c,kind+'-hill')
    top=max(q,key=lambda t:t.pitch);bottom=min(q,key=lambda t:t.pitch)
    assert top.x<1.15<bottom.x and top.pitch>.05 and bottom.pitch<-.05
    assert min(t.gap for t in q)>0 and min(t.floor for t in q)>0 and not any(t.skid for t in q)
    return dict(max_pitch_deg=math.degrees(top.pitch),min_pitch_deg=math.degrees(bottom.pitch),
        floor_mm=min(t.floor for t in q)*1000,intake_mm=min(t.gap for t in q)*1000)
def main():
    with Client(root/'testout'/'unity-terrain') as w:
        results={mode:{fn.__name__:fn(w,mode) for fn in (steady,brake,elevation)} for mode in configurations}
    (out/'summary.json').write_text(json.dumps(results,indent=2),'utf8')
if __name__=='__main__':main()
