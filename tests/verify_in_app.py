import http.client
import json
from pathlib import Path
import sys
import tempfile
import subprocess
import threading
import time
import math
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.parse import urlsplit

import os
ROOT=Path(os.environ['GATECAR_SOURCE']).resolve()
sys.path.insert(0,str(ROOT))
from gatecar_plugins.assembly import Application
from gatecar_plugins.scenario_plugins import normalize_import
from integrations.plugin_courses import scene_data
from playwright.sync_api import sync_playwright, expect

source=Path(__file__).resolve().parents[1]
scratch=Path(tempfile.mkdtemp(prefix="needle-studio-"))
config=json.loads((ROOT/"examples/browser.json").read_text(encoding="utf-8"))
for service,folder in [("storage.file","documents"),("storage.replays","replays"),("legacy.host","installed"),
                       ("distribution.local","installed"),("updates.github","updates")]:
    config.setdefault("parameters",{}).setdefault(service,{})["root"]=str(scratch/folder)
report={}
opened=[]
with patch("webbrowser.open",side_effect=lambda url: opened.append(url) or True), Application(config,ROOT/"examples") as app, sync_playwright() as runtime:
    workbench=app.kernel.root.get("application.workbench")
    endpoint=workbench.endpoint
    url=urlsplit(endpoint)
    def request(path,data=None):
        connection=http.client.HTTPConnection(url.hostname,url.port,timeout=15)
        connection.request("POST" if data is not None else "GET",path,
            body=None if data is None else json.dumps(data),headers={"Content-Type":"application/json"})
        response=connection.getresponse()
        result=json.loads(response.read())
        connection.close()
        assert response.status<300,result
        return result
    if '--editor-only' in sys.argv:
        # CI only checks the original editor. Keep this fixture out of release output.
        import zipfile
        sys.path.insert(0,str(source/'tools'))
        import package
        archive=scratch/'editor-only.zip'
        with zipfile.ZipFile(archive,'w') as z:
            for path in package.distribution():
                if 'runtime' not in path.relative_to(source).parts:
                    package.add(z,path.relative_to(source).as_posix(),path.read_bytes())
    else:
        subprocess.run([sys.executable,str(source/'tools/package.py')],check=True)
        archive=source/'thread-the-needle.zip'
    review=request('/api/plugin-assistant/v1/local',{'path':str(archive)})
    request('/api/plugin-assistant/v1/confirm',{'confirmation':review['confirmation']})
    request('/api/plugins/host/v1/enable',{'id':'thread-the-needle'})
    browser=runtime.chromium.launch()
    page=browser.new_page(accept_downloads=True,viewport={'width':1600,'height':1000})
    errors=[]
    browser_resets=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:browser_resets.append(r.url) if r.method=='POST' and r.url.endswith('/api/reset') else None)
    page.route('**/api/needle/scene',lambda route:route.fulfill(status=409,content_type='application/json',body=json.dumps({'error':'temporary failure'})),times=1)
    page.goto(app.kernel.root.get('transport.http').endpoint)
    page.wait_for_function('()=>window.__gatecarWorkbench?.ready',timeout=30000)
    native=page.frame_locator('iframe[data-workbench-page="simulation"]')
    native_frame=page.locator('iframe[data-workbench-page="simulation"]').element_handle().content_frame()
    def visible_geometry(track):
        expect(native.locator('#mapTitle')).to_contain_text(track['title'],timeout=10000)
        # A repeated sample has the same title across model switches. Wait for
        # its exact geometry, not merely the unchanged title text.
        native_frame.wait_for_function('sha=>window.__threewheelTest?.track?.source_map_sha256===sha && window.__threewheelTest.get3d().sourceMapSHA256===sha',
                                       arg=track['source_map_sha256'],timeout=10000)
        shown=native.locator('body').evaluate('()=>({track:window.__threewheelTest.track,view:window.__threewheelTest.get3d()})')
        assert shown['track']['source_map_sha256']==track['source_map_sha256']
        assert shown['view']['sourceMapSHA256']==track['source_map_sha256']
        assert shown['view']['roadPolygons']==len(track['road']['polygons'])
        assert not browser_resets,'Scene refresh must not recompile/reset the controller a second time'
    page.get_by_role('button',name='场地工作室',exact=True).click()
    editor=page.frame_locator('iframe[title="场地编辑器"]')
    expect(editor.locator('#status')).to_contain_text('temporary failure')
    assert editor.locator('header').evaluate('(node)=>node.inert')
    page.get_by_role('dialog',name='穿针引线场地工作室').get_by_role('button',name='关闭',exact=True).click()
    page.get_by_role('button',name='场地工作室',exact=True).click()
    expect(editor.locator('#apply-map')).to_be_visible()
    editor.locator('#apply-map').click()
    expect(editor.locator('#status')).to_contain_text('场地已应用并复位',timeout=20000)
    assert request('/api/track')['title']=='穿针引线 · 开放场地'
    visible_geometry(request('/api/track'))
    def geometry(track,scene):
        expected=scene_data(scene)
        actual={feature['id']:feature for feature in track['features']}
        for feature in expected['features']:
            assert actual[feature['id']]['kind']==feature['kind']
            assert actual[feature['id']]['centre']==feature['centre']
        length=sum(math.dist(a,b) for a,b in zip(expected['route']['points'],expected['route']['points'][1:]))
        assert abs(track['length_m']-length)<.01,(track['length_m'],length)
        visible_geometry(track)
    sample=json.loads((source/'scene.json').read_text(encoding='utf-8'))
    geometry(request('/api/track'),sample)
    for model in ('differential','front_steer'):
        request('/api/reset',{'drive_model':model})
        editor.locator('#sample-map').click()
        editor.locator('#apply-map').click()
        expect(editor.locator('#status')).to_contain_text('场地已应用并复位')
        geometry(request('/api/track'),sample)
        editor.locator('#new-map').click()
        editor.locator('#plugin-name').fill('自定义训练插件')
        editor.locator('#plugin-name').press('Tab')
        request('/api/run',{})
        editor.locator('#apply-map').click()
        expect(editor.locator('#status')).to_contain_text('场地已应用并复位',timeout=20000)
        assert request('/api/state')['drive_model']==model
        assert request('/api/track')['title']=='自定义训练插件'
        assert request('/api/step',{'ticks':4})['state']['time_s']==.02
        request('/api/reset',{})
        assert request('/api/track')['title']=='自定义训练插件'
        with page.expect_download() as download:editor.locator('#export').click()
        last_manifest=json.loads(Path(download.value.path()).read_text(encoding='utf-8'))
        normalize_import(last_manifest)
        geometry(request('/api/track'),last_manifest)
        report[model]={'apply':True,'reset':True,'export':True}
    assert not opened and len(browser.contexts[0].pages)==1
    box=page.locator('iframe[title="场地编辑器"]').bounding_box()
    assert box['width']>1200 and box['height']>800,box
    expect(page.get_by_role('dialog',name='穿针引线场地工作室').get_by_role('button',name='关闭',exact=True)).to_be_in_viewport()
    evidence=Path(os.environ.get('GATECAR_EVIDENCE_DIR',str(scratch)))
    evidence.mkdir(parents=True,exist_ok=True)
    page.screenshot(path=str(evidence/'needle-merged-in-app.png'))
    print('Screenshot:',evidence/'needle-merged-in-app.png')
    request('/api/plugins/host/v1/disable',{'id':'thread-the-needle'})
    expect(page.get_by_role('button',name='场地工作室',exact=True)).to_have_count(0,timeout=15000)
    assert not page.locator('dialog[aria-label="穿针引线场地工作室"]').count()
    from urllib.request import urlopen
    from urllib.error import HTTPError
    try:urlopen(app.kernel.root.get('transport.http').endpoint+'/api/needle/scene');raise AssertionError('route survived')
    except HTTPError as error:assert error.code==404
    request('/api/plugins/host/v1/enable',{'id':'thread-the-needle'})
    page.get_by_role('button',name='场地工作室',exact=True).click()
    expect(page.frame_locator('iframe[title="场地编辑器"]').locator('#apply-map')).to_be_visible()
    with page.expect_download() as restored:page.frame_locator('iframe[title="场地编辑器"]').locator('#export').click()
    assert json.loads(Path(restored.value.path()).read_text(encoding='utf-8'))==last_manifest
    page.get_by_role('dialog',name='穿针引线场地工作室').get_by_role('button',name='关闭',exact=True).click()
    assert not errors,errors
    report['embedded_only']=True
    report['unload_cleanup']=True
    browser.close()
    entered,release=threading.Event(),threading.Event()
    session=app.kernel.root.get('simulation.session')
    original=session.reconfigure
    def blocked(**kwargs):
        entered.set()
        assert release.wait(10)
        return original(**kwargs)
    address=urlsplit(app.kernel.root.get('transport.http').endpoint)
    def apply_pending():
        connection=http.client.HTTPConnection(address.hostname,address.port,timeout=15)
        connection.request('POST','/api/needle/apply',body=(source/'scene.json').read_bytes(),headers={'Content-Type':'application/json'})
        response=connection.getresponse()
        result=response.read()
        connection.close()
        return response.status,result
    prepared,allow_start=threading.Event(),threading.Event()
    prepare=session.prepare_run
    def delayed_start(*args,**kwargs):
        prepared.set()
        assert allow_start.wait(5)
        return prepare(*args,**kwargs)
    with ThreadPoolExecutor(max_workers=1) as pool,patch.object(session,'prepare_run',side_effect=delayed_start):
        request('/api/run',{})
        assert prepared.wait(3)
        applying=pool.submit(apply_pending)
        time.sleep(.1)
        allow_start.set()
        assert applying.result(timeout=10)[0]==200
        assert request('/api/state')['workbench_running'] is False
    report['apply_while_driver_starting']=True
    with ThreadPoolExecutor(max_workers=2) as pool,patch.object(session,'reconfigure',side_effect=blocked):
        applying=pool.submit(apply_pending)
        assert entered.wait(5)
        try:
            disabling=pool.submit(request,'/api/plugins/host/v1/disable',{'id':'thread-the-needle'})
            disabling.result(timeout=3)
        finally:release.set()
        assert applying.result(timeout=10)[0]==200
    report['disable_during_accepted_apply']=True
    # An unchanged old layout with a user-assigned identity is still a custom
    # project. Upgrading the default must not discard its ID or name.
    from copy import deepcopy
    legacy=deepcopy(sample)
    legacy.update(id='thread-the-needle-map',name='穿针引线仿真插件')
    legacy['map'].pop('environment',None);legacy['map']['name']='穿针引线 · 三门训练场'
    for obj in legacy['map']['objects']:
        if obj['id']=='cylinder-1':obj.update(x=2.28,y=1.22)
        if obj['id']=='cylinder-2':obj.update(x=2.03,y=2.4)
    store=app.kernel.root.get('storage.documents')
    def read_scene():
        from urllib.request import urlopen
        return json.load(urlopen(app.kernel.root.get('transport.http').endpoint+'/api/needle/scene'))
    custom=deepcopy(legacy);custom.update(id='my-renamed-field',name='我命名的训练场')
    store.put('thread-the-needle-applied-scene',custom)
    request('/api/plugins/host/v1/enable',{'id':'thread-the-needle'})
    migrated=read_scene()
    assert migrated['id']==custom['id'] and migrated['name']==custom['name']
    assert migrated['map']['objects']==custom['map']['objects']
    assert migrated['map']['environment']=='open_field'
    request('/api/plugins/host/v1/disable',{'id':'thread-the-needle'})
    store.put('thread-the-needle-applied-scene',legacy)
    request('/api/plugins/host/v1/enable',{'id':'thread-the-needle'})
    assert read_scene()==sample
    report['legacy_default_upgrade_preserves_custom_identity']=True
print(json.dumps(report,ensure_ascii=False))
