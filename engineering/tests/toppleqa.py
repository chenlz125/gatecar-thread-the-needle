"""Import the plugin ZIP through GateCar and exercise the calibration assistant and tilt replay."""
from garageqa import *
import csv

def qa(pw,endpoint,target,scratch,out,report):
    browser,page,f=start(pw,endpoint,out,report,1510,970,fast=True)
    loc=f.locator
    def save(sel,name):
        with page.expect_download(timeout=20000) as event:loc(sel).click()
        event.value.save_as(out/name)
        return out/name
    def shot(name):
        page.wait_for_timeout(200)
        page.screenshot(path=str(out/(name+'.png')))
    try:
        with page.expect_response(lambda z:playerop(z)=='load',timeout=18000) as event:
            loc('#course').select_option('topple')
        a=event.value.json()
        assert a['ok'] and len(a['frame']['posts'])==3,a.get('error','')
        expect(loc('#go')).to_be_enabled()
        loc('#gas').fill('1')
        await_click(page,f,'#go','run')
        expect(loc('#clock')).not_to_have_text('00:00.000')
        page.wait_for_timeout(1900)
        frame=await_click(page,f,'#go','pause')['frame']
        print('paused',frame['tick'],[p['tilt'] for p in frame['posts']])
        loc('[data-tab=record]').click()
        expect(loc('#tilt0')).to_contain_text('已倒')
        expect(loc('#tilt1')).to_contain_text('已倒')
        expect(loc('#tilt2')).to_contain_text('直立')
        loc('#tilt0').scroll_into_view_if_needed()
        shot('topple')
        raw=save('#export-posts','posts.csv')
        with raw.open(encoding='utf-8-sig') as file:rows=list(csv.DictReader(file))
        assert len(rows)==(frame['tick']+1)*3
        report['poseRows']=len(rows)
        nmr=save('#export-replay','three.nmr')
        loc('#import-replay').set_input_files(str(nmr))
        expect(loc('#seek')).to_be_visible(timeout=16000)
        for tick,label in [(100,'balance'),(176,'tilt'),(194,'fallen')]:
            loc('#timeline').fill(str(tick))
            expect(loc('#clock')).to_have_text('00:00.'+str(tick*5).zfill(3))
            loc('#tilt0').scroll_into_view_if_needed()
            shot(label)
        loc('[data-view=top]').click()
        page.wait_for_timeout(450)
        shot('above')
        loc('[data-view=follow]').click()
        loc('#timeline').fill(str(frame['tick']))
        expect(loc('#tilt0')).to_contain_text('已倒')
        loc('#timeline').fill('1')
        expect(loc('#tilt0')).to_contain_text('直立')
        loc('#exitReplay').click()
        expect(loc('#seek')).not_to_be_visible()
        loc('[data-tab=tune]').click()
        loc('#pair-wizard').click()
        expect(loc('#pair-run')).to_be_visible()
        loc('#detailBody summary').first.click()
        shot('pair')
        ref=save('#ref-export','reference.csv')
        assert ref.stat().st_size>1024
        sim=save('#pair-sim','sim.csv')
        obs=save('#pair-obs','obs.csv')
        loc('#pair-model').set_input_files(str(sim))
        loc('#pair-actual').set_input_files(str(obs))
        loc('#pair-offset').fill('2')
        loc('#pair-run').click()
        expect(loc('#detailBody')).to_contain_text('配对 2048 条')
        expect(loc('#detailBody')).to_contain_text('合成自测')
        shot('preview')
        save('#pair-save','paired.csv')
        res=json.loads(save('#fit-export','paired.json').read_text(encoding='utf-8-sig'))
        assert res['pairing']['unmatched']==0 and res['pairing']['inputs'][0]['sha256']==sha(sim)
        report['matched']=len(res['observations'])
        assert report['matched']==2048
        assert await_click(page,f,'#fit-apply','load')['ok']
        expect(loc('#undo-fit')).to_be_enabled()
        assert await_click(page,f,'#undo-fit','load')['ok']
        expect(loc('#undo-fit')).to_be_disabled()
        loc('#cylinder-tests summary').click()
        loc('#cylinder-0 [name=leanDeg]').fill('45')
        test=await_click(page,f,'#tuning [type=submit]','load')
        assert abs(test['frame']['posts'][0]['tilt']-45)<.01
        report['angleEdit']=True
        print('topple, export, replay, pairing, apply, rollback and angle PASS')
    except Exception:
        shot('error')
        print('Toast',loc('#toast').text_content(),'dialog',loc('#detailBody').text_content()[-350:])
        raise
    finally:browser.close()
if __name__=='__main__':run_exe(qa,'toppleqa')
