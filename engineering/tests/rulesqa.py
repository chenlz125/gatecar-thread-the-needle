"""End-to-end R22 tests in an isolated, unmodified GateCar.exe from the released ZIP."""
from garageqa import *
import csv

# Measure real text runs within the dialog and toolbar, not only CSS containers.
measure=r"""root=>{
 const zone=root.getBoundingClientRect(), rects=[],outside=[],overlap=[];
 const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
 while(walker.nextNode()){
  const n=walker.currentNode,t=n.textContent.trim(),p=n.parentElement;
  if(p.closest('details:not([open])')&&!p.closest('summary'))continue;
  if(!t||p.closest('select,textarea,script,style,[hidden]')||!p.offsetWidth&&!p.offsetHeight)continue;
  const r=document.createRange();r.selectNodeContents(n);
  for(const b of r.getClientRects()){
   if(!b.width||!b.height)continue;
   if(b.left<zone.left-2||b.right>zone.right+2)outside.push(t);
   rects.push({b,t});
  }
 }
 for(const el of root.querySelectorAll('input,select,textarea')){
  if(!el.offsetWidth)continue;
  let b=el.getBoundingClientRect(),t=el.name||el.id;
  if(b.left<zone.left-2||b.right>zone.right+2)outside.push(t);
  rects.push({b,t})
 }
 for(let i=0;i<rects.length;i++)for(let j=0;j<i;j++){
  const {b:a,t}=rects[i],{b,t:u}=rects[j];
  if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>2&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2)
   overlap.push([t,u]);
 }
 return {count:rects.length,outside,overlap,overflow:root.scrollWidth-root.clientWidth};
}"""

def qa(pw,endpoint,target,scratch,out,report):
    browser,page,f=start(pw,endpoint,out,report,1490,965,fast=True,trial=True)
    loc=f.locator
    def shot(name):
        page.wait_for_timeout(230)
        page.screenshot(path=str(out/(name+'.png')))
    def load(action):
        cfg,reply=load_capture(page,action)
        assert reply['ok'],reply.get('error')
        expect(loc('#go')).to_be_enabled(timeout=16000)
        return cfg,reply['frame']['race']
    def course(name):
        return load(lambda:loc('#course').select_option(name))
    def click(sel):
        return load(lambda:loc(sel).click())
    def actual(selector):
        a=loc(selector).evaluate(measure)
        assert a['count']>=4 and not a['outside'] and not a['overlap'] and a['overflow']<=2,(selector,a)
        return a
    try:
        expect(loc('#gates')).to_have_text('0 / 9')
        cfg,first=course('r22')
        assert first['total']==9 and first['poolSize']>1 and cfg['policy']['competition']
        expect(loc('#race-setup')).to_contain_text('抽签')
        loc('#race-setup').click()
        expect(loc('#heat-form')).to_be_visible()
        report['sizes']={}
        for w,h in [(1490,965),(1030,750),(799,700),(540,730)]:
            page.set_viewport_size({'width':w,'height':h})
            page.wait_for_timeout(160)
            report['sizes'][w]=[actual('#tools'),actual('#heat-form')]
            loc('#hardware summary').click()
            report['sizes'][w].append(actual('#heat-form'))
            loc('#hardware summary').click()
        page.set_viewport_size({'width':1490,'height':965})
        loc('#heat-form').evaluate("""el=>{
         for(const [text,x] of [['bad-x',-1600],['bad-a',25],['bad-b',25]]){
          let n=document.createElement('span');n.textContent=text;n.className='injected';
          n.style.cssText='position:absolute;top:20px;left:'+x+'px';el.appendChild(n)
         }
        }""")
        bad=loc('#heat-form').evaluate(measure)
        assert 'bad-x' in bad['outside'] and ['bad-b','bad-a'] in bad['overlap'],bad
        loc('#heat-form .injected').evaluate_all('nodes=>nodes.forEach(n=>n.remove())')
        actual('#heat-form')
        loc('#route-lines').fill('1 3 4')
        loc('#apply-heat').click()
        expect(loc('#heat-error')).to_contain_text('找不到门')
        loc('#route-lines').fill('1 2 3')
        loc('[name=r-interrupt]').uncheck()
        loc('[name=r-seed]').fill('270')
        loc('[name=frame-tone]').select_option('sand')
        loc('[name=axle-mode]').select_option('all')
        shot('settings')
        cfg,r=click('#apply-heat')
        assert r['total']==3 and r['active']=='gate-1' and r['poolSize']==1 and r['planned']==[]
        assert cfg['physics']['driveAxle']=='all' and cfg['policy']['seed']==270
        assert not cfg['policy']['interruptions']
        expect(loc('#detail')).not_to_be_visible()
        switched,_=click('[data-camera=ANALOG_VIDEO]')
        assert switched['policy']==cfg['policy'] and switched['physics']['driveAxle']=='all'
        expect(loc('#eye-name')).to_contain_text('PAL')
        slider=loc('#pal-res')
        expect(slider).to_have_value('2')
        report['palWidths']=[]
        for key,width in [('ArrowLeft',160),('End',320),('drag',80)]:
            if key=='drag':
                slider.scroll_into_view_if_needed()
                box=slider.bounding_box()
                y=box['y']+box['height']/2
                page.mouse.move(box['x']+box['width']-8,y)
                page.mouse.down()
                page.mouse.move(box['x']+6,y,steps=18)
                page.mouse.up()
            else:slider.press(key)
            expect(loc('#pal-size')).to_have_text(f'{width} × {width*3//4}')
            actual('#pal-output')
            changed,_=click('#apply-pal')
            assert changed['camera']['palWidth']==width and changed['camera']['clockHz']==27000000
            expect(loc('#eye-shape')).to_contain_text(f'{width} × {width*3//4}')
            report['palWidths'].append(width)
        shot('pal-80')
        loc('#gas').fill('0.7')
        assert await_click(page,f,'#go','run')['ok']
        expect(loc('#gates')).to_have_text('1 / 3',timeout=12000)
        shot('drive')
        expect(loc('#finish')).to_be_visible(timeout=28000)
        expect(loc('#gates')).to_have_text('3 / 3')
        loc('[data-tab=record]').click()
        loc('#heat-report').scroll_into_view_if_needed()
        expect(loc('#heat-report')).to_contain_text('G1 → G2 → G3')
        shot('result')
        heat=config_read(fetch(page,loc,'#export-heat',out/'heat.json'))
        assert heat['scoreSeconds']==heat['seconds'] and heat['scoreSeconds']>0
        assert heat['race']['stopTick']==round(heat['seconds']*200)
        assert not heat['race']['active'] and heat['race']['planned']==heat['race']['passed']==cfg['policy']['routes'][0]
        assert heat['camera']=='ANALOG_VIDEO' and heat['frameTone']=='sand'
        report['score']=heat['scoreSeconds']
        assert heat['race']['firstExitId']=='gate-1' and heat['race']['firstExitTick']>0
        runs=fetch(page,loc,'#export-runs',out/'runs.csv')
        with runs.open(encoding='utf-8-sig') as fp:rows=list(csv.DictReader(fp))
        assert len(rows)==1 and float(rows[0]['score_s'])==heat['scoreSeconds']
        trace=fetch(page,loc,'#export-replay',out/'heat.nmr')
        loc('#import-replay').set_input_files(str(trace))
        expect(loc('#seek')).to_be_visible(timeout=20000)
        expect(slider).to_be_disabled()
        expect(slider).to_have_value('0')
        loc('#timeline').fill(str(heat['race']['stopTick']))
        expect(loc('#finish')).to_be_visible()
        expect(loc('#heat-report')).to_contain_text('G1 → G2 → G3')
        shot('replay')
        loc('#exitReplay').click()
        expect(loc('#seek')).not_to_be_visible()
        again,r=click('#go')
        assert again['policy']['seed']!=270 and r['total']==3
        expect(loc('#go span')).to_have_text('暂停',timeout=8000)
        await_click(page,f,'#go','pause')
        reset,_=click('#reset')
        assert reset['policy']['seed']==again['policy']['seed']
        loc('[data-tab=live]').click()
        for key in ['frontHill','rearGrid','both','reverse']:
            exercise,r=course(key)
            assert exercise['policy']['training'] and r['total']==2
            if key=='reverse':assert exercise['map']['objects'][0]['angle']==180
        expect(loc('#exercise-preset')).to_be_visible()
        loc('#exercise-preset').click()
        expect(loc('#gas')).to_have_value('0.45')
        expect(loc('#vac')).to_have_value('0')
        await_click(page,f,'#go','run')
        expect(loc('#finish')).to_be_visible(timeout=23000)
        loc('[data-tab=record]').click()
        expect(loc('#heat-report')).to_contain_text('首门后 650 mm')
        loc('#heat-report').scroll_into_view_if_needed()
        shot('exercise')
        exercise=config_read(fetch(page,loc,'#export-heat',out/'exit.json'))
        assert exercise['race']['firstExitTick']>0 and exercise['race']['firstExitId']=='gate-1'
        assert exercise['inputs']['fan']==0
        loc('[data-tab=live]').click()
        page.get_by_role('button',name='场地编辑',exact=True).click()
        editor=page.frame_locator('iframe[title="场地编辑器"]')
        editor.locator('#sample-map').click()
        expect(editor.locator('#apply-map')).to_be_enabled()
        editor.locator('#gate-small').click()
        expect(editor.locator('#apply-map')).to_be_disabled()
        expect(editor.locator('#map-scope')).to_contain_text('规则赛')
        editor.locator('#grid-seed').fill('124')
        editor.locator('#grid-count').fill('7')
        editor.locator('#scatter-grid').click()
        expect(editor.locator('#grid-result')).to_contain_text('已铺 7 块')
        shot('editor')
        cfg,r=load(lambda:editor.locator('#trial-map').click())
        assert all(g['width']==.27 for g in cfg['map']['objects'] if g['type']=='gate')
        assert cfg['policy']['routeMode']=='draw'
        grids=[o for o in cfg['map']['objects'] if o['type']=='grid']
        assert len(grids)==7 and all(o['width']<=.33 and o['length']<=.50 and .004<=o['pitch']<=.010 for o in grids)
        loc('[data-tab=tune]').click()
        loc('#cylinder-tests summary').click()
        expect(loc('#cylinder-0 [name=radius]')).to_be_disabled()
        expect(loc('#cylinder-0 [name=height]')).to_be_disabled()
        expect(loc('#cylinder-0 [name=leanDeg]')).to_be_disabled()
        shot('post-draw')
        loc('[data-tab=live]').click()
        loc('#race-setup').click()
        loc('#route-lines').fill('G1 G3 G2 G1')
        cfg,r=click('#apply-heat')
        page.get_by_role('button',name='场地编辑',exact=True).click()
        editor.locator('#map-name').fill('调过起点的练习地图')
        editor.locator('#map-name').press('Tab')
        cfg2,r=load(lambda:editor.locator('#trial-map').click())
        assert r['total']==4 and cfg2['policy']['routes']==cfg['policy']['routes']
        assert cfg2['map']['name']=='调过起点的练习地图'
        page.get_by_role('button',name='场地编辑',exact=True).click()
        g=dict(type='gate',angle=0,width=.27,height=.27)
        gates=[dict(g,id='door-'+str(i+1),x=.64+.64*(i%5),y=.92+1.11*(i//5)) for i in range(10)]
        data=dict(version=1,name='十门赛场',environment='open_field',width=4,height=3.2,
                  objects=[dict(type='start',id='start',x=.4,y=1.54,angle=0),*gates],gate_order=[a['id'] for a in reversed(gates)])
        editor.locator('#file').set_input_files({'name':'ten.json','mimeType':'application/json','buffer':json.dumps(data).encode()})
        expect(editor.locator('#map-scope')).to_contain_text('10 扇')
        expect(editor.locator('#apply-map')).to_be_disabled()
        shot('ten-map')
        last,r=load(lambda:editor.locator('#trial-map').click())
        assert [v['id'] for v in last['map']['objects'][1:]]==data['gate_order']
        assert r['total']==30 and r['poolSize']==30
        loc('[data-view=top]').click()
        shot('ten-gates')
        loc('#race-setup').click()
        loc('[name=r-visits]').fill('20')
        _,rule=click('#apply-heat')
        assert rule['total']==20 and rule['poolSize']==30
        expect(loc('#gates')).to_have_text('0 / 20')
        loc('[data-tab=tune]').click()
        loc('#tuning [name=maxSeconds]').fill('1')
        click('#tuning [type=submit]')
        loc('[data-tab=live]').click()
        await_click(page,f,'#go','run')
        expect(loc('#finish-time')).to_have_text('未完赛',timeout=12000)
        loc('[data-tab=record]').click()
        dnf=config_read(fetch(page,loc,'#export-heat',out/'timeout.json'))
        assert dnf['scoreSeconds'] is None and dnf['seconds']==1 and dnf['race']['active']==''
        report['timeout']=True
        report['tenGateDraw']=r
        assert not report['errors'] and not report.get('external'),report
        print('PASS manual/automatic routing, geometry checks, PAL timing, replay, JSON, CSV, 10 gates and 4 sizes')
    except Exception:
        shot('error')
        print('Toast',loc('#toast').text_content(),'dialog',loc('#detailBody').text_content()[-200:])
        raise
    finally:browser.close()

if __name__=='__main__':run_exe(qa,'rulesqa')
