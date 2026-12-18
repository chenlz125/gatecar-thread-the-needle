"""P5-03. Reversible 2.1.0 -> 3.x -> 2.1.0, original executable, separate profile.
Pass --plugins for a local folder with upstream source snapshots. Never touches that profile.
"""
from exeqa import *
import base64
from urllib.request import urlopen
from integrations.plugin_courses import scene_data
from gatecar_plugins.scenario_plugins import normalize_import
needle='thread-the-needle'
versions={'liumian-vision':'1.1.1','pvc-workshop':'1.0.2',needle:'2.1.0'}
def utf(path):return json.loads(path.read_text('utf-8-sig'))
def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def snapshot(root):
    return {p.relative_to(root).as_posix():sha(p) for ident in versions for p in (root/ident).rglob('*') if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts and p.suffix.lower()!='.pyc'}
def prepare(plugins,scratch):
    folders={'pvc-workshop':['pvc_vendor','ui'],'liumian-vision':['code','vendor'],needle:[]}
    packages={}
    for key,version in versions.items():
        src=plugins/key
        desc=utf(src/'gatecar-plugin.json')
        assert desc['id']==key and desc['version']==version
        path=scratch/(key+'-'+version+'.zip')
        with zipfile.ZipFile(path,'w') as z:
            for p in sorted(src.rglob('*')):
                if not p.is_file() or p.suffix.lower() in ('.pyc','.pdb','.tmp','.bak','.log') or p.is_symlink():continue
                rel=p.relative_to(src)
                if rel.parts[0].startswith('.') or len(rel.parts)>1 and rel.parts[0] not in folders[key]:continue
                if len(rel.parts)==1 and p.name not in ('gatecar-plugin.json','scene.json','LICENSE','README.md','NOTICE.md','CHANGELOG.md','map-editor.html','panel.js','editor.js','entry.py','lighting.py','lm_gatecar.c','lm_lighting.c','lm_lighting.h','lm_settings.h'):continue
                if '__pycache__' in rel.parts:continue
                package.add(z,rel.as_posix(),p.read_bytes())
        packages[key]=path
    return packages
def plugin_command(r,ident,path):
    a=r('/api/plugin-assistant/v1/local',dict(path=str(path)))
    r('/api/plugin-assistant/v1/confirm',dict(confirmation=a['confirmation']))
    r('/api/plugins/host/v1/enable',dict(id=ident))
    print('enabled',path.name)
def test(endpoint,target,plugins,scratch,out,report,new):
    r=caller(target);k=caller(endpoint)
    archives=prepare(plugins,scratch)
    for ident,path in archives.items():plugin_command(r,ident,path)
    print('all active')
    initial=utf(plugins/needle/'scene.json')
    initial['id']='needle-maze-beta'
    initial['name']='自定义布局 · 升级回退验证'
    item=initial['map']
    item['name']='穿针引线 · 保留门序'
    ids={o['id']:'my-'+o['id'] for o in item['objects']}
    for o in item['objects']:o['id']=ids[o['id']]
    item['gate_order']=[ids[x] for x in item['gate_order']]
    previous=out/'legacy-input.json'
    previous.write_text(json.dumps(initial,ensure_ascii=False,indent=2),'utf-8')
    # Only synthetic fixture source, built in Python and restricted to the original simulator API.
    code=b'def step(s, state):\n assert len(s["camera_gray"]) == 4800\n return {"speed_m_s": .31, "enabled": True}\n'
    path=out/'controller.py'
    path.write_bytes(code)
    def program():
        r('/api/import',{'filename':path.name,'base64':base64.b64encode(path.read_bytes()).decode('ascii')})
        active=r('/api/step',{'ticks':20})
        print('code',active['status'],active['config']['mode'],active.get('user_controller',{}).get('sha256'))
        assert active['status']=='running' and active['config']['mode']=='user_code'
        r('/api/stop',{})
        return active['user_controller']['sha256']
    def check_replay(address):
        rec=r(address)
        first=rec['frames'][0]['index']
        with urlopen(target+address+'/frames/'+str(first),timeout=10) as response:
            data=response.read()
        assert len(data)==4800
        return {'content':digest(rec),'samples':rec['sample_count'],'frames':rec['frame_count'],'first_frame':hashlib.sha256(data).hexdigest()}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel=os.environ.get('NEEDLE_CHANNEL','msedge') or None,args=['--enable-gpu','--use-angle=d3d11','--disable-background-networking','--no-first-run','--disable-component-update','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
        page=browser.new_page(viewport={'width':1600,'height':1000},accept_downloads=True,locale='zh-CN')
        def opened(p):
            print('new page seen',p.url.split('?')[0][:80])
        page.context.on('page',opened)
        errors=report['page_errors']=[]
        page.on('pageerror',lambda e:(errors.append(str(e)),print('PAGE ERROR',e,flush=True)))
        def shot(stage):
            page.wait_for_timeout(360)
            page.screenshot(path=str(out/(stage+'.png')))
        def button(name):return page.get_by_role('button',name=name,exact=True)
        def boot():
            page.goto(endpoint)
            page.wait_for_function('()=>window.__gatecarWorkbench?.ready',timeout=30000)
            expect(button('场地工作室')).to_be_visible(timeout=20000)
        def close():
            outer=page.locator('dialog[open]').last
            outer.get_by_role('button',name='关闭',exact=True).click()
            expect(page.locator('dialog[open]')).to_have_count(0,timeout=5000)
        def other(stage):
            button('流眄视觉').click()
            expect(page.get_by_role('heading',name='流眄 · 视觉开发台',exact=True)).to_be_visible()
            shot(stage+'-liumian');close()
            button('PVC 赛道工作室').click()
            frame=page.frame_locator('iframe[title="PVC 元件赛道编辑器"]')
            expect(frame.locator('h1')).to_be_visible(timeout=18000)
            shot(stage+'-pvc');close()
            report[stage]['other_dialogs']=['流眄视觉','PVC 赛道工作室']
        editor=page.frame_locator('iframe[title="场地编辑器"]')
        def edit():
            button('场地工作室').click()
            expect(editor.locator('#apply-map')).to_be_visible(timeout=16000)
        def read(path):
            editor.locator('#file').set_input_files(str(path))
            expect(editor.locator('#plugin-id')).to_have_value(initial['id'])
        def export(stage):
            with page.expect_download(timeout=20000) as ev:editor.locator('#export').click()
            path=out/(stage+'.json')
            ev.value.save_as(path)
            scene=utf(path);normalize_import(scene)
            assert scene['id']==initial['id'] and scene['map']==item
            return scene
        def apply(stage):
            with page.expect_response(lambda r:r.url.endswith('/api/needle/apply'),timeout=22000) as ev:editor.locator('#apply-map').click()
            assert ev.value.ok
            expect(editor.locator('#status')).to_contain_text('场地已应用并复位',timeout=18000)
            track=r('/api/track')
            assert track['title']==initial['name']
            expected=scene_data(initial);actual={f['id']:f for f in track['features']}
            assert all(actual[e['id']]['centre']==e['centre'] and actual[e['id']]['kind']==e['kind'] for e in expected['features'])
            native=page.locator('iframe[data-workbench-page="simulation"]').element_handle().content_frame()
            native.wait_for_function('h=>window.__threewheelTest?.track?.source_map_sha256===h && window.__threewheelTest.get3d().sourceMapSHA256===h',arg=track['source_map_sha256'],timeout=16000)
            n=native.evaluate('()=>window.__threewheelTest.get3d().roadPolygons')
            print(stage,'map',len(actual),'features',n,'road polygons',track['source_map_sha256'])
            print('colors',track.get('road_color'),track.get('background_color'),track.get('environment'))
            assert n==len(track['road']['polygons'])==1
            road=track['road']['polygons'][0]
            assert not road.get('holes') and {tuple(x) for x in road['exterior']}=={tuple(x) for x in expected['room']['vertices']}
            assert expected['road_color']==expected['background_color']=='#132b4a'
            assert track['road_color']==track['background_color']==expected['road_color']
            record=dict(view_hash=track['source_map_sha256'],features=sorted(actual),roads=n,color=track['road_color'],full_floor=True,drive=r('/api/state')['drive_model'])
            shot(stage)
            return record

        try:
            boot()
            report['before']={}
            other('before')
            edit();read(previous)
            baseline=export('2.1.0-export')
            report['before']['view']=apply('old')
            close()
            assert k('/api/needle/scene')==baseline
            r('/api/reset',dict(mode='manual',manual_left_m_s=.45,manual_right_m_s=.45))
            r('/api/step',dict(ticks=125))
            r('/api/stop',{})
            candidates=r('/api/replays')['runs']
            candidates=[item for item in candidates if not item['active']]
            print('runs',len(candidates),[it.get('sample_count') for it in candidates])
            addr='/api/replays/'+max(candidates,key=lambda it:it.get('sample_count',0))['id']
            snap=check_replay(addr)
            assert snap['samples']>4 and snap['frames']>=1
            token=program()
            report['before'].update(program=token,replay=snap,scene=digest(baseline))
            for stage,file in [('upgrade',new),('rollback',archives[needle])]:
                report[stage]=rec={}
                assert r('/api/state')['user_controller']['sha256']==token
                uninstall(r)
                expect(button('场地工作室')).to_have_count(0,timeout=15000)
                plugin_command(r,needle,file)
                boot()
                rec['program']=r('/api/state')['user_controller']['sha256']
                rec['replay']=check_replay(addr)
                rec['scene']=digest(k('/api/needle/scene'))
                assert rec['replay']==snap and rec['program']==token and rec['scene']==digest(baseline)
                other(stage)
                edit()
                expect(editor.locator('#plugin-id')).to_have_value(initial['id'])
                assert export(stage+'-on-open')==baseline
                editor.locator('#new-map').click()
                expect(editor.locator('#plugin-id')).not_to_have_value(initial['id'])
                read(out/'2.1.0-export.json')
                assert export(stage+'-roundtrip')==baseline
                for model in ('differential','front_steer'):
                    r('/api/reset',{'drive_model':model})
                    if stage=='upgrade':edit()
                    rec[model]=apply(stage+'-'+model)
                    assert rec[model]['drive']==model
                if stage=='rollback':close()
                assert program()==token
                assert check_replay(addr)==snap
                print(stage,'PRESERVED',rec['program'],rec['replay'])
            assert sha(path)==hashlib.sha256(code).hexdigest()
            assert not errors,errors
            print('pages',[(urlsplit(p.url).scheme,urlsplit(p.url).hostname,urlsplit(p.url).path[:50]) for p in page.context.pages])
            report['pages']=len(page.context.pages)
            auxiliaries=report['auxiliary_uris']=[p.url for p in page.context.pages if p!=page]
            assert all(url=='edge://downloads-hub/' for url in auxiliaries),auxiliaries
            assert urlsplit(page.url)._replace(query='',fragment='').geturl()==endpoint+'/',page.url
            uninstall(r)
        except Exception:
            shot('failed')
            print('buttons',page.get_by_role('button').all_inner_texts()[:20])
            raise
        finally:browser.close()
if __name__=='__main__':
    plugins=Path(sys.argv[sys.argv.index('--plugins')+1]).resolve()
    out=work/'reports'/'rollback';out.mkdir(exist_ok=True,parents=True)
    saved=snapshot(plugins)
    report={'versions':versions,'fixture_count':len(saved),'original_before':digest(saved)}
    try:
        with tempfile.TemporaryDirectory(prefix='rollback-',dir=work/'testout',ignore_cleanup_errors=True) as temp:
            scratch=Path(temp)
            path=archive(scratch);report['sha256']=sha(path)
            with host(scratch,report) as (endpoint,target):test(endpoint,target,plugins,scratch,out,report,path)
    finally:
        after=snapshot(plugins)
        report['original_after']=digest(after)
        changed=[item for item in set(saved)|set(after) if saved.get(item)!=after.get(item)]
        report['fixture_diff']=changed
        (out/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
        assert saved==after,changed
    print('PASS 2.1.0 -> 3.3.4 -> 2.1.0, profile unchanged')
