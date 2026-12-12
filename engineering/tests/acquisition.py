"""Run the packaged Unity simulation through the same bridge the studio uses.
S-08 and V-04 count valid *deliveries*, fields, and raw file content separately.
S-09 injects all seven fault states per selected port, with recovery and reload.
"""
from world import *
import hashlib
from unpack import decode

folder=report/'acquisition'
folder.mkdir(exist_ok=True,parents=True)
def fixture(kind):
    path=plugin/'models'/'NeedleMini'/(kind+'.nmc')
    blob=path.read_bytes()
    magic,size=struct.unpack_from('<II',blob)
    assert magic==0x31434d4e
    head=json.loads(blob[8:8+size])
    assert head['hash']==hashlib.sha256(blob[8+size:]).hexdigest()
    c=head['cfg']
    assert len(head['binding']['mounts'])==16 and c['devices']==preset(kind)['devices']
    c['mode']='manual'
    return scene(c,[column(.93,1.5)],origin=(.5,1.5,0),gates=[(1,1.5,0),(2.1,.5,25),(3.3,2.4,-10)],name='采集节拍 · 静车白柱')
def count(w):return {v['id']:v for v in w.last['counters']}
def cadence(w,kind):
    c=fixture(kind)
    rules={d['id']:d for d in c['devices']}
    assert {v['kind'] for v in rules.values()}=={'camera','photo','imu','mag','encoder','tof','sonar'}
    assert rules['coilQ']['yaw']!=rules['coilL']['yaw']
    w.load(c,True)
    w.ticks(199);initial=count(w)
    a=time.perf_counter()
    f=w.ticks(12000)
    final=count(w)
    dur=time.perf_counter()-a
    assert f['tick']==12199 and not f['race']['ended']
    for id,s in final.items():
        diff={k:v-initial[id][k] for k,v in s.items() if k!='id'}
        assert abs(diff['delivered']-round(60*rules[id]['hz']))<=1,(id,s,diff)
        assert s['peak']<=8 and s['lost']==0
        if id=='eye':
            if kind=='CCD_LINE':assert diff['rows']==12000
            else:assert diff['fields']==3000 and diff['samples']==1500
    name=folder/kind
    w.export(name.with_suffix('.zip'))
    w.archive(name.with_suffix('.nmr'))
    print(kind,'recorded',f['tick'],'in',round(dur,3),'s',flush=True)
    valid=dict.fromkeys(rules,0);seen=valid.copy();peak=valid.copy();first={};last={};nextseq={}
    worst=(0.0,None)
    actual={}
    lasttick=-1
    h=hashlib.sha256()
    for packet in w.samples():
        tick=packet['tick'];assert tick==lasttick+1
        lasttick=tick
        for k,s in packet['ports'].items():
            if not s['fresh'] or tick<200:continue
            d=rules[k]
            if k in nextseq:assert s['seq']==nextseq[k]
            nextseq[k]=s['seq']+1
            seen[k]+=1;valid[k]+=s['valid']
            need=d['delayMs']
            if d['kind']=='sonar':need=max(need,(s['aux'][1]-s['sample_s'])*1000)
            late=1000*(s['delivery_s']-s['sample_s'])-need
            first.setdefault(k,s['sample_s']);last[k]=s['delivery_s']
            assert -1e-4<=late<=5.0001 and abs(s['delivery_s']-tick*.005)<1e-5,(k,tick,late)
            peak[k]=max(peak[k],late)
            if k=='eye':
                assert (s['width'],s['height'])==((1500,1) if kind=='CCD_LINE' else (320,240))
                assert len(s['image'])==s['width']*s['height']
                h.update(s['image'])
            if late>worst[0]:worst=(late,k)
    assert lasttick==12199
    assert seen==valid,(seen,valid)
    with name.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['id','kind','rate_Hz','expected','delivered','valid','first_sample_s','last_delivery_s','configured_ms','max_quantization_ms','queue_peak','lost','fields','lines'])
        for k,d in rules.items():
            expected=60*d['hz'];assert abs(expected-valid[k])<=1,(k,expected,valid[k])
            writer.writerow([k,d['kind'],d['hz'],expected,seen[k],valid[k],first[k],last[k],d['delayMs'],round(peak[k],6),final[k]['peak'],final[k]['lost'],final[k]['fields']-initial[k]['fields'],final[k]['rows']-initial[k]['rows']])
    # Independently expand the same ZIP with the delivered SDK reader.
    with tempfile.TemporaryDirectory(dir=root/'testout') as scratch:
        target=Path(scratch)/'read'
        decode(name.with_suffix('.zip'),target)
        decoded=dict.fromkeys(rules,0)
        with (target/'channels.csv').open(encoding='utf-8-sig') as stream:
            for row in csv.DictReader(stream):
                if 200<=int(row['tick'])<12200 and row['fresh']=='1':decoded[row['device']]+=1
        assert seen==decoded,(seen,decoded)
    print(kind, 'OK',sum(seen.values()), 'valid deliveries; maximum added wait',worst,'camera SHA-256',h.hexdigest(),flush=True)
    # Same wall-free clock with all recording disabled.
    w.load(c,False);w.ticks(12199)
    assert final==count(w)
    return dict(devices=len(rules),valid=sum(valid.values()),worst_ms=worst[0],worst=worst[1],rawCameraSha256=h.hexdigest(),eye=seen['eye'],counts=final,without_recording=True)
def faults(w,kind):
    c=fixture(kind)
    for d in c['devices']:d.update(noise=0,walk=0)
    w.load(c,True);f=w.ticks(100)
    keys=['eye','ir3','coilL','tof','imu','echoL','rearL']
    rows=[]
    def log(f,id,state):
        s=ports(f)[id]
        rows.append([f['tick'],id,s['kind'],state,s['status'],s['valid'],s['fresh'],s['seq'],s['age'],s['time'],s['delivered'],len(s['data']),json.dumps(s['data'][:6])])
        return s
    for id in keys:
        for mode in ('noise','bias','delay','offline','freeze','drop','disabled'):
            baseline=log(f,id,'before')
            assert baseline['valid'],(id,baseline['status'])
            f=w.frame('fault',id=id,value=mode)
            guard='rearR'
            seq=ports(f)[guard]['seq']
            bad=w.ticks(53)
            z=log(bad,id,mode)
            assert ports(bad)[guard]['seq']==seq+53
            if mode in ('offline','freeze','drop','disabled'):
                assert not z['fresh'] and not z['valid'] and z['status']==mode,(id,mode,z['status'])
                if mode=='freeze':assert z['age']>=265 and z['seq']==baseline['seq']
                if mode=='disabled':
                    a=count(w)[id];w.ticks(24);assert count(w)[id]['samples']==a['samples']
            else:
                assert z['valid'] and z['seq']>baseline['seq']
                if mode=='delay':assert z['delivered']-z['time']>=.08499
            w.frame('fault',id=id,value='ok');f=w.ticks(48);z=log(f,id,'recover')
            assert z['valid'] and z['status'] in ('ok','partial') and z['age']<100,(id,mode,z['status'])
    out=folder/(kind+'-faults')
    w.export(out.with_suffix('.zip'));w.archive(out.with_suffix('.nmr'))
    with out.with_suffix('.csv').open('w',newline='',encoding='utf-8-sig') as file:
        writer=csv.writer(file);writer.writerow(['tick','id','kind','injection','status','valid','fresh','seq','age_ms','time_s','delivered_s','values','head']);writer.writerows(rows)
    assert len([e for e in f['events'] if e['type']=='fault'])==98
    f=w.frame('reset')
    assert f['tick']==0 and all(not z['fresh'] and z['seq']==0 for z in ports(f).values())
    print(kind, 'OK 49 interventions and 49 recoveries, independent guard, reset')
    return 49
if __name__=='__main__':
    meta={}
    with Client(root/'testout'/'acquire') as w:
        for kind in configurations:
            meta[kind]={}
            for job in [faults,cadence]:
                if len(sys.argv)==1 or job.__name__ in sys.argv:
                    meta[kind][job.__name__]=job(w,kind)
    (folder/('results'+('-'+sys.argv[-1] if len(sys.argv)>1 else '')+'.json')).write_text(json.dumps(meta,indent=2))

