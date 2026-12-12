"""Offline STEP import, SHA-256-based preset, arbitrary STEP, NMC and Unity motion."""
from garageqa import *
def qa(pw,endpoint,target,scratch,out,report):
    browser,page,f=start(pw,endpoint,out,report,1440,900,fast=True,video=scratch/'capture' if '--film' in sys.argv else None)
    loc=f.locator
    def shot(name):
        page.wait_for_timeout(275)
        page.screenshot(path=str(out/(name+'.png')))
    def load(path,txt):
        toast=loc('#toast')
        if toast.is_visible():toast.click()
        t=time.monotonic()
        loc('#import-car').set_input_files(str(path))
        expect(toast).to_contain_text(txt,timeout=105000)
        print(path.name,round(time.monotonic()-t,2),toast.inner_text(),flush=True)
        toast.click()
        return round(time.monotonic()-t,2)
    def ride():
        loc('[data-tab=live]').click()
        expect(loc('#go')).to_be_enabled(timeout=12000)
        loc('#gas').fill('0.4')
        ready,r=load_capture(page,lambda:loc('#go').click())
        expect(loc('#go')).to_have_text(re.compile('暂停'),timeout=18000)
        page.wait_for_timeout(860)
        r=await_click(page,f,'#go','pause')
        assert r['steps']>40 and r['frame']['car']['x']>.41 and len(r['frame']['sensors'])==16
        print('drive',r['steps'],r['frame']['car']['x'])
        return ready,r
    try:
        loc('[data-tab=car]').click()
        bad=scratch/'incomplete.step'
        bad.write_bytes(b'ISO-10303-21;\nHEADER;\nFILE_NAME;\n')
        load(bad,'标志不完整')
        report['truncated_header_rejected']=True
        for kind in ['ANALOG_VIDEO','CCD_LINE','OTHER']:
            stock=kind!='OTHER'
            if stock:
                p=work/'release'/'SWC'/('NeedleMini_'+kind+'.step')
                assert p.is_file()
                rec=report[kind]={'sha':sha(p)}
                rec['import_seconds']=load(p,'已匹配')
                expect(loc('#garage-title')).to_contain_text(kind)
                expect(loc('#mount-rig')).to_be_visible()
                assert '68 个部件' in loc('#car').inner_text()
                loc('#steer-scan').fill('32')
                shot(kind+'-step')
                loc('#car-info').click()
                expect(loc('#detailBody')).to_contain_text(rec['sha'])
                loc('#dismiss').click()
            else:
                base=work/'release'/'SWC'/'NeedleMini_CCD_LINE.step'
                p=scratch/'自建小车.stp'
                p.write_bytes(base.read_bytes().replace(b'NeedleMini_CCD_LINE.step',b'MyModel.stp',1))
                rec=report[kind]={'sha':sha(p)}
                assert sha(p)!=sha(base)
                rec['import_seconds']=load(p,'请检查比例')
                expect(loc('#go')).to_be_disabled()
                expect(loc('#download-nmc')).to_be_disabled()
                loc('#shell-bind').click()
                loc('#guess').click()
                expect(loc('#dimensions')).to_contain_text('预计轴距',timeout=15500)
                rec['guess']=[loc('#detailBody [name=w'+str(n)+']').input_value() for n in range(4)]
                assert rec['guess']==['NM_Wheel#3','NM_Wheel#4','NM_Wheel','NM_Wheel#2']
                loc('#detailBody [name=confirmed]').check()
                shot('rebind')
                loc('#detailBody [type=submit]').click()
                expect(loc('#guess')).not_to_be_visible(timeout=22000)
                expect(loc('#mount-rig')).not_to_be_visible()
                shot('personal')
            nmc=fetch(page,loc,'#download-nmc',scratch/(kind+'.nmc'))
            meta,glb=parse_nmc(nmc)
            cfg=meta['cfg']
            assert cfg['car']['source']==(config(kind)['car']['source'] if stock else sha(p))
            assert meta['binding']['confirmed'] and meta['binding']['ack']==stock
            if stock:assert len(meta['binding']['mounts'])==16
            assert cfg['camera']['kind']==(kind if stock else 'CCD_LINE')
            assert sha(p)==rec['sha']
            original=config(cfg['camera']['kind'])['car']
            rec['initial']={k:cfg['car'][k] for k in ['axle','track','r','tread','xmin','xmax','width','height']}
            for key,v in rec['initial'].items():assert abs(v-original[key])<.001
            rec.update(binding=meta['binding'],glb=meta['hash'])
            await_config,r=ride()
            rec.update(steps=r['steps'],last=r['frame']['car'],channels=len(r['frame']['sensors']))
            assert await_config['car']['source']==cfg['car']['source']
            shot(kind+'-drive')
            loc('[data-tab=car]').click()
            load(nmc,'便携车模')
            result=fetch(page,loc,'#download-nmc',scratch/(kind+'-copy.nmc'))
            meta2,g2=parse_nmc(result)
            assert meta2['binding']==meta['binding'] and g2==glb
            again,r2=ride()
            assert again['car']==await_config['car']
            rec.update(reopened=r2['steps'])
            loc('[data-tab=car]').click()
        assert not report.get('errors') and not report.get('external')
    except Exception:
        print('LAST',loc('#toast').text_content(),loc('#engine').text_content())
        shot('failed')
        raise
    finally:
        if '--film' in sys.argv:
            page.close()
            page.video.save_as(out/'step.webm')
        browser.close()
if __name__=='__main__':run_exe(qa,'stepqa')
