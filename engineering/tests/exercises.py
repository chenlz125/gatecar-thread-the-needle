"""Training comparison on the actual layouts from the plugin. No measured data."""
from rig import *

def compare(w):
    # Node is used in the development harness only. The installed plugin uses the host browser.
    module=(plugin/'studio'/'rules.js').as_uri()
    js=f"""import {{exerciseNames,fieldPractice}} from '{module}';
    console.log(JSON.stringify(Object.entries(exerciseNames).map(([key,name])=>[key,name,fieldPractice(key)])))"""
    layouts=json.loads(subprocess.check_output(['node','--input-type=module','-e',js],encoding='utf8'))
    assert len(layouts)==7
    rows=[]
    for kind in configurations:
        for k,name,course in layouts:
            cfg=preset(kind,slow=True)
            cfg['map']=course
            cfg['policy'].update(routeMode='practice',training=True,first=0,legacy=False)
            for i in range(5):
                cfg['policy']['seed']=23+i
                w.load(cfg,i==0)
                f=w.ticks(2400,.45,0,0)
                r=f['race']
                assert r['completed']==2 and r['finish']=='complete' and not r['penalty'],(k,r)
                assert r['firstExitTick']>0 and r['firstExitId']=='gate-1',r
                assert r['gateContacts']==0 and not r['sizeWarning'],(k,r)
                assert (r['peakMesh']>.95)==(k in ('frontGrid','rearGrid','both'))
                assert f['car']['fan']==0 and f['car']['suction']==0
                if i==0:
                    poses0=list(poses(w,cfg))
                    q=next(q for q in poses0 if q.tick==r['firstExitTick'])
                    assert abs(q.x-(1.55+.65 if k!='reverse' else 4-1.55-.65))<.003
                    assert abs((q.y-1.5)*1000-r['firstExitOffsetMm'])<.02
                    if kind=='CCD_LINE' and k=='both':snapshot(report/'R22'/'exercise',w,cfg,f)
                rows.append(dict(source='Godot simulation',camera=kind,trial=i+1,scenario=name,target_mps=.45,fan=0,
                         time_s=round(f['t'],3),passed=r['completed'],scrape_mm=round(r['peakScrapeMm'],5),
                         peak_slip_ratio=round(r['peakSlip'],6),mesh_ratio=round(r['peakMesh'],6),frame_contacts=r['gateContacts'],
                         exit_650mm_lateral_mm=round(r['firstExitOffsetMm'],5),width_mm=round(r['peakWidthMm'],4),length_mm=round(r['peakLengthMm'],4)))
            print(kind,k,'5/5',rows[-1]['time_s'],rows[-1]['exit_650mm_lateral_mm'])
    dst=report/'R22'/'exercises.csv'
    with dst.open('w',encoding='utf-8-sig',newline='') as fp:
        writer=csv.DictWriter(fp,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print('PASS',len(rows),'runs, low-speed fan-off, physics only')
if __name__=='__main__':
    (report/'R22').mkdir(exist_ok=True,parents=True)
    with Client(root/'testout'/'r22-exercise') as w:compare(w)
