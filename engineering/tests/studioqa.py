"""Isolated install on the original upstream application. --fixture only for standalone IPC/UI tests."""
import http.client,json,sys,os,time,threading,tempfile,subprocess,zipfile,hashlib,traceback
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit
work=Path(__file__).resolve().parents[1];source=work/'plugin'
ROOT=Path(os.getenv('GATECAR_SOURCE',work/'deps'/'gatecar-simulator-1.4.5')).resolve()
sys.path.insert(0,str(ROOT))
from gatecar_plugins.assembly import Application
from playwright.sync_api import sync_playwright, expect
sys.path.insert(0,str(source/'tools'))
import package
fixture='--fixture' in sys.argv
def archive(scratch):
    if not fixture:
        if '--zip' in sys.argv:return Path(sys.argv[sys.argv.index('--zip')+1]).resolve()
        return package.assemble()
    file=scratch/'test-only.zip'
    package.sdk()
    with zipfile.ZipFile(file,'w') as z:
        for f in package.distribution():
            name=f.relative_to(source).as_posix()
            data=f.read_bytes()
            if name=='bridge.py':
                data=data.replace(b'p=LocalPlayer(self.root,self.home)',b"p=LocalPlayer(self.root,self.home,binary=self.root/'runtime'/'fixture'/'LocalChannel.exe')")
            package.add(z,name,data)
        folder=work/'tests/bin/LocalChannel/standalone'
        assert (folder/'LocalChannel.exe').is_file(), 'Run build.ps1 LocalChannel first'
        for payload in folder.rglob('*'):
            if payload.is_file() and payload.suffix!='.pdb':
                package.add(z,'runtime/fixture/'+payload.relative_to(folder).as_posix(),payload.read_bytes())
    return file
def isolated(scratch):
    config=json.loads((ROOT/"examples/browser.json").read_text(encoding="utf-8"))
    for service,folder in [("storage.file","documents"),("storage.replays","replays"),("legacy.host","installed"),
                          ("distribution.local","installed"),("updates.github","updates")]:
        config.setdefault("parameters",{}).setdefault(service,{})["root"]=str(scratch/folder)
    return config
def caller(endpoint):
    url=urlsplit(endpoint)
    def request(path,data=None,expect_error=False):
        connection=http.client.HTTPConnection(url.hostname,url.port,timeout=60)
        connection.request("POST" if data is not None else "GET",path,body=None if data is None else json.dumps(data),headers={"Content-Type":"application/json"})
        response=connection.getresponse()
        result=json.loads(response.read());connection.close()
        assert (response.status>=300)==expect_error,(response.status,result)
        return result
    return request
def install(endpoint,path):
    r=caller(endpoint)
    review=r('/api/plugin-assistant/v1/local',{'path':str(path)})
    r('/api/plugin-assistant/v1/confirm',{'confirmation':review['confirmation']})
    r('/api/plugins/host/v1/enable',{'id':'thread-the-needle'})
    return r
def start(runtime,endpoint,out,report,width=1480,height=930,*,fast=False,video=None,observe=None,trial=False):
    flags=['--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']
    if fast:
        browser=runtime.chromium.launch(channel=os.environ.get('NEEDLE_CHANNEL','msedge'),args=flags+['--enable-gpu','--use-angle=d3d11','--disable-background-networking','--no-first-run','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
    else:browser=runtime.chromium.launch(args=flags+['--enable-unsafe-swiftshader'])
    options={'record_video_dir':video,'record_video_size':{'width':width,'height':height}} if video else {}
    page=browser.new_page(accept_downloads=True,viewport={'width':width,'height':height},locale='zh-CN',**options)
    report['browser']=browser.version
    def check(resp):
        if urlsplit(resp.url).hostname not in ('127.0.0.1','localhost',None):report.setdefault('external',[]).append(urlsplit(resp.url).hostname)
        if observe:observe(resp)
    if fast:page.on('response',check)
    errors=report.setdefault('errors',[])
    page.on('pageerror',lambda e:(errors.append(str(e)),print('PAGE ERROR',e,flush=True)))
    page.on('console',lambda m:print('console',m.type,m.text[:360],flush=True) if m.type in ('error','warning') else None)
    page.on('response',lambda r:print('http',r.status,r.url,flush=True) if r.status>=400 else None)
    page.goto(endpoint)
    page.get_by_role('button',name='场地工作室',exact=True).click(timeout=14000)
    if trial:
        editor=page.frame_locator('iframe[title="场地编辑器"]')
        editor.locator('#gate-small').click()
        expect(editor.locator('#apply-map')).to_be_disabled()
        editor.locator('#trial-map').click()
    else:page.get_by_role('button',name='物理试跑',exact=True).click()
    page.locator('iframe[title="物理试跑"]').wait_for(state='visible')
    for _ in range(250):
        f=next((fr for fr in page.frames if fr.url.endswith('studio/index.html')),None)
        if f:break
        page.wait_for_timeout(100)
    assert f,'studio not loaded'
    try:
        if trial:
            expect(f.locator('#course')).to_have_value('editor',timeout=55000)
            expect(f.locator('#race-setup')).to_contain_text('抽签')
            expect(f.locator('#go')).to_be_enabled(timeout=26000)
            report['coldTrial']=True
        expect(f.locator('#dot')).to_have_class('ready',timeout=18000 if fixture else 55000)
    except Exception:
        print(f.locator('body').inner_text()[:900])
        page.screenshot(path=str(out/'failed.png'))
        raise
    engine=f.locator('#engine').inner_text()
    assert engine==('接口测试' if fixture else 'Godot 已连接'),engine
    report['engine']=engine
    return browser,page,f
def verify(page,f,out,report):
    loc=f.locator
    def shot(name):
        page.wait_for_timeout(260)
        page.screenshot(path=str(out/(name+'.png')))
        print('screen',name,loc('#clock').inner_text(),loc('#toast').text_content()[:90],flush=True)
    shot('ready')
    loc('#step').click()
    expect(loc('#clock')).to_have_text('00:00.005')
    loc('#go').click()
    page.wait_for_timeout(1300)
    shot('ccd')
    loc('#go').click()
    expect(loc('#go')).to_contain_text('继续')
    now=loc('#clock').inner_text();page.wait_for_timeout(250);assert loc('#clock').inner_text()==now
    loc('[data-tab=car]').click();shot('garage')
    loc('#steer-scan').fill('32')
    loc('#explosion').fill('15')
    loc('#part-name').select_option('Tie')
    shot('steering')
    loc('#scan-info').click()
    expect(loc('#detailBody')).to_contain_text('129 个位置' if False else '最大瞬时宽度')
    shot('scan');loc('#dismiss').click()
    loc('[data-tab=live]').click()
    loc('[data-camera=ANALOG_VIDEO]').click()
    expect(loc('#eye-name')).to_contain_text('PAL',timeout=12000)
    expect(loc('#go')).to_be_enabled(timeout=12000)
    loc('#go').click();page.wait_for_timeout(1750)
    shot('pal')
    loc('#go').click()
    loc('#eye-zoom').click();shot('pal-wave');loc('#dismiss').click()
    loc('[data-tab=record]').click();shot('record')
    with page.expect_download(timeout=20000) as job:loc('#export-replay').click()
    path=out/'demo.nmr';job.value.save_as(path)
    assert path.read_bytes()[:4]==b'NMR3'
    loc('#import-replay').set_input_files(str(path))
    expect(loc('#seek')).to_be_visible(timeout=12000)
    loc('#timeline').fill(loc('#timeline').get_attribute('max'))
    page.wait_for_timeout(240);shot('replay')
    loc('#exitReplay').click();expect(loc('#seek')).not_to_be_visible()
    loc('[data-tab=tune]').click();shot('tune')
    loc('#ports').click();shot('ports');loc('[data-edit=tof]').click();shot('tof')
    loc('#dismiss').click()
    page.set_viewport_size({'width':1060,'height':745})
    loc('[data-tab=live]').click()
    shot('small')
    page.set_viewport_size({'width':1440,'height':900})
    loc('#course').select_option('editor')
    expect(loc('#manual')).to_be_visible(timeout=5000)
    loc('[data-view=orbit]').click();shot('draft')
    report['fps_renderer']=loc('.stage-view').get_attribute('data-renderer')
    assert not report['errors'],report['errors']
def run(qa=verify):
    out=work/'reports'/('studio-fixture' if fixture else 'studio-godot')
    out.mkdir(exist_ok=True);report={}
    with tempfile.TemporaryDirectory(prefix='session-',dir=work/'testout',ignore_cleanup_errors=True) as name:
        scratch=Path(name);path=archive(scratch)
        with patch("webbrowser.open",return_value=True),Application(isolated(scratch),ROOT/"examples") as app,sync_playwright() as rt:
            endpoint=app.kernel.root.get('application.workbench').endpoint
            print('test plugin',path.name,'in',endpoint,flush=True)
            r=install(endpoint,path)
            browser,page,f=start(rt,app.kernel.root.get('transport.http').endpoint,out,report)
            try:qa(page,f,out,report)
            except Exception:
                print('CURRENT',f.locator('body').inner_text()[:1350])
                page.screenshot(path=str(out/'failed.png'))
                raise
            finally:
                browser.close()
                (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('PASS',report)
if __name__=='__main__':run()
