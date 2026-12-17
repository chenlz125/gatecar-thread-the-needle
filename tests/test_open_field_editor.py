import json,re
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
MEASURE='''() => {
 const board=document.querySelector('#board'),bounds=board.getBoundingClientRect();
 const texts=[...board.querySelectorAll('text')].filter(el=>el.checkVisibility()).map(el=>({text:el.textContent,box:el.getBoundingClientRect()}));
 const outside=texts.filter(t=>t.box.left<bounds.left-.5||t.box.right>bounds.right+.5||t.box.top<bounds.top-.5||t.box.bottom>bounds.bottom+.5).map(t=>t.text);
 const overlap=[];
 for(let i=0;i<texts.length;i++)for(let j=i+1;j<texts.length;j++){
  const a=texts[i],b=texts[j];
  if(Math.min(a.box.right,b.box.right)-Math.max(a.box.left,b.box.left)>1 && Math.min(a.box.bottom,b.box.bottom)-Math.max(a.box.top,b.box.top)>1)overlap.push([a.text,b.text]);
 }
 return {count:texts.length,outside,overlap};
}'''

def test_single_sample_and_no_fake_route():
    html=(ROOT/'map-editor.html').read_text(encoding='utf-8')
    inline=json.loads(re.search(r'const sample = (.*);',html).group(1))
    assert inline==json.loads((ROOT/'scene.json').read_text(encoding='utf-8'))['map']
    assert inline['environment']=='open_field'
    assert 'const sampleRoute = [];' in html

@pytest.mark.parametrize('size',[(1600,1000),(1024,700),(390,844)])
def test_labels_fit_and_measurement_detects_known_bad_labels(size):
    with sync_playwright() as p:
        browser=p.chromium.launch()
        try:
            page=browser.new_page(viewport={'width':size[0],'height':size[1]})
            page.goto((ROOT/'map-editor.html').as_uri())
            result=page.evaluate(MEASURE)
            assert result['count']>=20
            assert not result['outside'] and not result['overlap'],result
            page.evaluate('''()=>{
                const svg=document.querySelector('#board');
                for(const [name,x,y] of [['outside',-1000,-1000],['overlap-A',100,100],['overlap-B',100,100]]){
                    const t=document.createElementNS('http://www.w3.org/2000/svg','text');t.textContent=name;t.setAttribute('x',x);t.setAttribute('y',y);t.dataset.injected='true';svg.append(t);
                }
            }''')
            broken=page.evaluate(MEASURE)
            assert 'outside' in broken['outside'] and ['overlap-A','overlap-B'] in broken['overlap']
            page.locator('[data-injected]').evaluate_all('nodes=>nodes.forEach(n=>n.remove())')
            assert page.evaluate(MEASURE)==result
            # Linux may lack Consolas; leave room for a wider system fallback.
            page.add_style_tag(content='#board text {font-family:monospace;font-size:18px}')
            wide=page.evaluate(MEASURE)
            assert wide['count']==result['count']
            assert not wide['outside'] and not wide['overlap'],wide
            page.locator('#grid-count').fill('7')
            for seed in (0,124,125):
                page.locator('#grid-seed').fill(str(seed))
                page.locator('#scatter-grid').click()
                assert '已铺 7 块' in page.locator('#grid-result').inner_text()
                check=page.evaluate(MEASURE)
                assert not check['outside'] and not check['overlap'],check
                assert page.locator('#grid-panel').evaluate('e=>e.scrollWidth<=e.clientWidth+1')
        finally:browser.close()
