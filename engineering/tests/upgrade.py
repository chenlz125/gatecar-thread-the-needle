"""Upgrade 2.2.0, 3.2.0, 3.3.0, 3.3.1, 3.3.2, 3.3.3 or 3.3.4 to 3.3.5, then roll back in a disposable GateCar profile."""
import argparse
import json
from pathlib import Path
import tempfile
import zipfile

from exeqa import caller, host, install, sha, sync_playwright, expect, uninstall, work


def verify(old, new):
    out=work/'reports'/'upgrade'
    out.mkdir(exist_ok=True,parents=True)
    result={'previous':sha(old),'candidate':sha(new),'stages':[]}
    expected=None
    with zipfile.ZipFile(old) as prev:
        previous=json.loads(prev.read('gatecar-plugin.json').decode('utf-8-sig'))['version']
    assert previous in ('2.2.0','3.2.0','3.3.0','3.3.1','3.3.2','3.3.3','3.3.4')
    with tempfile.TemporaryDirectory(prefix='upgrade-',dir=work/'testout',ignore_cleanup_errors=True) as scratch:
        with host(Path(scratch),result) as (endpoint,target),sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',args=['--disable-background-networking',
                '--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
            try:
                for stage,path in [('previous',old),('godot',new),('rollback',old)]:
                    with zipfile.ZipFile(path) as package:
                        manifest=json.loads(package.read('gatecar-plugin.json').decode('utf-8-sig'))
                    godot=stage=='godot' or previous in ('3.2.0','3.3.0','3.3.1','3.3.2','3.3.3','3.3.4')
                    assert manifest['version']==('3.3.5' if stage=='godot' else previous)
                    assert manifest['id']=='thread-the-needle'
                    print(stage,manifest['version'],flush=True)
                    api=install(target,path)
                    page=browser.new_page(viewport={'width':1600,'height':1000},accept_downloads=True,locale='zh-CN')
                    errors=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    try:
                        page.goto(endpoint)
                        page.get_by_role('button',name='场地工作室',exact=True).click()
                        editor=page.frame_locator('iframe[title="场地编辑器"]')
                        expect(editor.locator('#apply-map')).to_be_visible(timeout=20000)
                        name='三门 · 升级与回退'
                        if expected is None:
                            editor.locator('#new-map').click()
                            if previous in ('3.3.0','3.3.1','3.3.2','3.3.3','3.3.4'):
                                # Native GateCar rejects small gates. Use a host-compatible scene across all three installs.
                                editor.locator('#gate-medium').click()
                            editor.locator('#plugin-name').fill(name)
                            editor.locator('#plugin-name').press('Tab')
                            editor.locator('#apply-map').click()
                            expect(editor.locator('#status')).to_contain_text('场地已应用并复位',timeout=20000)
                            expected=caller(endpoint)('/api/needle/scene')
                        if not editor.locator('#export').is_visible():
                            page.get_by_role('button',name='场地工作室',exact=True).click()
                        assert expected['name']==name
                        assert caller(endpoint)('/api/needle/scene')==expected
                        expect(editor.locator('#plugin-name')).to_have_value(name,timeout=15000)
                        with page.expect_download() as export:editor.locator('#export').click()
                        assert json.loads(Path(export.value.path()).read_bytes())==expected
                        title='物理试跑' if godot else '车模与回放'
                        page.get_by_role('button',name=title,exact=True).click()
                        f=page.frame_locator(f'iframe[title="{title}"]')
                        expect(f.locator('#engine')).to_have_text('Godot 已连接' if godot else '预览版',timeout=50000)
                        analog=f.locator('[data-camera=ANALOG_VIDEO]')
                        if stage=='previous':analog.click()
                        expect(analog).to_have_attribute('aria-pressed','true',timeout=18000)
                        expect(f.locator('#go')).to_be_enabled(timeout=15000)
                        if godot:
                            f.locator('#step').click()
                            expect(f.locator('#clock')).to_have_text('00:00.005')
                        page.screenshot(path=str(out/(stage+'.png')))
                        assert not errors,errors
                        result['stages'].append(dict(name=stage,version=manifest['version'],
                            scene_equal=True,camera='ANALOG_VIDEO',engine=f.locator('#engine').inner_text()))
                        print('OK',result['stages'][-1],flush=True)
                    except Exception:
                        page.screenshot(path=str(out/'failed.png'))
                        raise
                    finally:page.close()
                    uninstall(api)
            finally:browser.close()
    assert not result['host']['file_diff']
    (out/'summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('PASS',previous,'-> 3.3.5 ->',previous)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--previous',type=Path,required=True)
    cli.add_argument('--zip',type=Path,required=True)
    args=cli.parse_args()
    verify(args.previous.resolve(strict=True),args.zip.resolve(strict=True))
