"""Observe a staged GitHub transfer in the disposable GateCar instance."""
from exeqa import *
import re
def check(pw,endpoint,target,scratch,out,report):
    browser=pw.chromium.launch(channel='msedge',args=['--disable-background-networking','--no-first-run'])
    page=browser.new_page(viewport={'width':1600,'height':1000})
    errors=report['errors']=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('console',lambda m:errors.append(m.text) if m.type=='error' else None)
    def click(label):page.get_by_role('button',name=label,exact=True).click(timeout=10000)
    def shot(name):page.screenshot(path=str(out/(name+'.png')))
    try:
        page.goto(endpoint)
        page.wait_for_function('()=>window.__gatecarWorkbench?.ready')
        click('插件管理')
        bar=page.get_by_role('progressbar',name='插件包下载进度')
        expect(bar).to_be_hidden()
        with tempfile.TemporaryDirectory(prefix='gatecar-download-',dir=scratch) as transfer:
            with (Path(transfer)/'plugin.zip').open('wb') as file:
                file.write(b'PK\x03\x04'+bytes(26)+b'gatecar-thread-the-needle-')
                for size in (2,4):
                    file.truncate(size*1024*1024)
                    file.flush()
                    expect(bar).to_be_visible(timeout=4500)
                    expect(page.get_by_text(str(size)+'.0 MiB',exact=False)).to_be_visible()
                shot('download')
                click('仿真')
                expect(bar).to_be_hidden()
                click('插件管理')
                expect(bar).to_be_visible()
        expect(bar).to_be_hidden(timeout=4800)
        click('场地工作室')
        editor=page.frame_locator('iframe[title="场地编辑器"]')
        expect(editor.locator('#apply-map')).to_be_visible()
        editor.locator('#plugin-name').fill('保留我的草稿')
        editor.locator('#plugin-name').press('Tab')
        for width,height in ((1600,1000),(1280,800),(900,780),(540,850),(390,844)):
            page.set_viewport_size(dict(width=width,height=height))
            box=page.locator('iframe[title="场地编辑器"]').bounding_box()
            assert box['x']==0 and abs(box['width']-width)<1 and abs(box['y']+box['height']-height)<1,box
            assert abs(box['y']-page.locator('.navigation').evaluate('e=>e.getBoundingClientRect().bottom'))<1
            assert not page.locator('dialog[open]').count()
            shot('inline-'+str(width))
        page.set_viewport_size(dict(width=1600,height=1000))
        click('设置')
        expect(page.locator('iframe[title="场地编辑器"]')).to_be_hidden()
        click('场地工作室')
        expect(editor.locator('#plugin-name')).to_have_value('保留我的草稿')
        click('物理试跑')
        f=page.frame_locator('iframe[title="物理试跑"]')
        expect(f.locator('#engine')).to_have_text('Godot 已连接',timeout=45000)
        expect(f.locator('#go')).to_be_enabled()
        shot('physics')
        await_click(page,f,'#go','run')
        with page.expect_response(lambda r:playerop(r)=='pause',timeout=10000):click('仿真')
        expect(page.locator('[data-secondary-nav]')).to_be_visible()
        shot('return')
        click('场地工作室')
        expect(f.locator('#go span')).to_have_text(re.compile('开始试跑|继续试跑'))
        click('场地编辑')
        expect(editor.locator('#plugin-name')).to_have_value('保留我的草稿')
        click('四轮舵机 / 电磁门')
        expect(page.locator('[data-secondary-nav]')).to_be_visible()
        assert len(page.context.pages)==1 and not errors,errors
        report.update(draft=True,pause=True,sizes=5,transfer='2 -> 4 MiB',vehicle=True)
    except Exception:
        shot('failure')
        raise
    finally:browser.close()

if __name__=='__main__':run_exe(check,'inline')
