"""P0 and P5. Interactive control and crash recovery on the shipping executable in its private directory."""
from exeqa import *
import gzip
def displayclock(n):
    t=n*5
    return f'{t//60000:02}:{t//1000%60:02}.{t%1000:03}'
def stat(f):
    c=f['car']
    return dict(tick=f['tick'],speed=c['speed'],xyz=[c['x'],c['y'],c['yaw']],contact=c['contact'],move=[p['move'] for p in f['posts']],penalty=f['race']['penalty'],camera=[(z['seq'],z['width'],z['height'],z['valid']) for z in f['sensors'] if z['kind']=='camera'])
def read_first(response):
    return response.json()['frame']
def child_of(p):
    data=(ctypes.c_size_t*6)()
    status=ctypes.WinDLL('ntdll').NtQueryInformationProcess(p.handle,0,ctypes.byref(data),ctypes.sizeof(data),None)
    assert status==0 and data[4]==p.pid
    return data[5]
def get_child_windows(pid):
    windows=[]
    fun=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    user=ctypes.WinDLL('user32')
    @fun
    def collect(win,n):
        p=w.DWORD()
        user.GetWindowThreadProcessId(w.HWND(win),ctypes.byref(p))
        if p.value==pid and user.IsWindowVisible(w.HWND(win)):windows.append(win)
        return 1
    user.EnumWindows(collect,0)
    return windows
def check(pw,endpoint,target,scratch,out,report):
    r=caller(endpoint);logs=report['run']=[]
    def native(mark):
        z=r('/api/state')
        if 'tick' not in z:print('STATE',list(z)[:20])
        row={'label':mark,**{k:z[k] for k in ('tick','time_s','state')}}
        report.setdefault('native',[]).append(row)
        return row['tick']
    with_video='--fast' not in sys.argv
    browser,page,f=start(pw,endpoint,out,report,1440,900,fast=True,video=scratch/'film' if with_video else None)
    def shot(name):
        page.screenshot(path=str(out/(name+'.png')))
    loc=f.locator
    def button(sel,op):return await_click(page,f,sel,op)
    def download(sel,name):
        with page.expect_download(timeout=30000) as event:loc(sel).click()
        event.value.save_as(out/name)
        return out/name
    def observe(op='frame'):
        with page.expect_response(lambda z:playerop(z)==op,timeout=6000) as event:page.wait_for_timeout(70)
        return event.value.json()['frame']
    def pushcheck(kind,long):
        change(f,kind)
        if loc('#course').input_value()=='push':
            with page.expect_response(lambda z:playerop(z)=='load') as lane:loc('#course').select_option('lane')
            assert len(lane.value.json()['frame']['posts'])==2
            expect(loc('#manual')).not_to_be_visible();expect(loc('#go')).to_be_enabled()
        with page.expect_response(lambda z:playerop(z)=='load') as event:loc('#course').select_option('push')
        ready=event.value.json()
        assert ready['ok'] and ready['runner'].startswith('Unity') and ready['config']==kind
        expect(loc('#manual')).to_be_visible()
        expect(loc('#go')).to_be_enabled()
        proc=Process(ready['pid'],scratch,True)
        log=dict(kind=kind,pid=proc.pid,runner=ready['runner'],startup=ready['startup'],windows=get_child_windows(proc.pid),before=stat(ready['frame']))
        logs.append(log)
        assert not log['windows']
        print('driving',kind,log['pid'])
        loc('#gas').fill('0.45')
        nt=native('before '+kind)
        run=button('#go','run')
        assert run['ok'] and not run['paused']
        blocked=r('/api/commands/step',{},True)
        log['concurrent_block']=blocked.get('error','')
        assert 'driver' in json.dumps(blocked),blocked
        page.wait_for_timeout(455)
        early=observe()
        log['early']=stat(early)
        assert nt==native('moving '+kind)
        limit=time.monotonic()+6
        while float(loc('#push').text_content())<160 and time.monotonic()<limit:page.wait_for_timeout(80)
        middle=observe()
        log['middle']=stat(middle)
        assert middle['posts'][0]['move']>.1
        assert middle['car']['contact']&2
        eyes=lambda f:next(z for z in f['sensors'] if z['kind']=='camera')
        a,b=eyes(early),eyes(middle)
        assert a['seq']<b['seq'] and a['valid'] and b['valid']
        assert a['height']==(1 if kind=='CCD_LINE' else 240)
        log['image_changed']=a['image']!=b['image']
        shot(kind+'-push')
        assert native('contact '+kind)==nt
        apex=observe();log['apex']=stat(apex)
        loc('#gas').fill('-0.36')
        page.wait_for_timeout(1330)
        paused=button('#go','pause')['frame']
        log['after']=stat(paused)
        assert paused['car']['speed']<-.1 and paused['car']['x']<apex['car']['x']-.09
        assert paused['race']['penalty']==0 and not paused['race']['ended']
        expect(loc('#clock')).to_have_text(displayclock(paused['tick']))
        after=paused['posts'][0]['move']*1000
        assert after>100 and abs(float(loc('#push').inner_text())-after)<=.1
        shot(kind+'-reverse')
        print('pause',kind,log['after'])
        assert nt==native('paused '+kind)
        begin=time.perf_counter();p0=(loc('#clock').inner_text(),loc('#push').inner_text())
        page.wait_for_timeout(10030 if long else 460)
        assert p0==(loc('#clock').inner_text(),loc('#push').inner_text())
        assert nt==native('held '+kind)
        log['paused_for']=time.perf_counter()-begin
        step=button('#step','step')['frame']
        assert step['tick']==paused['tick']+1
        log['step']=stat(step)
        expect(loc('#clock')).to_have_text(displayclock(step['tick']))
        loc('[data-tab=record]').click()
        file=download('#export-replay',kind+'.nmr')
        assert file.read_bytes()[:4]==b'NMR3'
        log['replay_sha']=sha(file)
        shot(kind+'-log')
        loc('#import-replay').set_input_files(str(file))
        expect(loc('#seek')).to_be_visible(timeout=16000)
        assert int(loc('#timeline').get_attribute('max'))==step['tick']
        for target_tick in [middle['tick'],0,paused['tick'],step['tick']]:
            loc('#timeline').fill(str(target_tick))
            expect(loc('#clock')).to_have_text(displayclock(target_tick))
            ref={middle['tick']:middle,0:ready['frame'],paused['tick']:paused,step['tick']:step}[target_tick]
            mm=ref['posts'][0]['move']*1000
            val=float(loc('#push').inner_text())
            log.setdefault('scrub',[]).append([target_tick,round(mm,6),val])
            assert abs(val-mm)<1
        shot(kind+'-review')
        loc('#exitReplay').click()
        expect(loc('#seek')).not_to_be_visible()
        expect(loc('#clock')).to_have_text(displayclock(step['tick']))
        reset=button('#reset','load')['frame']
        assert stat(reset)==stat(ready['frame']),(stat(reset),stat(ready['frame']))
        assert nt==native('reset '+kind)
        loc('[data-tab=live]').click()
        log['reset']=stat(reset)
        nt2=r('/api/commands/step',{})
        assert native('resumed '+kind)==nt+1
        return proc


    try:
        proc=pushcheck('CCD_LINE','--quick' not in sys.argv);proc.close()
        proc=pushcheck('ANALOG_VIDEO',False)
        if '--crash' in sys.argv:
            loc('#gas').fill('0.32');button('#go','run');page.wait_for_timeout(550)
            assert not proc.exited()
            startkill=time.monotonic()
            proc.kill()
            expect(loc('#dot')).to_have_class('failed',timeout=3000)
            dt=time.monotonic()-startkill
            assert dt<3,dt
            timeAt=loc('#clock').inner_text()
            shot('failure-indicated')
            page.wait_for_timeout(1100)
            assert timeAt==loc('#clock').inner_text()
            assert proc.exited()
            restarted=button('#connect','load')
            proc2=Process(restarted['pid'],scratch)
            expect(loc('#dot')).to_have_class('ready')
            assert proc2.pid!=proc.pid and restarted['steps']==0
            loc('#course').select_option('editor')
            expect(loc('#toast')).to_contain_text('编辑区布局')
            shot('recovered')
            log=report['failure']=dict(latency_s=dt,crashed=proc.pid,restarted=proc2.pid,clock=timeAt)
            print('crash',log)
            button('#go','run');page.wait_for_timeout(410)
            parent=child_of(proc2)
            hostproc=Process(parent,exe.parent,True,'GateCar.exe')
            assert hostproc.file==exe.resolve()
            ancestor=child_of(hostproc)
            assert parent==report['host']['pid'] or ancestor==report['host']['pid']
            report['exit_while_running']=True
            log.update(parent=parent,owner=report['host']['pid'])
            dead=time.monotonic()
            assert k32.TerminateProcess(hostproc.handle,5)
            assert proc2.exited(9900)
            log['close_s']=time.monotonic()-dead
            print('host close',log)
            proc.close();proc2.close();hostproc.close()
        else:
            loc('[data-tab=record]').click()
            button('#release','stop')
            assert proc.exited(4000)
            assert not report.get('external'),report.get('external')
        assert not report.get('errors')
    except Exception:
        print('CURRENT',loc('#toast').text_content(),loc('#engine').text_content())
        try:shot('failed')
        except Exception:pass
        raise
    finally:
        if with_video:
            page.close()
            page.video.save_as(out/'test.webm')
        browser.close()
if __name__=='__main__':run_exe(check,'action-crash' if '--crash' in sys.argv else 'action')

