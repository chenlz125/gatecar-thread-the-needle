"""Tests UI via the packaged Windows host. Records the number of actual stage renders."""
from exeqa import *
import gzip
def number(key,fallback):return int(sys.argv[sys.argv.index(key)+1]) if key in sys.argv else fallback
minutes=number('--seconds',25)
warmup=number('--warmup',4)
def drive(pw,endpoint,target,scratch,out,report):
    browser,page,f=start(pw,endpoint,out,report,1920,1080,fast=True)
    try:
        loc=f.locator
        report['renderer']=f.evaluate("""()=>{let gl=document.querySelector('.stage-view').getContext('webgl2');if(!gl)return 'plan';let ext=gl.getExtension('WEBGL_debug_renderer_info');return ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):'WebGL'}""")
        print('browser',report['browser'],report['renderer'])
        f.evaluate("""()=>{window.receipts=[];document.querySelector('.stage-view').addEventListener('needle:performance',e=>{window.receipts.push(e.detail)})}""")
        for kind in (['CCD_LINE','ANALOG_VIDEO'] if '--pal' not in sys.argv else ['ANALOG_VIDEO']):
            print('preparing',kind)
            change(f,kind)
            cfg=config(kind)
            cfg['maxSeconds']=3600
            for d in cfg['devices']:
                if d['kind']=='sonar':d['hz']=10
            report[kind+'_profile']=dict(viewport=page.viewport_size,map=cfg['map'],sensors=[[d['id'],d['hz']] for d in cfg['devices']],steer_deg=22,speed_m_s=.32)
            assert page.viewport_size==dict(width=1920,height=1080)
            load_settings(f,cfg)
            loc('#turn').fill('22');loc('#gas').fill('0.32')
            r=await_click(page,f,'#go','run')
            if 'pid' not in r:print('run keys',list(r)[:10])
            proc=Process(r['pid'],scratch)
            print('running',kind,'pid',proc.pid,'rss',proc.rss(),'mode',r.get('runner'),'recording',r['record'])
            assert r['record']
            f.evaluate('()=>window.receipts.splice(0)')
            begin=time.perf_counter()
            readings=[]
            with (out/(kind+'.csv')).open('w',newline='',encoding='utf8') as sink:
                writer=csv.DictWriter(sink,fieldnames='ms frames updates tick active wall lag bytes steps reason rec fps hz rssMB'.split())
                writer.writeheader()
                while True:
                    page.wait_for_timeout(1010)
                    burst=f.evaluate('()=>window.receipts.splice(0)')
                    for entry in burst:
                        if not entry['active']:
                            raise RuntimeError(('Stopped',entry,loc('#toast').text_content()))
                        if readings:
                            prev=readings[-1]
                            dt=(entry['ms']-prev['ms'])/1000
                            entry['fps']=round((entry['frames']-prev['frames'])/dt,3)
                            entry['hz']=round((entry['steps']-prev['steps'])/dt,3)
                        entry['rssMB']=proc.rss()
                        assert entry['steps']==entry['tick']
                        readings.append(entry)
                        writer.writerow(entry);sink.flush()
                        if len(readings)<6 or len(readings)%30==0 or minutes<=40:print(kind,len(readings),entry['steps'],entry.get('fps'),entry.get('hz'),entry['rssMB'],entry['bytes'])
                    if readings and readings[-1]['wall']>warmup+minutes+2:break
                    assert time.perf_counter()-begin<minutes+warmup+24,'slow'
            last=await_click(page,f,'#go','pause')
            page.screenshot(path=str(out/(kind+'.png')))
            assert last['paused'] and last['steps']==last['frame']['tick']
            test=[x for x in readings if x['wall']>=warmup and 'fps' in x]
            base=test[0];tail=test[-1]
            real=(tail['ms']-base['ms'])/1000
            sim=.005*(tail['steps']-base['steps'])
            frames=[x['fps'] for x in test[1:]]
            summary=report[kind]=dict(warmup=warmup,duration=real,sim=sim,ratio=sim/real,recording=last['record'],pid=proc.pid,ticks=last['steps'],seconds=len(frames),draw30=sum(x>=30 for x in frames)/len(frames),minimum=min(frames),avg=sum(frames)/len(frames),max_lag=max(x['lag'] for x in test),rss_peak=max(x['rssMB'] for x in test),size=last['bytes'],final_position={k:last['frame'].get('car',{}).get(k) for k in ('x','y','yaw')})
            print(kind,summary)
            marked=next(scratch.glob('NeedleMini-*/current.txt'))
            folder=marked.parent/marked.read_text('utf-8-sig')
            expected=0
            digest=hashlib.sha256()
            for csvpath in sorted(folder.glob('*.vehicle.gz')):
                with gzip.open(csvpath,'rb') as source_csv:
                    next(source_csv)
                    for row in source_csv:
                        tick=int(row.partition(b',')[0])
                        assert tick==expected,(tick,expected)
                        digest.update(row);expected+=1
            assert expected==last['steps']+1
            summary.update(consecutive_poses=expected,trajectory_hash=digest.hexdigest())
            print('all steps consecutive',expected)
            summary['pass']=summary['draw30']>=.95 and .98<=summary['ratio']<=1.02 and real>=minutes-.1 and last['record']
            proc.close()
        assert not report.get('external')
        assert not report['errors']
    except Exception:
        print(f.locator('body').inner_text()[:680],f.locator('#toast').text_content())
        page.screenshot(path=str(out/'failure.png'))
        raise
    finally:browser.close()
    if minutes>=1800:assert all(v['pass'] for v in (report.get(k) for k in ['CCD_LINE','ANALOG_VIDEO']) if v)
if __name__=='__main__':run_exe(drive,'p5-'+str(minutes)+('-pal' if '--pal' in sys.argv else ''))

