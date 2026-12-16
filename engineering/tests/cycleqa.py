"""Repeated release and restart, separate saved settings, and switching while driving."""
from exeqa import *
from actionqa import child_of,get_child_windows
import re
def fetch(page,loc,selector,path):
    with page.expect_download(timeout=26000) as event:loc(selector).click()
    event.value.save_as(path)
    return path
def config_read(path):return json.loads(path.read_text(encoding='utf8'))
def load_capture(page,choose):
    with page.expect_response(lambda z:playerop(z)=='load',timeout=24000) as evt:choose()
    r=evt.value
    return r.request.post_data_json['config'],r.json()
def demo(pw,endpoint,target,scratch,out,report):
    times=4 if '--short' in sys.argv else 20
    browser,page,f=start(pw,endpoint,out,report,1440,900,fast=True)
    log=report['changes']=[]
    levels=report['cycles']=[]
    try:
        loc=f.locator
        proc,hostp=None,None
        def cycle(n):
            kind=('ANALOG_VIDEO' if n%2 else 'CCD_LINE')
            if n==1:
                await_click(page,f,'#go','run')
                page.wait_for_timeout(400)
            cfg,r=load_capture(page,lambda:loc('[data-camera='+kind+']').click())
            expect(loc('#go')).to_be_enabled(timeout=15000)
            assert r['ok'] and r['paused'] and r['steps']==0 and r['config']==kind
            assert r['frame']['tick']==0
            expected=config(kind)
            assert cfg['car']['mass']==expected['car']['mass']
            assert cfg['camera']==expected['camera']
            eye=next(z for z in cfg['devices'] if z['kind']=='camera')
            assert eye==next(z for z in expected['devices'] if z['kind']=='camera')
            before=next(z for z in r['frame']['sensors'] if z['kind']=='camera')
            assert not before['valid'] and before['seq']==0 and not before.get('image')
            assert loc('#engine').inner_text()=='Godot 已连接'
            expect(loc('[data-camera='+kind+']')).to_have_attribute('aria-pressed','true')
            log.append(dict(n=n,id=kind,kg=cfg['car']['mass'],hz=cfg['camera']['clockHz'],init_seq=before['seq'],visual_id=eye['id'],placement=[eye[k] for k in ('x','y','z')],tick=r['steps'],paused=r['paused'],source=cfg['car']['source']))
            if n in (1,2):
                loc('[data-tab=tune]').click()
                p=fetch(page,loc,'#save-setup',out/(kind+'.json'))
                assert config_read(p)['config']['camera']==cfg['camera']
                loc('[data-tab=live]').click()
            run=await_click(page,f,'#go','run')
            page.wait_for_timeout(350)
            stop=await_click(page,f,'#go','pause')
            final=next(z for z in stop['frame']['sensors'] if z['kind']=='camera')
            assert stop['paused'] and final['seq']>0 and final['valid']
            assert ((final['width'],final['height'])==((1500,1) if kind=='CCD_LINE' else (320,240)))
            log[-1].update(width=final['width'],height=final['height'],seq=final['seq'])
            return kind,r
        for n in range(1,times+1):
            kind,r=cycle(n)
            proc=Process(r['pid'],scratch)
            if not hostp:
                hostp=Process(child_of(proc),exe.parent,False,'GateCar.exe')
                assert hostp.file==exe.resolve()
            assert not get_child_windows(proc.pid)
            loc('[data-tab=record]').click()
            info=dict(n=n,kind=kind,player=proc.pid,since_load=r.get('startup'),running_MiB=proc.rss())
            if n in (1,2):fetch(page,loc,'#export-replay',out/(kind+'-cycle.nmr'))
            await_click(page,f,'#release','stop')
            assert proc.exited(4000)
            expect(loc('#engine')).to_have_text('引擎已停止')
            loc('[data-tab=live]').click()
            page.wait_for_timeout(180)
            info.update(standby_MiB=hostp.rss(),exited=True,browser_heap_MiB=round(f.evaluate('()=>performance.memory?.usedJSHeapSize/1048576'),3))
            levels.append(info);proc.close()
            print('stopped',n,info)
        if times>=20:
            report['rss_growth_MiB']=levels[19]['standby_MiB']-levels[4]['standby_MiB']
            assert report['rss_growth_MiB']<=100
        assert not report.get('errors')
        assert len(set(r['player'] for r in levels))>=times-1
        change(f,'ANALOG_VIDEO')
        expect(loc('#go')).to_be_enabled()
        page.screenshot(path=str(out/'selected.png'))
        # A second visit must restore the last camera and per-camera settings.
        page.close()
        page=browser.new_page(viewport={'width':1440,'height':900},locale='zh-CN')
        page.on('pageerror',lambda exc: (report['errors'].append(str(exc)), print('REOPEN ERROR',exc,flush=True)))
        page.on('console',lambda msg:print('REOPEN',msg.type,msg.text[:260],flush=True) if msg.type in ('error','warning') else None)
        page.on('requestfailed',lambda req:print("REOPEN FAILED",req.url,req.failure,flush=True))
        page.on('response',lambda res:print("REOPEN HTTP",res.url,res.status,flush=True) if res.status>=400 else None)
        page.goto(endpoint)
        page.get_by_role('button',name='场地工作室',exact=True).click()
        cfg,r=load_capture(page,lambda:page.get_by_role('button',name='物理试跑',exact=True).click())
        assert cfg['camera']['kind']=='ANALOG_VIDEO' and r['steps']==0
        fr=next(z for z in page.frames if z.url.endswith('studio/index.html'))
        expect(fr.locator('#dot')).to_have_class('ready')
        expect(fr.locator('[data-camera=ANALOG_VIDEO]')).to_have_attribute('aria-pressed','true')
        assert not report['errors'],report['errors']
        report['reopen']=r['config']
        page.screenshot(path=str(out/'restored.png'))
    except Exception:
        print('LAST',page.url)
        page.screenshot(path=str(out/'failed.png'))
        raise
    finally:
        browser.close()
if __name__=='__main__':run_exe(demo,'cycles4' if '--short' in sys.argv else 'cycles')
