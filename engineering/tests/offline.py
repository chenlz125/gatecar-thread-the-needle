"""Real local ZIP through the packaged host's UI. Process PATH and proxy controls, no machine-wide changes."""
from garageqa import *
def test(scratch,path,endpoint,out,report,pw):
    flags=['--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows',
           '--enable-gpu','--use-angle=d3d11','--disable-background-networking','--no-first-run','--disable-component-update',
           '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
    browser=pw.chromium.launch(channel='msedge',args=flags)
    w,h=1480,990
    p=browser.new_page(accept_downloads=True,viewport={'width':w,'height':h},locale='zh-CN',
                       record_video_dir=scratch/'film',record_video_size={'width':w,'height':h})
    report.update(browser=browser.version,errors=[],blocked=[],hosts={},market_log=[])
    def allow(route):
        u=urlsplit(route.request.url)
        if u.scheme in ('http','https'):
            if u.hostname not in ('127.0.0.1','localhost'):
                report['blocked'].append(u.hostname);route.abort();return
            report['hosts'][u.hostname]=report['hosts'].get(u.hostname,0)+1
        route.continue_()
    p.route('**/*',allow)
    p.on('pageerror',lambda e:report['errors'].append(str(e)))
    def inspect(r):
        if r.request.method=='POST' and any(part in r.url for part in ('plugin-assistant','/plugins/host/','/plugins/v1/')):
            report['market_log'].append([urlsplit(r.url).path,r.status,r.request.headers.get('content-length')])
    p.on('response',inspect)
    def shot(name):
        p.wait_for_timeout(260);p.screenshot(path=str(out/(name+'.png')))
        print('screen',name,flush=True)
    try:
        p.goto(endpoint)
        p.locator('button[data-route="market"]').click()
        market=p.frame_locator('iframe[title="插件市场"]')
        p.get_by_role('button',name='安装插件',exact=True).click(timeout=12000)
        market.locator('#localPackage').set_input_files(str(path))
        shot('01-local-zip')
        t=time.monotonic()
        market.locator('#localForm button').click()
        expect(market.locator('#installDialog')).to_be_visible(timeout=65000)
        report['inspect_s']=round(time.monotonic()-t,3)
        expect(market.locator('#installDetails')).to_contain_text('穿针引线插件')
        with zipfile.ZipFile(path) as z:assert json.loads(z.read('gatecar-plugin.json').decode('utf-8-sig'))['version']=='3.0.0'
        shot('02-confirm')
        market.locator('#installDialog button[value=install]').click()
        m=p.frame_locator('iframe[title="插件管理"]')
        row=m.locator('#installedRows > *').filter(has_text='穿针引线')
        expect(row).to_have_count(1,timeout=40000)
        expect(row.get_by_role('button',name='启用',exact=True)).to_be_visible()
        report['confirm_s']=round(time.monotonic()-t-report['inspect_s'],3)
        row.get_by_role('button',name='启用',exact=True).click()
        expect(row.get_by_role('button',name='停用',exact=True)).to_be_visible(timeout=26000)
        shot('03-enabled')
        p.get_by_role('button',name='场地工作室',exact=True).click(timeout=15000)
        p.get_by_role('button',name='物理试跑',exact=True).click()
        p.locator('iframe[title="物理试跑"]').wait_for(state='visible')
        f=p.frame_locator('iframe[title="物理试跑"]')
        loc=f.locator
        expect(loc('#engine')).to_have_text('Unity 已连接',timeout=36000)
        def run(kind,key,ms=950):
            loc('[data-tab=live]').click()
            expect(loc('#go')).to_be_enabled(timeout=12000)
            await_click(p,f,'#go','run')
            p.wait_for_timeout(ms);shot(key)
            r=await_click(p,f,'#go','pause')
            z={v['id']:v for v in r['frame']['sensors']}
            assert len(z)==16 and all(v['seq']>0 for v in z.values()),[(k,v['seq']) for k,v in z.items()]
            assert z['eye']['width']==(1500 if kind=='CCD_LINE' else 320)
            report[key]=dict(seqs={k:v['seq'] for k,v in z.items()},engine=r['frame']['engine'],step=r['steps'])
        run('CCD_LINE','04-ccd')
        loc('[data-tab=car]').click();shot('05-cad')
        sw=fetch(p,loc,'#download-sw',scratch/'sw.zip')
        assert sha(sw)==sha(source/'models'/'NeedleMini_SW.zip')
        report['sw']=sha(sw)
        loc('[data-tab=live]').click()
        change(f,'ANALOG_VIDEO')
        run('ANALOG_VIDEO','06-pal')
        loc('[data-tab=record]').click()
        replay=fetch(p,loc,'#export-replay',out/'offline.nmr')
        assert replay.read_bytes()[:4]==b'NMR3'
        loc('#import-replay').set_input_files(str(replay))
        expect(loc('#seek')).to_be_visible(timeout=16000)
        loc('#timeline').fill(loc('#timeline').get_attribute('max'))
        shot('07-replay')
        loc('#exitReplay').click()
        expect(loc('#seek')).not_to_be_visible(timeout=12000)
        loc('[data-tab=car]').click()
        nmc=fetch(p,loc,'#download-nmc',scratch/'offline.nmc')
        meta,_=parse_nmc(nmc)
        report['nmc']=dict(sha256=sha(nmc),model=meta['cfg']['camera']['kind'])
        if loc('#toast').is_visible():loc('#toast').click()
        loc('#import-car').set_input_files(str(nmc))
        expect(loc('#toast')).to_contain_text('便携车模',timeout=24000)
        shot('08-portable')
        run('ANALOG_VIDEO','09-portable-drive')
        p.locator('.needle-standalone [data-close]').click()
        p.locator('button[data-route="plugins"]').click()
        row.get_by_role('button',name='停用',exact=True).click(timeout=10000)
        expect(row.get_by_role('button',name='启用',exact=True)).to_be_visible(timeout=15000)
        p.once('dialog',lambda dlg:dlg.accept() if '穿针引线' in dlg.message and '卸载' in dlg.message else dlg.dismiss())
        row.get_by_role('button',name='卸载',exact=True).click()
        expect(row).to_have_count(0,timeout=16000)
        shot('10-removed')
        assert not report['blocked'] and not report['errors']
        assert any('/upload' in r[0] and r[1]==200 for r in report['market_log'])
        report['passed']=True
    except Exception:
        print('frames',[(k.url.split('/')[-1],k.locator('#marketStatus').all_text_contents()) for k in p.frames if not k.is_detached()])
        print('market',report['market_log'])
        shot('failed')
        raise
    finally:
        p.close();p.video.save_as(out/'install.webm');browser.close()
def offline():
    out=work/'reports'/'offline';out.mkdir(exist_ok=True)
    os.environ.update(HTTPS_PROXY='http://127.0.0.1:1',HTTP_PROXY='http://127.0.0.1:1',ALL_PROXY='http://127.0.0.1:1',NO_PROXY='localhost,127.0.0.1')
    report=dict(method='Fresh GateCar user directory, isolated launch PATH, session HTTP proxies restricted to loopback; Edge has external DNS and non-loopback requests blocked. No VM or OS disconnect.')
    with tempfile.TemporaryDirectory(dir=work/'testout',prefix='offline-',ignore_cleanup_errors=True) as temp:
        scratch=Path(temp)
        path=archive(scratch)
        report.update(sha256=sha(path),bytes=path.stat().st_size)
        try:
            with host(scratch,report) as (endpoint,target),sync_playwright() as pw:test(scratch,path,endpoint,out,report,pw)
        finally:(out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('PASS market local ZIP, SW, two presets, replay, portable package, uninstall')
if __name__=='__main__':offline()
