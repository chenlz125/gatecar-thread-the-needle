"""P2-01/02/04 and P5-01. Exercise the editor import UI without a CAD installation on the launch PATH."""
from cycleqa import *
import struct,base64,zlib
def make_gltf(path,folder):
    # Split a real SW export and include a tiny texture using a proper UV stream.
    b=path.read_bytes()
    end=20+struct.unpack_from('<I',b,12)[0]
    j=json.loads(b[20:end])
    b=b[end+8:]
    assert j['buffers'][0]['byteLength']<=len(b) and j['materials']
    mesh=j['meshes'][0]['primitives'][0]
    count=j['accessors'][mesh['attributes']['POSITION']]['count']
    mesh['attributes']['TEXCOORD_0']=len(j['accessors'])
    j['accessors'].append(dict(bufferView=len(j['bufferViews']),componentType=5126,type='VEC2',count=count))
    j['bufferViews'].append(dict(buffer=0,byteOffset=len(b),byteLength=count*8,target=34962))
    b+=b'\0'*(count*8)
    j['buffers'][0].update(uri='bin/mesh.bin',byteLength=len(b))
    j['images']=[dict(uri='textures/decal.png')]
    j['textures']=[dict(source=0)]
    import copy
    m=copy.deepcopy(j['materials'][mesh['material']])
    m.setdefault('pbrMetallicRoughness',{})['baseColorTexture']=dict(index=0)
    mesh['material']=len(j['materials']);j['materials'].append(m)
    def chunk(tag,d):return struct.pack('>I',len(d))+tag+d+struct.pack('>I',zlib.crc32(tag+d))
    swatch=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\0\xff\xfc\xc0'))+chunk(b'IEND',b'')
    a=folder/'NeedleMini.gltf';b1=folder/'mesh.bin';c=folder/'decal.png'
    a.write_text(json.dumps(j,ensure_ascii=False),'utf8')
    b1.write_bytes(b);c.write_bytes(swatch)
    return [a,b1,c]
def parse_nmc(path):
    raw=path.read_bytes();assert raw[:4]==b'NMC1'
    end=8+struct.unpack_from('<I',raw,4)[0];meta=json.loads(raw[8:end]);data=raw[end:]
    assert hashlib.sha256(data).hexdigest()==meta['hash']
    return meta,data
def qa(pw,endpoint,target,scratch,out,report):
    with_video='--fast' not in sys.argv
    browser,page,f=start(pw,endpoint,out,report,1440,900,fast=True,video=scratch/'film' if with_video else None)
    incoming=Path(os.getenv('NEEDLE_SW_TEST') or sorted((work/'testout').glob('import_*'))[-1])
    loc=f.locator
    def take(selector,name):return fetch(page,loc,selector,out/name)
    def shot(name):page.screenshot(path=str(out/(name+'.png')))
    def use(files,ack):
        if not isinstance(files,list):files=[files]
        old=loc('#toast')
        if old.is_visible():old.click()
        loc('#import-car').set_input_files([str(p) for p in files])
        expect(old).to_be_visible(timeout=16000)
        expect(old).to_contain_text(ack,timeout=3500)
        print('read',','.join(p.name for p in files),old.inner_text())
        old.click()
    def run(kind,name,duration=600):
        loc('[data-tab=live]').click()
        expect(loc('#go')).to_be_enabled(timeout=12000)
        loc('#gas').fill('0.4')
        ready,r=load_capture(page,lambda:loc('#go').click())
        expect(loc('#go')).to_have_text(re.compile('暂停'),timeout=14000)
        page.wait_for_timeout(duration)
        stop=await_click(page,f,'#go','pause')
        assert ready['camera']['kind']==kind and ready['car']['source']==config(kind)['car']['source']
        assert stop['ok'] and stop['steps']>40 and stop['frame']['car']['x']>.405
        observed=stop['frame']['sensors']
        assert len(observed)==16 and all(s['seq']>0 for s in observed)
        assert len(set(s['kind'] for s in observed))==7
        report[name]=dict(id=kind,steps=stop['steps'],car=ready['car'],visual=ready['camera'],devices={s['id']:[s['kind'],s['seq'],s['status'],s['valid']] for s in observed})
        print(name,'driven',stop['steps'],len(observed))
        shot(name)
        return ready
    try:
        for kind,file in [('CCD_LINE','nativeCCD.glb'),('ANALOG_VIDEO','nativePAL.glb')]:
            change(f,kind)
            loc('[data-tab=car]').click()
            if kind=='CCD_LINE':
                sw=take('#download-sw','sw-copy.zip')
                assert sha(sw)==sha(source/'models'/'NeedleMini_SW.zip')
                report['SW_sha256']=sha(sw)
                use(incoming/'part.glb','单个零件')
                expect(loc('#go')).to_be_disabled()
                expect(loc('#download-nmc')).to_be_disabled()
                shot('wheel')
            use(incoming/file,'已匹配')
            expect(loc('#download-nmc')).to_be_enabled()
            expect(loc('#garage-title')).to_contain_text(kind)
            shot(kind+'-SW')
            nmc=take('#download-nmc',kind+'.nmc')
            meta,glb=parse_nmc(nmc)
            assert sha(incoming/file)==meta['hash']
            assert len(meta['binding']['mounts'])==16
            assert len(set(meta['binding']['wheels']))==4 and meta['binding']['confirmed']
            assert meta['cfg']['devices']==config(kind)['devices']
            loc('#scan-info').click()
            take('#dump-scan',kind+'-steering.csv')
            shot(kind+'-scan');loc('#dismiss').click()
            ready=run(kind,kind+'-direct')
            loc('[data-tab=car]').click()
            use(nmc,'便携车模')
            other=take('#download-nmc',kind+'-copy.nmc')
            m2,data2=parse_nmc(other)
            assert m2['binding']==meta['binding']
            assert m2['cfg']==meta['cfg'] and data2==glb
            report[kind+'_portable']=dict(sha=sha(nmc),hash2=sha(other),binding=meta['binding'])
            ready2=run(kind,kind+'-reopened',920)
            assert ready2==ready
            loc('[data-tab=record]').click()
            log=take('#export-replay',kind+'-custom.nmr')
            loc('#import-replay').set_input_files(str(log))
            expect(loc('#seek')).to_be_visible(timeout=20000)
            loc('#timeline').fill(loc('#timeline').get_attribute('max'))
            page.wait_for_timeout(350)
            shot(kind+'-custom-replay')
            loc('#exitReplay').click();expect(loc('#seek')).not_to_be_visible()
            if kind=='CCD_LINE':
                loc('[data-tab=car]').click()
                files=make_gltf(incoming/file,scratch)
                use(files[:1],'mesh.bin')
                use(files[:2],'decal.png')
                use(files,'已匹配')
                ready3=run(kind,kind+'-gltf')
                for key in ('axle','r','width','track','height','xmin','xmax'):assert ready3['car'][key]==ready['car'][key]
                loc('[data-tab=car]').click()
                loc('#stock').click()
                expect(loc('#dot')).to_have_class('ready',timeout=18000)
                expect(loc('#go')).to_be_enabled()
        assert not report.get('errors'),report['errors']
        assert not report.get('external'),report['external']
    except Exception:
        print('LAST',loc('#toast').text_content(),loc('#engine').text_content())
        shot('failed')
        raise
    finally:
        if with_video:
            page.close()
            page.video.save_as(out/'garage.webm')
        browser.close()
if __name__=='__main__':run_exe(qa,'garageqa')

