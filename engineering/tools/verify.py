"""Audit plugin distribution without executing any payload. Python 3.10+."""
from zipfile import ZipFile
import hashlib,sys,json,io
from pathlib import Path
def sha(b):return hashlib.sha256(b).hexdigest()
def check(path):
    with ZipFile(path) as z:
        keys=z.namelist()
        assert len(set(k.casefold() for k in keys))==len(keys)
        required={'runtime/python/python.exe','runtime/python/python314.zip','runtime/toolchain.xz',
                  'runtime/compile_controller.py','runtime/ChooseController.exe','runtime/NeedleSw.exe',
                  'runtime/examples/guide-c.exe','runtime/examples/guide-cpp.exe','LOCAL-SETUP.md'}
        required.update('runtime/keil/'+part for part in ('__init__.py','adapt.py','build.py','project.py',
                        'port.h','sim.c','stc.h','seekfree.h','utility.h'))
        required.update({'studio/workspace.js','studio/workspace.css','studio/gc1.js','sdk/调试指南.md'})
        required.update({'studio/keil.js','engineering/cadC/ChooseController.cs','sdk/Keil5.md',
                         'sdk/keil-demo/NeedleCar.uvproj','sdk/keil-demo/include/drive.h',
                         'sdk/keil-demo/src/control.c','sdk/keil-demo/src/main.c'})
        required.update({'studio/rules.js','studio/heats.js','engineering/godot/RouteBook.cs','sdk/规则与验收.md',
                         'studio/boot.js','studio/main.js','studio/common.js','studio/garage.js','Build-Local.ps1','tools/stage_source.py','tools/package.py',
                         'tools/pack_godot.py','tools/build_godot.py','engineering/tools/verify.py',
                         'engineering/godot/Player.cs','engineering/godot/GodotWorld.cs',
                         'engineering/godot/project.godot','runtime/godot-win64.json',
                         'runtime/godot_runtime.py','runtime/godot-win64.zip',
                         'notices/GODOT-LICENSE.txt','notices/GODOT-COPYRIGHT.txt',
                         'notices/DOTNET-LICENSE.txt','notices/DOTNET-THIRD-PARTY-NOTICES.txt'})
        def clean(k):
            low=k.lower()
            assert not any(s in low for s in ('runtime/player/','unityplayer','needlemini_data/',
                'unitycrashhandler','monobleedingedge/','unityengine.','unityeditor.','engineering/unity/',
                '/.godot/','nuget.config','.pdb','.pfx','.pem','.git/','/obj/')),k
            assert Path(low).name not in ('unity.exe','gatecar.exe'),k
        for k in keys:clean(k)
        meta=json.loads(z.read('runtime/godot-win64.json'))
        blob=z.read('runtime/godot-win64.zip')
        assert sha(blob)==meta['sha256'] and meta['engine']=='4.6.3'
        assert meta['sampleHz']==200 and meta['physicsHz']==1000
        assert meta['solver']=='Jolt 3D' and meta['platform']=='win-x64'
        assert b'3d/physics_engine="Jolt Physics"' in z.read('engineering/godot/project.godot')
        assert b'src="boot.js"' in z.read('studio/index.html')
        with ZipFile(io.BytesIO(blob)) as pack:
            assert len(pack.namelist())==meta['files']
            assert sum(i.file_size for i in pack.infolist())==meta['unpacked']
            assert 'NeedleMini.exe' in pack.namelist() and 'NeedleMini.pck' in pack.namelist()
            for dll in ['NeedleMini.dll','GodotSharp.dll','coreclr.dll','hostfxr.dll','hostpolicy.dll']:
                assert any(n.endswith('/'+dll) for n in pack.namelist()),dll
            for k in pack.namelist():
                clean(k)
                assert not ({'','.','..'}&set(k.split('/'))) and ':' not in k and chr(92) not in k
                data=pack.read(k)
                for enc in ('utf-8','utf-16le'):
                    assert ('Documents'+chr(92)+'Codex').encode(enc).lower() not in data.lower(),k
            print('Godot',meta['engine'],meta['solver'],meta['files'],'files',meta['sha256'])
        assert required.issubset(keys),required-set(keys)
        tools=json.loads(z.read('runtime/toolchain.json'))
        assert sha(z.read('runtime/toolchain.xz'))==tools['sha256']
        hashes={name:h for h,name in (row.split('  ',1) for row in z.read('SHA256SUMS.txt').decode().splitlines())}
        assert set(hashes)==set(keys)-{'SHA256SUMS.txt'}
        for name,h in hashes.items():
            assert not ({'','.','..'}&set(name.split('/'))) and all(char not in name for char in [':',chr(92)])
            assert not name.lower().endswith(('.pdb','.pyc','.log','.bak','.tmp','gatecar.exe','.pfx','.pem'))
            data=z.read(name)
            assert sha(data)==h,name
            for s in ['\\Users\\','/Users/','Documents\\Codex','AppData\\Local\\Temp\\']:
                for encoding in ('utf8','utf-16le'):
                    if s.encode(encoding).lower() in data.lower():
                        # Generic examples in third-party libraries are expected. Stop on actual build paths.
                        if ('Documents'+chr(92)+'Codex').encode(encoding).lower() in data.lower():raise ValueError(name)
        cfg=json.loads(z.read('gatecar-plugin.json').decode('utf-8-sig'))
        assert (cfg['id'],cfg['version'])==('thread-the-needle','3.5.0')
        for short in ['NeedleMini_SW.zip','NeedleMini_SDK.zip']:
            data=z.read('models/'+short)
            with ZipFile(io.BytesIO(data)) as a:
                assert a.testzip()==None
                if short=='NeedleMini_SDK.zip':
                    for name in keys:
                        if name.startswith('sdk/'):
                            assert a.read(name[4:])==z.read(name),name
                print(short,len(a.namelist()),sha(data))
            if (path.parent/short).is_file():assert sha((path.parent/short).read_bytes())==sha(data)
        for mode in ['CCD_LINE','ANALOG_VIDEO']:
            a=json.loads(z.read('models/NeedleMini/'+mode+'.json').decode('utf-8-sig'))
            gates=[g for g in a['map']['objects'] if g['type']=='gate']
            assert len(gates)==3 and all(g['width']==g['height']==.27 for g in gates)
            assert a['policy']['routeMode']=='practice' and a['policy']['beamMm']==10
            raw=z.read('models/NeedleMini/'+mode+'.nmc')
            end=8+int.from_bytes(raw[4:8],'little')
            header=json.loads(raw[8:end])
            assert header['cfg']==a and header['hash']==sha(raw[end:])
            if mode=='ANALOG_VIDEO':assert a['camera']['palWidth']==320
            objects=a['map']['objects']
            assert [(o['length'],o['width'],o['pitch']) for o in objects if o['type']=='grid']==[(.50,.33,.008)]
            assert [(o['radius'],o['height']) for o in objects if o['type']=='cylinder']==[(.10,.20)]*2
            assert a['physics']['driveAxle']=='rear'
            assert len(a['devices'])==16 and len({d['kind'] for d in a['devices']})==7
            print(mode,'16 ports / 7 classes',a['car']['mass'],'kg')
        print('PASS',path.name,len(hashes),'indexed files',path.stat().st_size,'bytes',sha(path.read_bytes()))
if __name__=='__main__':check(Path(sys.argv[1]))
