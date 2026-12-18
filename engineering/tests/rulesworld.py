"""R22 acceptance with the distributed Godot player, real NMR archives and no map on the controller wire."""
from rig import *

def draw(kind,routes=((1,2,3),),slow=False,**options):
    cfg=preset(kind,slow=slow)
    cfg['policy'].update(routeMode='draw',training=False,first=-1,legacy=False,interruptions=False,
                         routes=[['gate-'+str(i) for i in row] for row in routes])
    cfg['policy'].update(options)
    return cfg

def finish(frame,order,penalty=0):
    r=frame['race']
    assert r['finish']=='complete' and r['ended'] and not r['active'] and not r['blackout'],r
    assert r['startTick']==0 and r['stopTick']==frame['tick'] and abs(frame['t']-r['stopTick']*.005)<1e-6
    assert r['completed']==r['total']==len(order) and r['penalty']==penalty,r
    assert r['passed']==r['planned']==['gate-'+str(i) for i in order]
    assert 110<r['peakLengthMm']<155 and 100<r['peakWidthMm']<155
    assert r['gateContacts']==0 and r['peakMesh']>.5 and r['peakSlip']>=0
    print('finish',order,'seconds',frame['t'],'penalty',r['penalty'],'width mm',round(r['peakWidthMm'],2))

def run(w):
    out=report/'R22'
    out.mkdir(exist_ok=True,parents=True)
    for kind in configurations:
        cfg=draw(kind)
        state=w.load(cfg,True)
        r=state['race']
        assert r['routeMode']=='draw' and r['active']=='gate-1' and r['planned']==[] and r['stopTick']==-1
        end=w.ticks(2400,.59,0,.62)
        finish(end,[1,2,3])
        assert end['car']['x']<3.26,'beam must stop before the vehicle centre reaches the last gate'
        snapshot(out/(kind+'-heat'),w,cfg,end)
        cfg=draw(kind,slow=True)
        objects={item['type']:item for item in reversed(cfg['map']['objects'])}
        gate,post=objects['gate'],objects['cylinder']
        post.update(x=gate['x'],y=gate['y']+.6)
        objects['bump'].update(x=gate['x']-.27,y=gate['y'])
        objects['grid'].update(x=gate['x']+.24,y=gate['y'],length=.23,width=.16,angle=27)
        for opening in (.004,.010):
            objects['grid']['pitch']=opening
            assert w.load(cfg)['race']['routeMode']=='draw'
        for key,value,error in [('radius',.099,'200 mm diameter'),('height',.201,'200 mm high'),
                                ('leanDeg',15,'upright'),('y',gate['y']+.599,'Cylinder <500 mm')]:
            original=post.get(key,0)
            post[key]=value
            try:w.load(cfg)
            except ValueError as e:assert error in str(e),e
            else:raise AssertionError('Invalid post accepted: '+key)
            post[key]=original
        print(kind,'PASS upright 200 mm cylinder, 499/500 mm clearance and near-gate grid/hill')
    cfg=draw('ANALOG_VIDEO')
    for width in (80,160,320):
        cfg['camera'].update(palWidth=width,rgb=True)
        w.load(cfg,True)
        w.ticks(40,raw=True)
        eye=[p['ports']['eye'] for p in w.samples() if p['ports'].get('eye',{}).get('fresh')]
        assert len(eye)>=4
        for sample in eye:
            assert (sample['width'],sample['height'])==(width,width*3//4)
            assert len(sample['rgb'])==3*len(sample['image'])==3*width*width*3//4
            assert len(sample['tiny'])==4800 and len(sample['wave'])==1728
            if width==80:assert sample['image']==sample['tiny']
        w.archive(out/f'pal-{width}.nmr')
        print('PAL',width,len(eye),'frames, Y8',len(eye[-1]['image']),'RGB',len(eye[-1]['rgb']))
    cfg=draw('CCD_LINE',[(1,1,1,2,3)],slow=True)
    cfg['physics']['driveAxle']='all'
    w.load(cfg,True)
    for v,x,number in [(.47,1.47,1),(-.38,.98,2)]:
        for _ in range(28):
            f=w.ticks(40,v,0,.5)
            if (f['car']['x']-x)*v>=0:break
        assert f['race']['completed']==number and f['race']['active']=='gate-1',f['race']
    end=w.ticks(2000,.48,0,.5)
    finish(end,[1,1,1,2,3])
    snapshot(out/'return',w,cfg,end)
    cfg=draw('CCD_LINE',[(3,)],slow=True)
    w.load(cfg,True)
    end=w.ticks(2200,.53,0,.5)
    finish(end,[3],30)
    assert [v['add'] for v in end['events'] if v['type']=='inactive']==[0,30]
    snapshot(out/'penalty',w,cfg,end)
    cfg=draw('CCD_LINE',[],slow=True,visits=20)
    cfg['map']['objects']=cfg['map']['objects'][:1]+[
        dict(type='gate',id='g'+str(i+1),x=.64+.64*(i%5),y=.92+1.11*(i//5),angle=i*7,width=.27,height=.27) for i in range(10)]
    # G6 is rotated. Its centre clears 50 cm but the corner of its base does not.
    try:w.load(cfg)
    except ValueError as e:assert 'Gate clearance <500 mm: g6' in str(e),e
    else:raise AssertionError('rotated gate footprint ignored')
    cfg['map']['objects'][6]['x']=.7
    first=w.load(cfg)['race']
    assert first['total']==20 and first['poolSize']==30 and w.load(cfg)['race']==first,first
    print('10 gates, 20 visits, 30 routes, deterministic draw',first['routeNumber'])
    cfg=draw('ANALOG_VIDEO',slow=True,interruptions=True,minSwitch=.5,maxSwitch=.5,blackout=1,downMin=2.5,downMax=2.5)
    w.load(cfg,True)
    # Keep the crossing inside the same blackout despite higher rolling resistance at 55% fan.
    f=w.ticks(420,.68,0,.55)
    assert f['race']['completed']==1 and f['race']['blackout'] and not f['race']['active'],f['race']
    f=w.ticks(180)
    assert f['race']['active']=='gate-2' and not f['race']['blackout']
    assert [(e['type'],e['tick']) for e in f['events'] if e['type'] in ('blackout','restore')]==[('blackout',100),('restore',600)]
    print('dark interval 0.500–3.000 s retained across valid crossing')
    cfg['policy']['blackout']=0
    w.load(cfg,True)
    f=w.ticks(105)
    assert f['race']['target']=='gate-2' and f['race']['completed']==0
    print('early switch keeps outstanding visits, no free pass')
    cfg['maxSeconds']=1
    w.load(cfg,True)
    timeout=w.ticks(300)
    assert timeout['tick']==200 and timeout['race']['finish']=='timeout'
    assert timeout['race']['stopTick']==200 and timeout['race']['active']=='' and timeout['race']['completed']==0
    snapshot(out/'timeout',w,cfg,timeout)
    print('timeout stops and closes all emitters at 1.000 s')
if __name__=='__main__':
    with Client(root/'testout'/'r22') as w:run(w)
