"""M04/05, V05 and P4-02 physical adjustments, saved project and split-sample UI on packaged GateCar."""
from garageqa import *
def qa(pw,endpoint,target,scratch,out,report):
    browser,page,f=start(pw,endpoint,out,report,1550,970,fast=True,video=scratch/'film' if '--film' in sys.argv else None)
    loc=f.locator
    def shot(name):
        page.wait_for_timeout(245)
        page.screenshot(path=str(out/(name+'.png')))
    def save(name):
        return fetch(page,loc,'#save-setup',out/(name+'.json'))
    def patch(fields,selector,op='load'):
        for key,v in fields.items():loc('#mount-rig [name='+key+']').fill(str(v))
        a,b=load_capture(page,lambda:loc(selector).click())
        expect(loc('#dot')).to_have_class('ready',timeout=18000)
        assert b['ok'] and b['paused'] and b['frame']['tick']==0
        return a,b
    def ack(text):
        expect(loc('#toast')).to_contain_text(text,timeout=13000)
        loc('#toast').click()
    try:
        for kind,angle,gap in [('CCD_LINE',5,8.5),('ANALOG_VIDEO',-5,10)]:
            change(f,kind)
            ref=config(kind)
            name=kind+'-'
            outdata=report[kind]={}
            current=ref['devices'][0]
            loc('[data-tab=car]').click()
            loc('#dim-info').click()
            expect(loc('#dim-total')).to_contain_text('147.900')
            expect(loc('#dim-total')).to_contain_text('138.799')
            shot(name+'allowance')
            path=fetch(page,loc,'#dim-save',out/(name+'allowance.csv'))
            allowance=list(csv.reader(path.read_text(encoding='utf-8-sig').splitlines()))
            assert len(allowance)==15 and abs(float(allowance[-2][2])-138.798859)<.001
            outdata['allowance']=allowance[-2:]
            field=loc('#allowances input[aria-label="线束和软管 X"]')
            for entry,status in [('3.55','临界'),('3.56','超限'),('3.54','范围内'),('-1','0 到 150')]:
                field.fill(entry)
                expect(loc('#dim-total')).to_contain_text(status)
            expect(loc('#dim-save')).to_be_disabled()
            loc('#dim-reset').click()
            expect(loc('#dim-total')).to_contain_text('147.900')
            loc('#dismiss').click()
            loc('#steer-scan').fill('-32')
            shot(name+'assembled')
            loc('#explosion').fill('35')
            shot(name+'exploded')
            loc('#explosion').fill('0')
            for trial,(pitch,height) in enumerate([(angle,gap),(0,9),(-angle,18.5-gap)]):
                cfg,res=patch(dict(rigTilt=pitch,inlet=height),'#mount-rig [type=submit]')
                ack('已同步支架')
                car=cfg['car'];eye=cfg['devices'][0]
                assert car['deck']==.009 and abs(car['clearance']-height*.001)<1e-9
                assert abs(car['rigTilt']-pitch)<1e-9 and abs(eye['pitch']-pitch)<1e-7
                rad=math.radians(pitch)
                rx=current['x']-.089;rz=current['z']-.059
                assert abs(eye['x']-(.089+math.cos(rad)*rx-math.sin(rad)*rz))<1e-7
                assert abs(eye['z']-(.059+math.sin(rad)*rx+math.cos(rad)*rz))<1e-7
                assert abs(car['mass']-ref['car']['mass'])<1e-8
                if pitch:assert abs(car['cg']-ref['car']['cg'])>1e-7
                else:assert abs(car['cg']-ref['car']['cg'])<1e-9
                assert cfg['devices'][1:]==ref['devices'][1:]
                outdata[str(trial)]={'angle':pitch,'inlet_mm':height,'center':[car[k] for k in ['cg','cgy','cgz']],'optic':[eye[k] for k in ['x','y','z','pitch']],'pad_count':len(car['pads'])}
                print(kind,trial,'rig',pitch,height,'mm',outdata[str(trial)])
            shot(name+'adjusted')
            nmc=fetch(page,loc,'#download-nmc',scratch/(name+'adjusted.nmc'))
            meta,glb=parse_nmc(nmc)
            assert meta['cfg']['car']==cfg['car']
            loc('[data-tab=tune]').click()
            original=save(name+'before')
            outdata['before']=sha(original)
            table=fetch(page,loc,'#template',out/(name+'synth.csv'))
            blank=fetch(page,loc,'#empty-log',out/(name+'blank.csv'))
            missing=fetch(page,loc,'#requirements',out/(name+'cases.csv'))
            read=lambda p:p.read_text('utf-8-sig').splitlines()
            assert len(read(table))==2049 and read(blank)==read(table)[:1]
            assert len(read(missing))>310
            outdata['required']=len(read(missing))-1
            bad=scratch/'bad.csv'
            bad.write_text('\n'.join(read(table)[:4]).replace('gray8','cm',1),'utf8')
            loc('#import-calibration').set_input_files(str(bad))
            ack('第 2 行')
            expect(loc('#undo-fit')).to_be_disabled()
            loc('#import-calibration').set_input_files(str(table))
            expect(loc('#detailBody')).to_contain_text('合成自测')
            expect(loc('#detailBody')).to_contain_text('拟更新 16 项')
            loc('#detailBody [data-plot="13"]').click()
            shot(name+'fit')
            loc('#detailBody summary').click()
            matrix=fetch(page,loc,'#report-matrix',out/(name+'scores.csv'))
            assert len(read(matrix))==len(read(missing))
            assert all('证据不足' in row and 'synthetic' in row for row in read(matrix)[1:])
            shot(name+'matrix')
            fit=fetch(page,loc,'#fit-export',out/(name+'assessment.json'))
            values=config_read(fit)
            assert values['source']=='synthetic' and values['config']==kind and len(values['changes'])==16
            assert len(values['observations'])==2048 and all(i['verify']['mae']<1e-6 for i in values['items'])
            outdata.update(data_type=values['source'],records=len(values['observations']),fits=len(values['changes']),mae_max=max(i['verify']['mae'] for i in values['items']))
            fitted,r=patch({},'#fit-apply')
            ack('参数已更新')
            expect(loc('#undo-fit')).to_be_enabled()
            after=config_read(save(name+'applied'))['config']
            assert fitted['calibration']['version']==1 and after['calibration']['source']=='synthetic'
            assert all(abs(d['gain']-1.025)<1e-6 for d in after['devices'])
            undo,r=patch({},'#undo-fit')
            ack('已恢复上一组参数')
            expect(loc('#undo-fit')).to_be_disabled()
            result=save(name+'undo')
            outdata['undo']=sha(result)
            assert config_read(result)==config_read(original)
            assert undo['devices']==cfg['devices']
            print(kind,'undo sha',outdata['undo']==outdata['before'],'required',outdata['required'])
            shot(name+'undo')
            loc('#tune summary').filter(has_text='台架测量转参数').click()
            bench=fetch(page,loc,'#bench-demo',out/(name+'bench.csv'))
            loc('#import-bench').set_input_files(str(bench))
            expect(loc('#detailBody')).to_contain_text('拟更新 15 项')
            expect(loc('#detailBody')).to_contain_text('合成自测')
            shot(name+'bench')
            fit=fetch(page,loc,'#fit-export',out/(name+'bench-assessment.json'))
            assert len(config_read(fit)['bench']['estimates'])==15
            fetch(page,loc,'#bench-export',out/(name+'estimates.csv'))
            new,r=patch({},'#fit-apply')
            ack('参数已更新')
            assert abs(new['physics']['rollRadius']-.01575)<1e-6 and abs(new['car']['r']-.016)<1e-6
            assert abs(new['physics']['zeroDeg']-.6)<1e-6 and new['physics']['leftGain']>1>new['physics']['rightGain']
            undo,r=patch({},'#undo-fit')
            ack('已恢复上一组参数')
            outdata['bench']=dict(estimates=15,synthetic=True,undo=sha(save(name+'bench-undo')))
            assert outdata['bench']['undo']==outdata['before']
            loc('[data-tab=live]').click()
        assert not report.get('errors') and not report.get('external')
    except Exception:
        print('LAST',loc('#toast').text_content(),loc('#engine').text_content())
        shot('failed')
        raise
    finally:
        if '--film' in sys.argv:
            page.close()
            page.video.save_as(out/'rig.webm')
        browser.close()
if __name__=='__main__':run_exe(qa,'rigqa')
