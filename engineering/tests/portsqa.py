"""Run the seven sensor forms, competition limits, timing and NMC persistence against the plugin in GateCar.exe."""
from garageqa import *
def qa(pw,endpoint,target,scratch,out,report):
    browser,page,f=start(pw,endpoint,out,report,1480,985,fast=True,video=scratch/'film' if '--film' in sys.argv else None)
    loc=f.locator
    def shot(name):
        page.wait_for_timeout(215)
        page.screenshot(path=str(out/(name+'.png')))
    def ack(text):
        expect(loc('#toast')).to_contain_text(text,timeout=12000)
        loc('#toast').click()
    def tab(name):loc('[data-tab='+name+']').click()
    def submit(sel='#tuning [type=submit]'):
        cfg,r=load_capture(page,lambda:loc(sel).click())
        assert r['ok'] and r['paused'] and r['steps']==0
        expect(loc('#dot')).to_have_class('ready',timeout=15000)
        return cfg,r
    def edit(d,fields=None,copy=False,err=None):
        tab('tune')
        loc('#ports').click()
        loc(('[data-clone=' if copy else '[data-edit=')+d+']').click()
        for k,v in (fields or {}).items():
            i=loc('#device-form [name='+k+']')
            if type(v) is bool:i.set_checked(v)
            elif k in ('zones','side','mount','decoder'):i.select_option(str(v))
            else:i.fill(str(v))
        if err:
            loc('#device-form [type=submit]').click()
            expect(loc('#dialog-error')).to_contain_text(err)
            loc('#dismiss').click()
            return
        req,r=submit('#device-form [type=submit]')
        ack('已更新')
        return req
    def drive(ms=490):
        tab('live')
        await_click(page,f,'#go','run')
        page.wait_for_timeout(ms)
        r=await_click(page,f,'#go','pause')
        assert r['ok'] and r['steps']>=50
        return {s['id']:s for s in r['frame']['sensors']}
    def fault(d,mode):
        loc('[data-port='+d+']').click()
        loc('#detailBody [name=fault]').select_option(mode)
        r=await_click(page,f,'#set-fault','fault')
        expect(loc('#detail')).to_be_hidden()
        return next(q for q in r['frame']['sensors'] if q['id']==d)
    try:
        tab('tune')
        loc('#slow-rate').click()
        expect(loc('#budget')).to_contain_text('3.2002')
        cfg,r=submit()
        ack('参数已应用')
        assert cfg['camera']['clockHz']==500000 and cfg['camera']['driveHz']==1000000
        loc('#optics [name=clockHz]').fill('0.32')
        expect(loc('#budget')).to_contain_text('5 ms')
        loc('#tuning [type=submit]').click()
        ack('5 ms')
        loc('#optics [name=clockHz]').fill('31')
        loc('#tuning [type=submit]').click()
        ack('30 MHz')
        loc('#slow-rate').click()
        devices={d['id']:d['kind'] for d in cfg['devices']}
        ids=dict(eye='altEye',coilQ='coilB',ir3='irB',tof='tofB',imu='imuB',echoL='echoB',rearR='rearB')
        report['clones']=[]
        for no,(key,newid) in enumerate(ids.items()):
            fields=dict(id=newid,yaw=-18+no*3,bias=0.1*(no+1),y=-17-no,delayMs=7+no)
            if key=='coilQ':fields.update(demod=True,phaseDeg=24)
            if key=='tof':fields.update(zones=4,hz=45,range=2.3,dualReturn=True)
            if key=='echoL':fields.update(phaseMs=49,acousticGuard=False)
            if key=='rearR':fields.update(side=0,counts=800,decoder=3,ratio=2.5,missRate=1.25)
            if key=='imu':fields.update(gyroOnly=True)
            if key=='ir3':fields.update(emitter=False)
            cfg=edit(key,fields,True)
            d=cfg['devices'][-1]
            assert d['id']==newid and d['kind']==devices[key]
            assert abs(d['y']*1000-fields['y'])<1e-7 and d['yaw']==fields['yaw'] and abs(d['bias']-fields['bias'])<1e-7
            report['clones'].append(d)
            print('added',key,newid,d['kind'],d['yaw'])
        edit('eye',dict(id='eye3'),True,'最多同时启用')
        edit('irB',dict(id='coilB'),False,'设备 ID 重复')
        edit('tofB',dict(zones=8,hz=20),False,'采样率')
        cfg=edit('tof',dict(id='single',zones=1,hz=36),True)
        assert len(cfg['devices'])==24
        sample=drive(910)
        assert len(sample)==24 and all(z['seq']>0 for z in sample.values())
        for d,n in [('tof',64),('tofB',32),('single',1)]:assert len(sample[d]['quality'])==n
        c=sample['coilB']
        assert c['aux'][:2]==[150000,600000] and len(c['aux'])==72
        loc('[data-port=coilB]').click()
        expect(loc('#coil-stats')).to_contain_text('相位')
        shot('dft')
        fetch(page,loc,'#coil-save',out/'wave.csv')
        import csv
        rows=list(csv.DictReader((out/'wave.csv').open(encoding='utf-8-sig')))
        assert len(rows)==64 and [int(t['adc12']) for t in rows]==c['aux'][8:]
        report['dft']=dict(ports=len(sample),raw_samples=len(rows),timestamp=rows[0]['sample_s'],chip=c['encoding'],aux=c['aux'][:8])
        loc('#dismiss').click()
        assert sample['rearB']['aux'][0]==3 and len(sample['tofB']['data'])==32
        assert sample['imuB']['valid'] and len(sample['imuB']['data'])==3
        for d in ['eye','altEye']:
            z=sample[d]
            assert z['width']==1500 and z['height']==1 and z['aux'][:2]==[5e5,1e6]
            assert abs(z['aux'][4]-z['aux'][3]-1546/5e5)<1e-8
        report['samples']={k:[v['seq'],v['status'],len(v['quality'])] for k,v in sample.items()}
        for d,n in [('2','1 × 1'),('1','4 × 4'),('0','8 × 8')]:
            loc('#tof-select').select_option(d)
            expect(loc('#zones')).to_have_text(n)
            shot('zones-'+d)
            if d=='1':
                expect(loc('#return-select')).to_be_visible()
                loc('#return-select').select_option('1')
                expect(loc('#tof-caption')).to_have_text('第二回波最小值')
                shot('secondary')
            else:expect(loc('#return-select')).to_be_hidden()
        loc('#imu-select').select_option('1')
        loc('#sonar-select').select_option('2')
        expect(loc('#echoL-name')).to_have_text('echoB')
        loc('#eye-zoom').click()
        loc('#detailBody [name=probe]').select_option('altEye')
        shot('eye2')
        loc('#dismiss').click()
        frozen=fault('tofB','freeze')
        assert not frozen['valid'] and frozen['status']=='freeze'
        after=drive()
        assert after['tofB']['seq']==frozen['seq'] and after['tof']['seq']>sample['tof']['seq']
        assert fault('tofB','ok')['status']=='recovering'
        assert drive()['tofB']['seq']>frozen['seq']
        assert fault('rearR','disabled')['status']=='disabled'
        expect(loc('#device-count')).to_have_text('23 / 24')
        await_click(page,f,'#reset','load')
        expect(loc('#device-count')).to_have_text('24 / 24')
        assert drive()['rearR']['seq']>0
        edit('rearL',dict(enabled=False))
        loc('[name=legacy]').select_option('true')
        loc('[name=competition]').check()
        expect(loc('[name=legacy]')).to_be_disabled()
        expect(loc('[name=legacy]')).to_have_value('false')
        cfg,r=submit()
        ack('参数已应用')
        assert cfg['policy']['competition'] and not cfg['policy']['legacy']
        report['switch']=[]
        for kind in ('CCD_LINE','ANALOG_VIDEO','CCD_LINE'):
            change(f,kind)
            s=drive()
            expect(loc('#policy-hint')).to_contain_text('编码器关闭')
            loc('[data-port=rearL]').click()
            expect(loc('#set-fault')).to_be_disabled()
            loc('#dismiss').click()
            enc={k:v['status'] for k,v in s.items() if v['kind']=='encoder'}
            assert len(enc)==(2 if kind=='ANALOG_VIDEO' else 3)
            assert all(enc[k]=='disabled' and s[k]['seq']==0 for k in enc)
            report['switch'].append({kind:enc})
            shot('policy-'+kind)
        tab('tune')
        loc('[name=competition]').uncheck()
        cfg,r=submit()
        ack('参数已应用')
        enabled={d['id']:d['enabled'] for d in cfg['devices'] if d['kind']=='encoder'}
        assert enabled==dict(rearL=False,rearR=True,rearB=True)
        report['restore']=enabled
        tab('car')
        nmc=fetch(page,loc,'#download-nmc',out/'24ports.nmc')
        meta,glb=parse_nmc(nmc)
        assert meta['cfg']['devices']==cfg['devices']
        tab('tune')
        loc('#ports').click()
        loc('[data-edit=rearB]').click()
        smaller,r=submit('#remove-port')
        assert len(smaller['devices'])==23
        expect(loc('[data-edit=rearB]')).to_have_count(0)
        loc('#dismiss').click()
        loc('#import-car').set_input_files(str(nmc))
        ack('载入便携车模')
        tab('live')
        loaded,r=load_capture(page,lambda:loc('#go').click())
        assert loaded['devices']==cfg['devices'] and loaded['camera']==cfg['camera']
        page.wait_for_timeout(600)
        stop=await_click(page,f,'#go','pause')
        assert len(stop['frame']['sensors'])==24
        report['roundtrip']=dict(same=True,steps=stop['steps'],sha256=sha(nmc))
        print('PASS roundtrip, competition, independent sampling')
        tab('tune')
        loc('[name=shortLine]').check()
        expect(loc('#line-note')).to_contain_text('129')
        tsl,r=submit()
        ack('参数已应用')
        assert tsl['camera']['shortLine'] and tsl['camera']['driveHz']==tsl['camera']['clockHz']==500000
        v=edit('imuB',dict(magnetometer=True,earthX=23.75,magNoise=0))
        assert next(d for d in v['devices'] if d['id']=='imuB')['gyroOnly']==False
        edit('imu',dict(id='accel',accelOnly=True),True)
        sm=drive()
        assert sm['eye']['width']==128 and sm['altEye']['width']==128 and sm['eye']['aux'][8]==2
        assert sm['accel']['aux'][0]==2 and len(sm['accel']['data'])==3 and len(sm['imuB']['data'])==9
        report['expanded']=dict(imu9=sm['imuB']['data'],a3=sm['accel']['data'],tsl=sm['eye']['aux'])
        loc('#imu-select').select_option('1')
        loc('#imu').scroll_into_view_if_needed()
        shot('9axis')
        loc('#eye-zoom').click()
        expect(loc('#detailTitle')).to_have_text('TSL1401CL 读出')
        wave=fetch(page,loc,'#save-sample',out/'TSL1401-scan.csv')
        assert len(wave.read_text('utf-8-sig').splitlines())==129
        shot('128pixels')
        loc('#dismiss').click()
        tab('record')
        fetch(page,loc,'#export-replay',out/'25ports.nmr')
        loc('#replay-now').click()
        expect(loc('#seek')).to_be_visible(timeout=15000)
        loc('#timeline').fill(loc('#timeline').get_attribute('max'))
        tab('live')
        expect(loc('#eye-name')).to_contain_text('TSL1401')
        loc('[data-port=imuB]').click()
        expect(loc('#device-values')).to_contain_text('deg/s,g,uT')
        shot('replay-9axis')
        loc('#dismiss').click()
        print('PASS 128 pixels, 25 ports, 9-axis and replay')
        assert not report.get('errors') and not report.get('external')
    except Exception:
        print('LAST',loc('#toast').text_content(),loc('#engine').text_content(),loc('#dialog-error').all_text_contents())
        shot('failed')
        raise
    finally:
        if '--film' in sys.argv:
            page.close()
            page.video.save_as(out/'ports.webm')
        browser.close()
if __name__=='__main__':run_exe(qa,'portsqa')
