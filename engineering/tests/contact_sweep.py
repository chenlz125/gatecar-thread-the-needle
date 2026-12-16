"""Independent verification of the car-to-upright gap in a speed and offset sweep."""
from rig import *
from driving import out
def stress_contact(w):
    checks=[]
    for opening in [.27,.36]:
        for speed in [.30,.45,.9,1.8]:
            for offset in [0,.022,-.038,.049,-.062,.066,.072]:
                x=1.35;y=1.5+offset
                cfg=scene(preset('CCD_LINE',slow=True),[],gates=[(x,y+opening*.5+.0095,0)])
                cfg['map']['objects'][1].update(width=opening,height=opening)
                w.load(cfg,True)
                t=math.ceil((.84/max(.19,speed-.041)+.28)*200)
                end=w.ticks(t,speed,0,.65)
                states=list(poses(w,cfg))
                clearance,touch=min((pole(q,cfg['car'],x,y,opening),q.tick) for q in states)
                hit=next((q for q in states if q.contact),None)
                rejected=(offset==0 and (hit is None or max(q.x for q in states)>x)) or clearance<-.00025 or end['race']['completed']>0
                row=dict(opening=opening,setpoint=speed,offset=offset,tick=hit.tick if hit else '-',actual_mps=round(states[hit.tick-1].speed,5) if hit else '-',clearance_mm=round(1000*clearance,6),peak_tick=touch,passes=end['race']['completed'],exit_x=round(end['car']['x'],6),exit_y=round(end['car']['y'],6),ok=not rejected)
                checks.append(row)
                if rejected:print('CHECK',row)
    csv_file(out/'contacts-speeds.csv',checks)
    print('cases',len(checks),'lowest',min(q['clearance_mm'] for q in checks),'successful',sum(q['ok'] for q in checks))
    assert all(q['ok'] for q in checks)
if __name__=='__main__':
    with Client(root/'testout'/'contact-sweep') as w:stress_contact(w)

